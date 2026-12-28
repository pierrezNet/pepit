"""Page Périphériques : ce qui est branché en USB ou connecté en wifi, depuis quand, et
si Pepit y a accès.

Le veilleur (`UsbWatcher`) tourne dès le lancement de Pepit, page ouverte ou non : il
suit les branchements (hw/uevent.py), relit sysfs (hw/usb.py), relève les cartes wifi
connectées aux serveurs IOCP du cockpit (hw/network.py) et tient l'historique.
La page ne fait qu'afficher ce qu'il a relevé.
"""

import html

from PySide6.QtCore import QEvent, QObject, QProcess, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QBrush, QFont
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QFrame, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSplitter, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from .. import langues
from ..hw import authorize, usb
from ..hw.names import Names
from ..hw.uevent import UeventMonitor
from ..langues import N_, tr, trn
from . import jetons, theme
from .briques import couleur_etat, icone_etat
from .winstate import remember
from .journal import Journal

SETTLE = 400         # ms sans événement avant de relire (un branchement en produit une rafale)
ACL_DELAY = 2000     # ms : udev pose les droits un peu après le noyau, on relit encore
NETWORK_POLL = 2000  # ms : relevé des cartes wifi connectées

# accès d'un périphérique USB -> (pastille de gui/briques.ETATS, texte de son infobulle)
STATES = {"ok": ("ok", N_("accessible")), "partiel": ("attente", N_("accès partiel")),
          "refusé": ("erreur", N_("accès refusé")),
          "": ("debranche", N_("branché (pas de nœud utile)")),
          "absent": ("debranche", N_("débranché"))}
# cartes wifi
NET_STATES = {"ok": ("ok", N_("connectée, sert le profil chargé")),
              "inconnue": ("attente", N_("connectée, mais le profil chargé ne la déclare pas")),
              "absent": ("debranche", N_("déconnectée"))}
# colonnes : (clé, titre) ; la pastille et le nom restent toujours visibles, les autres se
# masquent par le menu « Colonnes » (MASQUEES : masquées au premier lancement)
COLUMNS = [("etat", ""), ("nom", N_("Périphérique")), ("acces", N_("Accès")),
           ("pepit", N_("Pour Pepit")), ("vidpid", "VID:PID"), ("port", N_("Port")),
           ("vitesse", N_("Vitesse")), ("courant", N_("Courant")), ("branche", N_("Branché")),
           ("premiere", N_("Première fois")), ("derniere", N_("Dernière fois"))]
NET_COLUMNS = [("etat", ""), ("nom", N_("Carte")), ("sert", N_("Sert (profil chargé)")),
               ("variables", N_("Variables IOCP")), ("ip", N_("Adresse IP")),
               ("mac", N_("Adresse MAC")), ("fabricant", N_("Fabricant")),
               ("branche", N_("Connectée")), ("premiere", N_("Première fois")),
               ("derniere", N_("Dernière fois"))]
TOUJOURS = {"etat", "nom"}
MASQUEES = {"usb": ("vitesse", "courant", "premiere"), "wifi": ("fabricant", "premiere")}
MONO = {"vidpid", "port", "ip", "mac"}               # identifiants : police à chasse fixe
LARGES = {"nom": 270, "pepit": 280, "sert": 220}     # px ; au-delà, « … »
# événements de l'historique (hw/usb.py) : nom -> texte du journal
EVENEMENTS = {"branché": N_("branché"), "accès": N_("accès"), "débranché": N_("débranché")}


class UsbWatcher(QObject):
    """Relevés USB et historique, en tâche de fond. `updated(changes)` après chaque relevé."""

    updated = Signal(list)
    _poke = Signal()                     # depuis le fil de surveillance

    def __init__(self, history=None, parent=None):
        super().__init__(parent)
        self.history = history if history is not None else usb.History()
        self.names = Names()             # noms donnés par l'utilisateur
        self.devices = []
        self.net_devices = []            # cartes wifi connectées (network.NetDevice)
        self.iocp_ports = []             # ports des serveurs IOCP ouverts par le cockpit
        # () -> (cartes wifi, ports) : fourni par l'application (moteur du cockpit)
        self.network_source = None
        self._net = QTimer(self, interval=NETWORK_POLL, timeout=self.refresh_network)
        self._settle = QTimer(self, singleShot=True, interval=SETTLE, timeout=self._after_event)
        self._acl = QTimer(self, singleShot=True, interval=ACL_DELAY, timeout=self.refresh)
        self._poke.connect(self._settle.start)
        self.monitor = UeventMonitor(lambda action, props: self._poke.emit())

    @property
    def live(self):
        return self.monitor.live

    def start(self):
        self.monitor.start()
        self.refresh()
        self._net.start()
        return self

    def stop(self):
        self._net.stop()
        self.monitor.stop()

    def _after_event(self):
        self.refresh()
        self._acl.start()

    def refresh(self):
        self.devices = usb.scan()
        changes = self.history.update(self.devices, "usb")
        self.updated.emit(changes)

    def refresh_network(self):
        devices, ports = self.network_source() if self.network_source else ([], [])
        self.net_devices, self.iocp_ports = devices, ports
        changes = self.history.update(devices, "wifi")
        self.updated.emit(changes)


def _table(columns):
    t = QTableWidget(0, len(columns))
    t.setProperty("role", "pleine_page")
    t.setHorizontalHeaderLabels([langues.tr(titre) for _cle, titre in columns])
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(jetons.ESPACES["ligne_tableau"])
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.setMouseTracking(True)                             # survol des lignes
    t.setTextElideMode(Qt.ElideRight)
    head = t.horizontalHeader()
    head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    head.setHighlightSections(False)
    for c, (cle, _titre) in enumerate(columns):
        if cle in LARGES:
            head.setSectionResizeMode(c, QHeaderView.Interactive)
            t.setColumnWidth(c, LARGES[cle])
        else:
            head.setSectionResizeMode(c, QHeaderView.ResizeToContents)
    head.setStretchLastSection(True)
    return t


def _item(text, tip=None, discret=False, mono=False):
    it = QTableWidgetItem(text)
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if tip:
        it.setToolTip(tip)
    if discret:                                          # débranché : texte en retrait
        it.setForeground(QBrush(theme.couleur("texte_discret")))
    if mono:
        font = QFont(jetons.POLICE_MONO)
        font.setPixelSize(jetons.TEXTES["texte"][0] - 1)    # Ubuntu Mono paraît plus petite
        it.setFont(font)
    return it


def _fois(n):
    return trn("{n} fois", "{n} fois", n).format(n=n)


def _pastille(etat, texte):
    it = QTableWidgetItem()
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    it.setIcon(icone_etat(etat))
    it.setToolTip(langues.tr(texte))
    return it


class PeripheriquesPage(QMainWindow):
    # un périphérique a été renommé (clé) : les autres pages mettent leurs noms à jour
    renamed = Signal(str)

    def __init__(self, watcher, hub=None, utilisation=None, carte_du_port=None):
        super().__init__()
        self.watcher = watcher
        self.utilisation = utilisation or (lambda _port: "")   # port → qui l'utilise dans Pepit
        self.carte_du_port = carte_du_port or (lambda _port: None)   # port → (carte, présentation)
        self.hub = hub              # concentrateur : réserver le port d'une carte à programmer
        self.settings = QSettings("pepit", "app")
        self.setWindowTitle(tr("Pepit — périphériques"))
        remember(self, "peripheriques", (1150, 600))
        self._ailleurs = None       # dans la coque : le journal commun (dans_la_coque)
        self.running = {}           # vid:pid -> QProcess (autorisation en cours)

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._barre())
        self.setup_note = QFrame()                  # installation unique de « Autoriser »
        self.setup_note.setObjectName("bandeau_aide")
        note = QLabel(tr("Le bouton « Autoriser » ouvre l'accès à un périphérique sans mot de"
                         " passe. Il demande une installation unique, à lancer dans un terminal"
                         " après avoir lu le script :  <b>{script}</b>  puis relancer Pepit.")
                      .format(script=html.escape(authorize.script_installation())))
        note.setWordWrap(True)
        note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        QVBoxLayout(self.setup_note).addWidget(note)
        cadre = QWidget()
        cl = QVBoxLayout(cadre)
        cl.setContentsMargins(16, 12, 16, 0)
        cl.addWidget(self.setup_note)
        cadre.setVisible(not authorize.installed())
        self.setup_cadre = cadre
        lay.addWidget(cadre)

        self.table = _table(COLUMNS)
        self.net_table = _table(NET_COLUMNS)
        self.net_note = QLabel()
        self.net_note.setWordWrap(True)
        self.net_note.setProperty("role", "secondaire")
        net_page = QWidget()
        nl = QVBoxLayout(net_page)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(0)
        note_cadre = QWidget()
        ncl = QVBoxLayout(note_cadre)
        ncl.setContentsMargins(16, 8, 16, 8)
        ncl.addWidget(self.net_note)
        nl.addWidget(note_cadre)
        nl.addWidget(self.net_table, 1)
        for table in (self.table, self.net_table):
            table.setContextMenuPolicy(Qt.CustomContextMenu)
            table.customContextMenuRequested.connect(
                lambda pos, t=table: self._context_menu(t, pos))
            table.cellDoubleClicked.connect(
                lambda row, col, t=table: self.rename(self._key_at(t, row)) if col == 1 else None)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.table)
        self.stack.addWidget(net_page)
        onglet = int(self.settings.value("peripheriques/onglet", 0))
        self.onglets.button(onglet if onglet in (0, 1) else 0).setChecked(True)
        self.stack.setCurrentIndex(self.onglets.checkedId())
        self.onglets.idToggled.connect(self._onglet)
        for nom in ("usb", "wifi"):
            self._appliquer_colonnes(nom)

        # page seule : son journal et la légende de ses pastilles (dans la coque, le
        # journal est celui de Pepit et le pied a sa légende)
        self.journal = Journal(heure=True)
        self.bas = QWidget()
        jl = QVBoxLayout(self.bas)
        jl.setContentsMargins(16, 8, 16, 8)
        jl.addWidget(QLabel(tr("Journal (depuis le lancement de Pepit)")))
        jl.addWidget(self.journal)
        self.legend = QLabel()
        self.legend.setProperty("role", "secondaire")
        jl.addWidget(self.legend)
        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(self.stack)
        split.addWidget(self.bas)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)
        self.setCentralWidget(body)
        self._legende()

        watcher.updated.connect(self.on_update)
        self.fill()

    def _barre(self):
        """Barre de la page : USB / Wi-Fi, résumé, filtres, colonnes, « Actualiser »."""
        barre = QWidget()
        barre.setObjectName("barre_page")
        barre.setAttribute(Qt.WA_StyledBackground, True)
        barre.setFixedHeight(jetons.ESPACES["barre_page"])
        bar = QHBoxLayout(barre)
        bar.setContentsMargins(16, 0, 16, 0)
        bar.setSpacing(8)
        self.onglets = QButtonGroup(barre)
        self.onglets.setExclusive(True)
        segment = QHBoxLayout()
        segment.setSpacing(0)
        for n, bord in ((0, "gauche"), (1, "droite")):
            b = QPushButton()
            b.setCheckable(True)
            b.setProperty("role", "segment")
            b.setProperty("bord", bord)
            self.onglets.addButton(b, n)
            segment.addWidget(b)
        bar.addLayout(segment)
        bar.addSpacing(4)
        self.summary = QLabel()
        self.summary.setProperty("role", "secondaire")
        bar.addWidget(self.summary)
        bar.addStretch(1)
        self.only_cockpit = QCheckBox(tr("Simulation seule"))
        self.only_cockpit.setToolTip(tr("Seulement le matériel de simulation : cartes de cockpit,"
                                        " joysticks, manettes, palonniers."))
        self.only_cockpit.setChecked(self.settings.value("peripheriques/cockpit", False, bool))
        self.show_absent = QCheckBox(tr("Débranchés"))
        self.show_absent.setToolTip(tr("Montrer aussi les périphériques déjà vus, débranchés"
                                       " aujourd'hui."))
        self.show_absent.setChecked(self.settings.value("peripheriques/debranches", True, bool))
        for box, key in ((self.only_cockpit, "cockpit"), (self.show_absent, "debranches")):
            box.toggled.connect(lambda on, k=key: (
                self.settings.setValue(f"peripheriques/{k}", on), self.fill()))
        self.colonnes = QToolButton()
        self.colonnes.setProperty("role", "discret")
        self.colonnes.setPopupMode(QToolButton.InstantPopup)
        self.colonnes.setToolTip(tr("Colonnes à montrer : aucune donnée ne disparaît, les"
                                    " colonnes masquées reviennent d'un clic."))
        self.colonnes.setMenu(QMenu(self.colonnes))
        self.colonnes.menu().aboutToShow.connect(self._menu_colonnes)
        again = QPushButton(tr("Actualiser"))
        again.setToolTip(tr("La liste se met à jour toute seule à chaque branchement. Ce bouton la"
                            " relit à la demande."))
        again.clicked.connect(self.watcher.refresh)
        for w in (self.only_cockpit, self.show_absent, self.colonnes, again):
            bar.addWidget(w)
        return barre

    # ------------------------------------------------------------ onglets et colonnes
    def _type(self):
        return "usb" if self.onglets.checkedId() == 0 else "wifi"

    def _onglet(self, n, coche):
        if not coche:
            return
        self.stack.setCurrentIndex(n)
        self.settings.setValue("peripheriques/onglet", n)
        self._maj_resume()

    def _colonnes(self, nom):
        return COLUMNS if nom == "usb" else NET_COLUMNS

    def _masquees(self, nom):
        valeur = self.settings.value(f"peripheriques/masquees_{nom}", None)
        if valeur is None:
            return set(MASQUEES[nom])
        if isinstance(valeur, str):              # QSettings rend une liste d'un seul élément
            valeur = [valeur] if valeur else []  # comme une chaîne
        return set(valeur)

    def _appliquer_colonnes(self, nom):
        table = self.table if nom == "usb" else self.net_table
        masquees = self._masquees(nom) - TOUJOURS
        for c, (cle, _titre) in enumerate(self._colonnes(nom)):
            table.setColumnHidden(c, cle in masquees)
        if nom == self._type():
            n = len(self._colonnes(nom))
            self.colonnes.setText(tr("Colonnes : {vues} / {toutes}").format(
                vues=n - len(masquees), toutes=n))

    def _menu_colonnes(self):
        nom = self._type()
        menu = self.colonnes.menu()
        menu.clear()
        masquees = self._masquees(nom)
        for cle, titre in self._colonnes(nom):
            if cle in TOUJOURS:
                continue
            action = QAction(langues.tr(titre), menu)
            action.setCheckable(True)
            action.setChecked(cle not in masquees)
            action.toggled.connect(lambda oui, k=cle, n=nom: self._montrer_colonne(n, k, oui))
            menu.addAction(action)

    def _montrer_colonne(self, nom, cle, oui):
        masquees = self._masquees(nom)
        (masquees.discard if oui else masquees.add)(cle)
        self.settings.setValue(f"peripheriques/masquees_{nom}", sorted(masquees))
        self._appliquer_colonnes(nom)

    # ------------------------------------------------------------ dans la coque
    def dans_la_coque(self, journaliser):
        """Dans la fenêtre de Pepit : branchements et autorisations vont au journal commun
        (`journaliser(texte)`), et le pied montre la légende ; la page cache les siens."""
        self._ailleurs = journaliser
        self.bas.hide()

    def _legende(self):
        def pastilles(etats):
            return "   ".join(f"<span style='color:{couleur_etat(e).name()}'>●</span>"
                              f" {langues.tr(t)}" for e, t in etats.values())
        self.legend.setText(tr("USB : {usb}<br>Wifi : {wifi}")
                            .format(usb=pastilles(STATES), wifi=pastilles(NET_STATES)))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.PaletteChange, QEvent.StyleChange) and hasattr(self, "legend"):
            self._legende()                       # thème changé : couleurs du texte en retrait
            QTimer.singleShot(0, self.fill)

    # ------------------------------------------------------------ données
    def on_update(self, changes):
        for kind, seen, dev in changes:
            port = dev.port if dev is not None else (seen.ports[-1] if seen.ports else "?")
            quoi = langues.tr(EVENEMENTS.get(kind, kind))
            if seen.kind == "wifi":
                verb = {"branché": N_("connectée"), "débranché": N_("déconnectée")}.get(kind)
                self._journal(tr("wifi {etat} : {nom} ({port})").format(
                    etat=langues.tr(verb) if verb else quoi, nom=self.display(seen), port=port))
                continue
            extra = (f", {langues.tr(STATES[dev.access][1])}"
                     if dev is not None and dev.nodes else "")
            self._journal(tr("{quoi} : {nom} (port {port}{suite})").format(
                quoi=quoi, nom=self.display(seen), port=port, suite=extra))
        self.fill()

    def rows(self, kind="usb"):
        """(Seen, périphérique ou None) à afficher : branchés d'abord, puis par nom."""
        devices = self.watcher.devices if kind == "usb" else self.watcher.net_devices
        present = {d.key: d for d in devices}
        out = []
        for key, seen in self.watcher.history.seen.items():
            if seen.kind != kind:
                continue
            dev = present.get(key)
            if dev is None and not self.show_absent.isChecked():
                continue
            if self.only_cockpit.isChecked() and not seen.cockpit:
                continue
            out.append((key, seen, dev))
        out.sort(key=lambda r: (r[2] is None, not r[1].cockpit,
                                self.watcher.names.get(r[0], r[1].name).lower()))
        return out

    # ------------------------------------------------------------ noms
    def display(self, seen, key=None):
        """Nom à afficher : celui donné par l'utilisateur, sinon celui annoncé."""
        if key is None:
            key = next((k for k, s in self.watcher.history.seen.items() if s is seen), "")
        return self.watcher.names.get(key, seen.name)

    def _nom_reconnu(self, dev):
        """Ce que Pepit sait de la carte, plus parlant que le nom de sa puce USB
        (« USB2.0-Serial ») : la carte du profil qui l'utilise (« radar »), ou ce que la carte
        a dit d'elle au sondage (« Wemos D1 mini (Pepit) »). Déduit à chaque fois, jamais
        enregistré : il suit la carte, pas la prise. « » si Pepit ne sait rien."""
        if dev is None:
            return ""
        from ..hw import nano
        noeuds = [n.path for n in dev.nodes if n.kind == "serie"]
        for path in noeuds:
            trouve = self.carte_du_port(path)
            if trouve is not None:
                return trouve[0]                                    # « radar »
        trouves = getattr(self, "_trouves", None)
        if trouves is None:                     # hors d'une mise à jour du tableau
            trouves = nano.sondeur().trouves()
        for _d, noeud, accueil in trouves:
            if noeud in noeuds:
                return f"{nano.LIBELLES.get(accueil.get('carte'), 'Arduino Nano')} (Pepit)"
        return ""

    def _name_cell(self, key, seen, tip, discret=False, dev=None):
        custom = self.watcher.names.get(key)
        reconnu = "" if custom else self._nom_reconnu(dev)
        if reconnu:
            it = _item(reconnu, tr("Reconnu par Pepit. Nom de la puce USB : {nom}").format(
                nom=seen.name) + "\n" + tip + "\n" + tr("Double-clic ou clic droit : renommer"),
                discret)
            it.setData(Qt.UserRole, key)
            return it
        # sans numéro de série (CH340…), Linux ne distingue deux cartes du même modèle que
        # par leur prise : le nom choisi est celui de la prise, et une autre carte du même
        # modèle branchée là le porte aussi (le radar pris pour la D1 mini)
        par_prise = bool(custom) and not seen.serial and "@" in key
        prise = key.rsplit("@", 1)[-1] if par_prise else ""
        texte = (tr("{nom} (nom de la prise {prise})").format(nom=custom, prise=prise)
                 if par_prise else (custom or seen.name))
        it = _item(texte,
                   ((tr("Nom choisi. Nom annoncé : {nom}").format(nom=seen.name) + "\n"
                     if custom else "")
                    + (tr("Ce modèle n'a pas de numéro de série : le nom est attaché à la prise"
                          " USB {prise}. Une autre carte du même modèle branchée sur cette prise"
                          " le portera aussi.").format(prise=prise) + "\n" if par_prise else "")
                    + tip + "\n" + tr("Double-clic ou clic droit : renommer")), discret)
        if custom:
            font = it.font()
            font.setBold(True)
            it.setFont(font)
        it.setData(Qt.UserRole, key)
        return it

    def _key_at(self, table, row):
        it = table.item(row, 1)
        return it.data(Qt.UserRole) if it is not None else None

    def _context_menu(self, table, pos):
        key = self._key_at(table, table.rowAt(pos.y())) if table.rowAt(pos.y()) >= 0 else None
        if key is not None:
            self._menu(key).exec(table.viewport().mapToGlobal(pos))

    def _menu(self, key):
        """Ce qu'on peut faire de ce périphérique (clic droit)."""
        menu = QMenu(self)
        menu.addAction(tr("Renommer…"), lambda: self.rename(key))
        dev = next((d for d in self.watcher.devices if d.key == key), None)
        if dev is not None and dev.access in ("refusé", "partiel") and \
                authorize.command(dev) is not None and authorize.installed():
            menu.addAction(tr("Autoriser l'accès"), lambda: self.authorize(dev))
        arduino = self._port_arduino(key)
        if arduino is not None:
            menu.addAction(tr("Programmer en carte Pepit…"), lambda: self.programmer(*arduino))
        elif dev is None and self._programmable(key):   # dire pourquoi l'action manque
            menu.addAction(tr("Programmer en carte Pepit… (débranchée)")).setEnabled(False)
        if self.watcher.names.get(key):
            menu.addAction(tr("Reprendre le nom annoncé"), lambda: self._set_name(key, ""))
        seen = self.watcher.history.seen.get(key)
        if seen is not None and not seen.plugged:      # débranché : on peut l'oublier
            menu.addSeparator()
            menu.addAction(tr("Oublier ce périphérique"), lambda: self._forget(key))
        return menu

    def _pepit_cell(self, seen, dev):
        """Colonne « Pepit » : le type reconnu ; pour un port série utilisé par le cockpit,
        la carte du profil (« carte « radar » du profil bae146-jf (PEPIT RADAR 1.0) »)."""
        for n in dev.nodes:
            if n.kind == "serie":
                qui = self.utilisation(n.path)
                if qui:
                    return _item(qui, tr("{port} : ouvert par le cockpit de Pepit").format(
                        port=n.path))
        return _item(usb.affichable(seen.pepit))

    def _port_arduino(self, key):
        """(port série /dev/ttyUSB0, VID:PID) du périphérique, si c'est une puce d'Arduino
        branchée ; sinon None."""
        from ..hw import programmer
        for dev in self.watcher.devices:
            if dev.key == key and dev.vid_pid.lower() in programmer.PUCES:
                serie = [n for n in dev.nodes if n.kind == "serie"]
                return (serie[0].path, dev.vid_pid) if serie else None
        return None

    @staticmethod
    def _programmable(key):
        """L'historique garde le VID:PID en tête de l'identité (« 10c4:ea60@1-14 »)."""
        from ..hw import programmer
        return key[:9].lower() in programmer.PUCES

    def programmer(self, port, vid_pid=None):
        from .programmer_dialog import ProgrammerDialog
        dialogue = ProgrammerDialog(port, self.hub, parent=self, vid_pid=vid_pid,
                                    utilisation=self.utilisation(port))
        dialogue.termine.connect(lambda ok, p=port: self._journal(
            (tr("programmé : {port}") if ok else tr("échec de la programmation : {port}"))
            .format(port=p)))
        dialogue.exec()

    def _forget(self, key):
        seen = self.watcher.history.seen.get(key)
        name = self.display(seen, key) if seen else key
        if self.watcher.history.forget(key):
            self._journal(tr("oublié : {nom}").format(nom=name))
            self.fill()

    def rename(self, key):
        seen = self.watcher.history.seen.get(key)
        if key is None or seen is None:
            return
        name, ok = QInputDialog.getText(
            self, tr("Renommer le périphérique"),
            tr("Nom pour « {nom} » (vide : reprendre ce nom annoncé) :").format(nom=seen.name),
            text=self.watcher.names.get(key, seen.name))
        if ok:
            self._set_name(key, "" if name.strip() == seen.name else name)

    def _set_name(self, key, name):
        try:
            self.watcher.names.set(key, name)
        except OSError as e:
            self._journal(tr("nom non enregistré : {err}").format(err=e))
            return
        seen = self.watcher.history.seen.get(key)
        self._journal(tr("renommé : {avant} → {apres}").format(
            avant=seen.name if seen else key, apres=self.display(seen, key)))
        self.fill()
        self.renamed.emit(key)

    def fill(self):
        from ..hw import nano
        self._trouves = nano.sondeur().trouves()   # une seule fois pour tout le tableau
        try:
            self._remplir()
        finally:
            self._trouves = None

    def _maj_resume(self):
        n, w = len(self.watcher.devices), len(self.watcher.net_devices)
        self.onglets.button(0).setText(f"USB ({n})")
        self.onglets.button(1).setText(tr("Wi-Fi ({n})").format(n=w))
        if self._type() == "usb":
            mode = (tr("surveillance en direct") if self.watcher.live
                    else tr("relecture chaque seconde"))
            texte = trn("{n} branché", "{n} branchés", n).format(n=n) + " · " + mode
            self.summary.setToolTip("" if self.watcher.live else
                                    tr("Les événements du noyau ne sont pas disponibles : la"
                                       " liste est relue chaque seconde."))
        else:
            texte = trn("{n} connectée", "{n} connectées", w).format(n=w)
            self.summary.setToolTip("")
        self.summary.setText(texte)
        self._appliquer_colonnes(self._type())

    def _remplir(self):
        rows = self.rows()
        self._maj_resume()
        self.fill_network()
        self.table.setRowCount(len(rows))
        for r, (key, seen, dev) in enumerate(rows):
            etat, label = STATES[dev.access if dev is not None else "absent"]
            dot = _pastille(etat, label)
            if dev is not None:
                tip = "\n".join(self._noeud(x, dev) for x in dev.nodes)
                cells = [dot, self._name_cell(key, seen, tr("clé : {cle}").format(cle=key),
                                              dev=dev),
                         self._access_cell(dev, tip),
                         self._pepit_cell(seen, dev), _item(seen.vid_pid, mono=True),
                         _item(dev.port, mono=True),
                         _item(dev.speed_label), _item(f"{dev.max_power} mA"),
                         _item(_fois(seen.plugs)), _item(seen.first),
                         _item(tr("maintenant"))]
            else:
                ports = ", ".join(seen.ports)
                vus = tr("ports vus : {ports}").format(ports=ports)
                cells = [dot, self._name_cell(key, seen, vus, True),
                         _item("", None, True),
                         _item(usb.affichable(seen.pepit), None, True), _item(seen.vid_pid, None, True, True),
                         _item(seen.ports[-1] if seen.ports else "", vus, True, True),
                         _item("", None, True), _item("", None, True),
                         _item(_fois(seen.plugs), None, True),
                         _item(seen.first, None, True),
                         _item(seen.last, None, True)]
            self.table.removeCellWidget(r, 2)
            for c, it in enumerate(cells):
                self.table.setItem(r, c, it)
            if dev is not None:
                button = self._access_button(dev)
                if button is not None:
                    self.table.setCellWidget(r, 2, button)
                    # la colonne se règle sur les cases, pas sur les widgets posés dessus
                    button.ensurePolished()
                    hint = button.sizeHint()
                    self.table.item(r, 2).setData(
                        Qt.SizeHintRole, QSize(hint.width() + 16, hint.height()))

    @staticmethod
    def _noeud(x, dev):
        """Une ligne de l'infobulle des nœuds : chemin, type, accès."""
        ligne = tr("{chemin} ({type}) : {acces}").format(
            chemin=x.path, type=x.kind, acces=tr("accessible") if x.access else tr("refusé"))
        if x not in dev.useful_nodes:
            ligne = tr("{ligne} — non utilisé par Pepit").format(ligne=ligne)
        return ligne

    def fill_network(self):
        ports = self.watcher.iocp_ports
        self.net_note.setText(
            tr("Cartes wifi connectées au cockpit (serveur IOCP, port {ports})."
               " Une carte est reconnue par son adresse MAC : son adresse IP peut changer.")
            .format(ports=", ".join(map(str, ports)))
            if ports else
            tr("Aucun serveur IOCP ouvert : le profil chargé dans la page Simulateur ne déclare"
               " pas de carte wifi. Les cartes déjà vues restent dans l'historique."))
        rows = self.rows("wifi")
        self.net_table.setRowCount(len(rows))
        for r, (key, seen, dev) in enumerate(rows):
            x = seen.extra
            if dev is not None:
                etat, label = NET_STATES["ok" if dev.cards else "inconnue"]
                cells = [_pastille(etat, label),
                         self._name_cell(key, seen, tr("clé : {cle}").format(cle=key)),
                         _item(", ".join(dev.cards) or "—"),
                         _item(usb.affichable(x.get("variables", ""))),
                         _item(dev.ip, tr("ports IOCP : {port}").format(port=dev.tcp_port),
                               mono=True),
                         _item(dev.mac, mono=True), _item(dev.vendor),
                         _item(_fois(seen.plugs)), _item(seen.first),
                         _item(tr("maintenant"))]
            else:
                etat, label = NET_STATES["absent"]
                ips = ", ".join(seen.ports)
                vues = tr("adresses vues : {ips}").format(ips=ips)
                cells = [_pastille(etat, label),
                         self._name_cell(key, seen, vues, True),
                         _item(x.get("cartes", ""), None, True),
                         _item(usb.affichable(x.get("variables", "")), None, True),
                         _item(seen.ports[-1] if seen.ports else "", vues, True, True),
                         _item(x.get("mac", ""), None, True, True),
                         _item(x.get("fabricant", ""), None, True),
                         _item(_fois(seen.plugs), None, True),
                         _item(seen.first, None, True),
                         _item(seen.last, None, True)]
            for c, it in enumerate(cells):
                self.net_table.setItem(r, c, it)

    # ------------------------------------------------------------ autoriser
    def _access_cell(self, dev, noeuds=""):
        """Colonne « Accès » ; son infobulle donne les nœuds du périphérique (/dev/…) et
        leur accès."""
        allowed = authorize.authorized().get((dev.vid.lower(), dev.pid.lower()))
        if dev.access == "ok" and allowed:
            tip = tr("Ouvert par le bouton « Autoriser » (règle udev : {regle},"
                     " types : {types})").format(regle=authorize.RULES,
                                                  types=", ".join(sorted(allowed)))
            return _item(tr("autorisé"), "\n".join(x for x in (tip, noeuds) if x))
        if dev.access == "ok":
            return _item(tr("ouvert"), noeuds or None)
        return _item("", noeuds or None)

    def _access_button(self, dev):
        """Bouton « Autoriser » sur une ligne dont un nœud utile est fermé."""
        if dev.access not in ("refusé", "partiel") or authorize.command(dev) is None:
            return None
        busy = dev.vid_pid in self.running
        button = QPushButton(tr("En cours…") if busy else tr("Autoriser"))
        kinds = ", ".join(authorize.kinds_needed(dev))
        if not authorize.installed():
            button.setEnabled(False)
            button.setToolTip(tr("Installez d'abord l'assistant : {script}").format(
                script=authorize.script_installation()))
        else:
            button.setEnabled(not busy)
            button.setToolTip(tr("Ouvrir l'accès ({types}) à tous les « {nom} » ({vidpid}) pour"
                                 " l'utilisateur de cette session").format(
                types=kinds, nom=dev.name, vidpid=dev.vid_pid))
        button.clicked.connect(lambda _=False, d=dev: self.authorize(d))
        return button

    def authorize(self, dev):
        text = authorize.warning(dev)
        if text and QMessageBox.question(self, tr("Autoriser ce périphérique ?"), text,
                                         QMessageBox.Yes | QMessageBox.No,
                                         QMessageBox.No) != QMessageBox.Yes:
            return
        cmd = authorize.command(dev)
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.finished.connect(lambda code, _status, d=dev, p=proc: self._authorized(d, p, code))
        proc.errorOccurred.connect(lambda _err, d=dev, p=proc: self._authorized(d, p, -1))
        self.running[dev.vid_pid] = proc
        self._journal(tr("autorisation demandée : {nom} ({vidpid}, {types})").format(
            nom=dev.name, vidpid=dev.vid_pid, types=", ".join(authorize.kinds_needed(dev))))
        proc.start(cmd[0], cmd[1:])
        self.fill()

    def _authorized(self, dev, proc, code):
        if self.running.pop(dev.vid_pid, None) is None:
            return                           # déjà traité (erreur puis fin)
        out = bytes(proc.readAll()).decode("utf-8", "replace").strip()
        self._journal(authorize.resultat(code, dev.name, dev.vid_pid, out))
        proc.deleteLater()
        self.watcher.refresh()
        QTimer.singleShot(1500, self.watcher.refresh)    # droits posés par udev un peu après

    def _journal(self, text):
        if self._ailleurs is not None:
            self._ailleurs(text)
        else:
            self.journal.ajouter(text)
