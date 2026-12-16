"""Page Périphériques : ce qui est branché en USB ou connecté en wifi, depuis quand, et
si Pepit y a accès.

Le veilleur (`UsbWatcher`) tourne dès le lancement de Pepit, page ouverte ou non : il
suit les branchements (hw/uevent.py), relit sysfs (hw/usb.py), relève les cartes wifi
connectées aux serveurs IOCP du cockpit (hw/network.py) et tient l'historique.
La page ne fait qu'afficher ce qu'il a relevé.
"""

import html

from PySide6.QtCore import QObject, QProcess, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from .. import langues
from ..hw import authorize, usb
from ..hw.names import Names
from ..hw.uevent import UeventMonitor
from ..langues import N_, tr
from .winstate import remember
from .journal import Journal

SETTLE = 400         # ms sans événement avant de relire (un branchement en produit une rafale)
ACL_DELAY = 2000     # ms : udev pose les droits un peu après le noyau, on relit encore
NETWORK_POLL = 2000  # ms : relevé des cartes wifi connectées

# pastille : état -> (couleur, texte)
STATES = {"ok": ("#2e9e44", N_("accessible")), "partiel": ("#f0a020", N_("accès partiel")),
          "refusé": ("#e05555", N_("accès refusé")),
          "": ("#7b8a92", N_("branché (pas de nœud utile)")),
          "absent": ("#4a5257", N_("débranché"))}
COLUMNS = ["", N_("Périphérique"), N_("Accès"), N_("Pour Pepit"), "VID:PID", N_("Port"),
           N_("Vitesse"), N_("Courant"), N_("Branché"), N_("Première fois"), N_("Dernière fois"),
           N_("Nœuds (✓ accessible)")]
# cartes wifi : état -> (couleur, texte)
NET_STATES = {"ok": ("#2e9e44", N_("connectée, sert le profil chargé")),
              "inconnue": ("#f0a020", N_("connectée, mais le profil chargé ne la déclare pas")),
              "absent": ("#4a5257", N_("déconnectée"))}
NET_COLUMNS = ["", N_("Carte"), N_("Sert (profil chargé)"), N_("Variables IOCP"),
               N_("Adresse IP"), N_("Adresse MAC"), N_("Fabricant"), N_("Connectée"),
               N_("Première fois"), N_("Dernière fois")]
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
    t.setHorizontalHeaderLabels([langues.tr(c) for c in columns])
    t.verticalHeader().hide()
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setAlternatingRowColors(True)
    head = t.horizontalHeader()
    head.setSectionResizeMode(QHeaderView.ResizeToContents)
    head.setStretchLastSection(True)
    return t


def _item(text, tip=None, color=None):
    it = QTableWidgetItem(text)
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if tip:
        it.setToolTip(tip)
    if color:
        it.setForeground(QBrush(QColor(color)))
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

        body = QWidget()
        lay = QVBoxLayout(body)
        bar = QHBoxLayout()
        self.summary = QLabel()
        self.only_cockpit = QCheckBox(tr("Matériel de simulation seulement"))
        self.only_cockpit.setChecked(self.settings.value("peripheriques/cockpit", False, bool))
        self.show_absent = QCheckBox(tr("Montrer les débranchés"))
        self.show_absent.setChecked(self.settings.value("peripheriques/debranches", True, bool))
        for box, key in ((self.only_cockpit, "cockpit"), (self.show_absent, "debranches")):
            box.toggled.connect(lambda on, k=key: (
                self.settings.setValue(f"peripheriques/{k}", on), self.fill()))
        again = QPushButton(tr("Actualiser"))
        again.setToolTip(tr("La liste se met à jour toute seule à chaque branchement. Ce bouton la"
                            " relit à la demande."))
        again.clicked.connect(watcher.refresh)
        bar.addWidget(self.summary, 1)
        bar.addWidget(self.only_cockpit)
        bar.addWidget(self.show_absent)
        bar.addWidget(again)
        lay.addLayout(bar)
        self.setup_note = QLabel(
            tr("Le bouton « Autoriser » ouvre l'accès à un périphérique sans mot de passe. Il"
               " demande une installation unique, à lancer dans un terminal après avoir lu le"
               " script :  <b>{script}</b>  puis relancer Pepit.")
            .format(script=html.escape(authorize.script_installation())))
        self.setup_note.setWordWrap(True)
        self.setup_note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setup_note.setStyleSheet("background:#f0c040; color:#111; padding:6px;")
        self.setup_note.setVisible(not authorize.installed())
        lay.addWidget(self.setup_note)
        self.running = {}                    # vid:pid -> QProcess (autorisation en cours)

        self.table = _table(COLUMNS)
        self.net_table = _table(NET_COLUMNS)
        self.net_note = QLabel()
        self.net_note.setWordWrap(True)
        net_page = QWidget()
        nl = QVBoxLayout(net_page)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.addWidget(self.net_note)
        nl.addWidget(self.net_table, 1)
        for table in (self.table, self.net_table):
            table.setContextMenuPolicy(Qt.CustomContextMenu)
            table.customContextMenuRequested.connect(
                lambda pos, t=table: self._context_menu(t, pos))
            table.cellDoubleClicked.connect(
                lambda row, col, t=table: self.rename(self._key_at(t, row)) if col == 1 else None)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.table, "USB")
        self.tabs.addTab(net_page, tr("Wifi (IOCP)"))
        self.tabs.setCurrentIndex(int(self.settings.value("peripheriques/onglet", 0)))
        self.tabs.currentChanged.connect(
            lambda i: self.settings.setValue("peripheriques/onglet", i))
        self.journal = Journal(heure=True)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.tabs)
        holder = QWidget()
        jl = QVBoxLayout(holder)
        jl.setContentsMargins(0, 0, 0, 0)
        jl.addWidget(QLabel(tr("Journal (depuis le lancement de Pepit)")))
        jl.addWidget(self.journal)
        split.addWidget(holder)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)
        def pastilles(etats):
            return "   ".join(f"<span style='color:{c}'>●</span> {langues.tr(t)}"
                              for c, t in etats.values())
        legend = QLabel(tr("USB : {usb}<br>Wifi : {wifi}")
                        .format(usb=pastilles(STATES), wifi=pastilles(NET_STATES)))
        lay.addWidget(legend)
        self.setCentralWidget(body)

        watcher.updated.connect(self.on_update)
        self.fill()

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

    def _name_cell(self, key, seen, tip, color=None, dev=None):
        custom = self.watcher.names.get(key)
        reconnu = "" if custom else self._nom_reconnu(dev)
        if reconnu:
            it = _item(reconnu, tr("Reconnu par Pepit. Nom de la puce USB : {nom}").format(
                nom=seen.name) + "\n" + tip + "\n" + tr("Double-clic ou clic droit : renommer"),
                color)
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
                    + tip + "\n" + tr("Double-clic ou clic droit : renommer")), color)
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
        if key is None:
            return
        menu = QMenu(self)
        menu.addAction(tr("Renommer…"), lambda: self.rename(key))
        dev = next((d for d in self.watcher.devices if d.key == key), None)
        if dev is not None and dev.access in ("refusé", "partiel") and \
                authorize.command(dev) is not None and authorize.installed():
            menu.addAction(tr("Autoriser l'accès"), lambda: self.authorize(dev))
        arduino = self._port_arduino(key)
        if arduino is not None:
            menu.addAction(tr("Programmer en carte Pepit…"), lambda: self.programmer(*arduino))
        if self.watcher.names.get(key):
            menu.addAction(tr("Reprendre le nom annoncé"), lambda: self._set_name(key, ""))
        seen = self.watcher.history.seen.get(key)
        if seen is not None and not seen.plugged:      # débranché : on peut l'oublier
            menu.addSeparator()
            menu.addAction(tr("Oublier ce périphérique"), lambda: self._forget(key))
        menu.exec(table.viewport().mapToGlobal(pos))

    def _pepit_cell(self, seen, dev):
        """Colonne « Pepit » : le type reconnu ; pour un port série utilisé par le cockpit,
        la carte du profil (« carte « radar » du profil bae146-jf (PEPIT RADAR 1.0) »)."""
        for n in dev.nodes:
            if n.kind == "serie":
                qui = self.utilisation(n.path)
                if qui:
                    return _item(qui, tr("{port} : ouvert par le cockpit de Pepit").format(
                        port=n.path))
        return _item(seen.pepit)

    def _port_arduino(self, key):
        """(port série /dev/ttyUSB0, VID:PID) du périphérique, si c'est une puce d'Arduino
        branchée ; sinon None."""
        from ..hw import nano
        for dev in self.watcher.devices:
            if dev.key == key and dev.vid_pid.lower() in nano.PUCES:
                serie = [n for n in dev.nodes if n.kind == "serie"]
                return (serie[0].path, dev.vid_pid) if serie else None
        return None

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

    def _remplir(self):
        rows = self.rows()
        n, w = len(self.watcher.devices), len(self.watcher.net_devices)
        mode = (tr("surveillance en direct") if self.watcher.live
                else tr("relecture chaque seconde (événements du noyau indisponibles)"))
        self.summary.setText(tr("{n} périphérique(s) USB branché(s), {w} carte(s) wifi"
                                " connectée(s) — {mode}").format(n=n, w=w, mode=mode))
        self.tabs.setTabText(0, f"USB ({n})")
        self.tabs.setTabText(1, tr("Wifi (IOCP) ({n})").format(n=w))
        self.fill_network()
        self.table.setRowCount(len(rows))
        for r, (key, seen, dev) in enumerate(rows):
            state = dev.access if dev is not None else "absent"
            color, label = STATES[state]
            grey = STATES["absent"][0] if dev is None else None
            dot = _item("●", langues.tr(label), color)
            dot.setTextAlignment(Qt.AlignCenter)
            if dev is not None:
                nodes = ", ".join(f"{x.name} {'✓' if x.access else '✗'}" for x in dev.nodes)
                tip = "\n".join(self._noeud(x, dev) for x in dev.nodes)
                cells = [dot, self._name_cell(key, seen, tr("clé : {cle}").format(cle=key),
                                              dev=dev),
                         self._access_cell(dev),
                         self._pepit_cell(seen, dev), _item(seen.vid_pid), _item(dev.port),
                         _item(dev.speed_label), _item(f"{dev.max_power} mA"),
                         _item(tr("{n} fois").format(n=seen.plugs)), _item(seen.first),
                         _item(tr("maintenant")), _item(nodes, tip or None)]
            else:
                ports = ", ".join(seen.ports)
                vus = tr("ports vus : {ports}").format(ports=ports)
                cells = [dot, self._name_cell(key, seen, vus, grey),
                         _item("", None, grey),
                         _item(seen.pepit, None, grey), _item(seen.vid_pid, None, grey),
                         _item(seen.ports[-1] if seen.ports else "", vus, grey),
                         _item("", None, grey), _item("", None, grey),
                         _item(tr("{n} fois").format(n=seen.plugs), None, grey),
                         _item(seen.first, None, grey),
                         _item(seen.last, None, grey), _item("", None, grey)]
            self.table.removeCellWidget(r, 2)
            for c, it in enumerate(cells):
                self.table.setItem(r, c, it)
            if dev is not None:
                button = self._access_button(dev)
                if button is not None:
                    self.table.setCellWidget(r, 2, button)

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
                color, label = NET_STATES["ok" if dev.cards else "inconnue"]
                cells = [_item("●", langues.tr(label), color),
                         self._name_cell(key, seen, tr("clé : {cle}").format(cle=key)),
                         _item(", ".join(dev.cards) or "—"), _item(x.get("variables", "")),
                         _item(dev.ip, tr("ports IOCP : {port}").format(port=dev.tcp_port)),
                         _item(dev.mac), _item(dev.vendor),
                         _item(tr("{n} fois").format(n=seen.plugs)), _item(seen.first),
                         _item(tr("maintenant"))]
            else:
                grey, label = NET_STATES["absent"]
                ips = ", ".join(seen.ports)
                vues = tr("adresses vues : {ips}").format(ips=ips)
                cells = [_item("●", langues.tr(label), grey),
                         self._name_cell(key, seen, vues, grey),
                         _item(x.get("cartes", ""), None, grey),
                         _item(x.get("variables", ""), None, grey),
                         _item(seen.ports[-1] if seen.ports else "", vues, grey),
                         _item(x.get("mac", ""), None, grey),
                         _item(x.get("fabricant", ""), None, grey),
                         _item(tr("{n} fois").format(n=seen.plugs), None, grey),
                         _item(seen.first, None, grey),
                         _item(seen.last, None, grey)]
            cells[0].setTextAlignment(Qt.AlignCenter)
            for c, it in enumerate(cells):
                self.net_table.setItem(r, c, it)

    # ------------------------------------------------------------ autoriser
    def _access_cell(self, dev):
        allowed = authorize.authorized().get((dev.vid.lower(), dev.pid.lower()))
        if dev.access == "ok" and allowed:
            return _item(tr("autorisé"),
                         tr("Ouvert par le bouton « Autoriser » (règle udev : {regle},"
                            " types : {types})").format(regle=authorize.RULES,
                                                         types=", ".join(sorted(allowed))))
        if dev.access == "ok":
            return _item(tr("ouvert"))
        return _item("")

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
        self.journal.ajouter(text)
