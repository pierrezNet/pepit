"""Page Périphériques : ce qui est branché en USB ou connecté en wifi, depuis quand, et
si Pepit y a accès.

Le veilleur (`UsbWatcher`) tourne dès le lancement de Pepit, page ouverte ou non : il
suit les branchements (hw/uevent.py), relit sysfs (hw/usb.py), relève les cartes wifi
connectées aux serveurs IOCP du cockpit (hw/network.py) et tient l'historique.
La page ne fait qu'afficher ce qu'il a relevé.
"""

import html
import time

from PySide6.QtCore import QObject, QProcess, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QListWidget, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from ..hw import authorize, usb
from ..hw.names import Names
from ..hw.uevent import UeventMonitor
from .winstate import remember

SETTLE = 400         # ms sans événement avant de relire (un branchement en produit une rafale)
ACL_DELAY = 2000     # ms : udev pose les droits un peu après le noyau, on relit encore
NETWORK_POLL = 2000  # ms : relevé des cartes wifi connectées

# pastille : état -> (couleur, texte)
STATES = {"ok": ("#2e9e44", "accessible"), "partiel": ("#f0a020", "accès partiel"),
          "refusé": ("#e05555", "accès refusé"), "": ("#7b8a92", "branché (pas de nœud utile)"),
          "absent": ("#4a5257", "débranché")}
COLUMNS = ["", "Périphérique", "Accès", "Pour Pepit", "VID:PID", "Port", "Vitesse", "Courant",
           "Branché", "Première fois", "Dernière fois", "Nœuds (✓ accessible)"]
# cartes wifi : état -> (couleur, texte)
NET_STATES = {"ok": ("#2e9e44", "connectée, sert le profil chargé"),
              "inconnue": ("#f0a020", "connectée, mais le profil chargé ne la déclare pas"),
              "absent": ("#4a5257", "déconnectée")}
NET_COLUMNS = ["", "Carte", "Sert (profil chargé)", "Variables IOCP", "Adresse IP", "Adresse MAC",
               "Fabricant", "Connectée", "Première fois", "Dernière fois"]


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
    t.setHorizontalHeaderLabels(columns)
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

    def __init__(self, watcher, hub=None, utilisation=None):
        super().__init__()
        self.watcher = watcher
        self.utilisation = utilisation or (lambda _port: "")   # port → qui l'utilise dans Pepit
        self.hub = hub              # concentrateur : réserver le port d'une carte à programmer
        self.settings = QSettings("pepit", "app")
        self.setWindowTitle("Pepit — périphériques")
        remember(self, "peripheriques", (1150, 600))

        body = QWidget()
        lay = QVBoxLayout(body)
        bar = QHBoxLayout()
        self.summary = QLabel()
        self.only_cockpit = QCheckBox("Matériel de simulation seulement")
        self.only_cockpit.setChecked(self.settings.value("peripheriques/cockpit", False, bool))
        self.show_absent = QCheckBox("Montrer les débranchés")
        self.show_absent.setChecked(self.settings.value("peripheriques/debranches", True, bool))
        for box, key in ((self.only_cockpit, "cockpit"), (self.show_absent, "debranches")):
            box.toggled.connect(lambda on, k=key: (
                self.settings.setValue(f"peripheriques/{k}", on), self.fill()))
        again = QPushButton("Actualiser")
        again.setToolTip("La liste se met à jour toute seule à chaque branchement. Ce bouton la"
                         " relit à la demande.")
        again.clicked.connect(watcher.refresh)
        bar.addWidget(self.summary, 1)
        bar.addWidget(self.only_cockpit)
        bar.addWidget(self.show_absent)
        bar.addWidget(again)
        lay.addLayout(bar)
        self.setup_note = QLabel(
            "Le bouton « Autoriser » ouvre l'accès à un périphérique sans mot de passe. Il"
            " demande une installation unique, à lancer dans un terminal après avoir lu le"
            f" script :  <b>{html.escape(authorize.script_installation())}</b>  puis relancer"
            " Pepit.")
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
        self.tabs.addTab(net_page, "Wifi (IOCP)")
        self.tabs.setCurrentIndex(int(self.settings.value("peripheriques/onglet", 0)))
        self.tabs.currentChanged.connect(
            lambda i: self.settings.setValue("peripheriques/onglet", i))
        self.journal = QListWidget()
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.tabs)
        holder = QWidget()
        jl = QVBoxLayout(holder)
        jl.setContentsMargins(0, 0, 0, 0)
        jl.addWidget(QLabel("Journal (depuis le lancement de Pepit)"))
        jl.addWidget(self.journal)
        split.addWidget(holder)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)
        legend = QLabel("USB : " + "   ".join(f"<span style='color:{c}'>●</span> {t}"
                                            for c, t in STATES.values())
                        + "<br>Wifi : " + "   ".join(f"<span style='color:{c}'>●</span> {t}"
                                                     for c, t in NET_STATES.values()))
        lay.addWidget(legend)
        self.setCentralWidget(body)

        watcher.updated.connect(self.on_update)
        self.fill()

    # ------------------------------------------------------------ données
    def on_update(self, changes):
        for kind, seen, dev in changes:
            port = dev.port if dev is not None else (seen.ports[-1] if seen.ports else "?")
            if seen.kind == "wifi":
                verb = {"branché": "connectée", "débranché": "déconnectée"}.get(kind, kind)
                self._journal(f"wifi {verb} : {self.display(seen)} ({port})")
                continue
            extra = f", {STATES[dev.access][1]}" if dev is not None and dev.nodes else ""
            self._journal(f"{kind} : {self.display(seen)} (port {port}{extra})")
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
            qui = self.utilisation(path)
            if qui.startswith("carte « "):
                return qui.split("« ", 1)[1].split(" »", 1)[0]      # « radar »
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
            it = _item(reconnu, f"Reconnu par Pepit. Nom de la puce USB : {seen.name}\n"
                       + tip + "\nDouble-clic ou clic droit : renommer", color)
            it.setData(Qt.UserRole, key)
            return it
        # sans numéro de série (CH340…), Linux ne distingue deux cartes du même modèle que
        # par leur prise : le nom choisi est celui de la prise, et une autre carte du même
        # modèle branchée là le porte aussi (le radar pris pour la D1 mini)
        par_prise = bool(custom) and not seen.serial and "@" in key
        prise = key.rsplit("@", 1)[-1] if par_prise else ""
        texte = f"{custom} (nom de la prise {prise})" if par_prise else (custom or seen.name)
        it = _item(texte,
                   ((f"Nom choisi. Nom annoncé : {seen.name}\n" if custom else "")
                    + (f"Ce modèle n'a pas de numéro de série : le nom est attaché à la prise"
                       f" USB {prise}. Une autre carte du même modèle branchée sur cette prise"
                       " le portera aussi.\n" if par_prise else "")
                    + tip + "\nDouble-clic ou clic droit : renommer"), color)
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
        menu.addAction("Renommer…", lambda: self.rename(key))
        dev = next((d for d in self.watcher.devices if d.key == key), None)
        if dev is not None and dev.access in ("refusé", "partiel") and \
                authorize.command(dev) is not None and authorize.installed():
            menu.addAction("Autoriser l'accès", lambda: self.authorize(dev))
        arduino = self._port_arduino(key)
        if arduino is not None:
            menu.addAction("Programmer en carte Pepit…", lambda: self.programmer(*arduino))
        if self.watcher.names.get(key):
            menu.addAction("Reprendre le nom annoncé", lambda: self._set_name(key, ""))
        seen = self.watcher.history.seen.get(key)
        if seen is not None and not seen.plugged:      # débranché : on peut l'oublier
            menu.addSeparator()
            menu.addAction("Oublier ce périphérique", lambda: self._forget(key))
        menu.exec(table.viewport().mapToGlobal(pos))

    def _pepit_cell(self, seen, dev):
        """Colonne « Pepit » : le type reconnu ; pour un port série utilisé par le cockpit,
        la carte du profil (« carte « radar » du profil bae146-jf (PEPIT RADAR 1.0) »)."""
        for n in dev.nodes:
            if n.kind == "serie":
                qui = self.utilisation(n.path)
                if qui:
                    return _item(qui, f"{n.path} : ouvert par le cockpit de Pepit")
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
            f"{'programmé' if ok else 'échec de la programmation'} : {p}"))
        dialogue.exec()

    def _forget(self, key):
        seen = self.watcher.history.seen.get(key)
        name = self.display(seen, key) if seen else key
        if self.watcher.history.forget(key):
            self._journal(f"oublié : {name}")
            self.fill()

    def rename(self, key):
        seen = self.watcher.history.seen.get(key)
        if key is None or seen is None:
            return
        name, ok = QInputDialog.getText(
            self, "Renommer le périphérique",
            f"Nom pour « {seen.name} » (vide : reprendre ce nom annoncé) :",
            text=self.watcher.names.get(key, seen.name))
        if ok:
            self._set_name(key, "" if name.strip() == seen.name else name)

    def _set_name(self, key, name):
        try:
            self.watcher.names.set(key, name)
        except OSError as e:
            self._journal(f"nom non enregistré : {e}")
            return
        seen = self.watcher.history.seen.get(key)
        self._journal(f"renommé : {seen.name if seen else key} → {self.display(seen, key)}")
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
        mode = ("surveillance en direct" if self.watcher.live
                else "relecture chaque seconde (événements du noyau indisponibles)")
        self.summary.setText(f"{n} périphérique(s) USB branché(s), {w} carte(s) wifi"
                             f" connectée(s) — {mode}")
        self.tabs.setTabText(0, f"USB ({n})")
        self.tabs.setTabText(1, f"Wifi (IOCP) ({w})")
        self.fill_network()
        self.table.setRowCount(len(rows))
        for r, (key, seen, dev) in enumerate(rows):
            state = dev.access if dev is not None else "absent"
            color, label = STATES[state]
            grey = STATES["absent"][0] if dev is None else None
            dot = _item("●", label, color)
            dot.setTextAlignment(Qt.AlignCenter)
            if dev is not None:
                nodes = ", ".join(f"{x.name} {'✓' if x.access else '✗'}" for x in dev.nodes)
                tip = "\n".join(f"{x.path} ({x.kind}) : {'accessible' if x.access else 'refusé'}"
                                f"{'' if x in dev.useful_nodes else ' — non utilisé par Pepit'}"
                                for x in dev.nodes)
                cells = [dot, self._name_cell(key, seen, f"clé : {key}", dev=dev),
                         self._access_cell(dev),
                         self._pepit_cell(seen, dev), _item(seen.vid_pid), _item(dev.port),
                         _item(dev.speed_label), _item(f"{dev.max_power} mA"),
                         _item(f"{seen.plugs} fois"), _item(seen.first), _item("maintenant"),
                         _item(nodes, tip or None)]
            else:
                ports = ", ".join(seen.ports)
                cells = [dot, self._name_cell(key, seen, f"ports vus : {ports}", grey),
                         _item("", None, grey),
                         _item(seen.pepit, None, grey), _item(seen.vid_pid, None, grey),
                         _item(seen.ports[-1] if seen.ports else "", f"ports vus : {ports}", grey),
                         _item("", None, grey), _item("", None, grey),
                         _item(f"{seen.plugs} fois", None, grey), _item(seen.first, None, grey),
                         _item(seen.last, None, grey), _item("", None, grey)]
            self.table.removeCellWidget(r, 2)
            for c, it in enumerate(cells):
                self.table.setItem(r, c, it)
            if dev is not None:
                button = self._access_button(dev)
                if button is not None:
                    self.table.setCellWidget(r, 2, button)

    def fill_network(self):
        ports = self.watcher.iocp_ports
        self.net_note.setText(
            f"Cartes wifi connectées au cockpit (serveur IOCP, port {', '.join(map(str, ports))})."
            " Une carte est reconnue par son adresse MAC : son adresse IP peut changer."
            if ports else
            "Aucun serveur IOCP ouvert : le profil chargé dans la page Simulateur ne déclare pas"
            " de carte wifi. Les cartes déjà vues restent dans l'historique.")
        rows = self.rows("wifi")
        self.net_table.setRowCount(len(rows))
        for r, (key, seen, dev) in enumerate(rows):
            x = seen.extra
            if dev is not None:
                color, label = NET_STATES["ok" if dev.cards else "inconnue"]
                cells = [_item("●", label, color), self._name_cell(key, seen, f"clé : {key}"),
                         _item(", ".join(dev.cards) or "—"), _item(x.get("variables", "")),
                         _item(dev.ip, f"ports IOCP : {dev.tcp_port}"), _item(dev.mac),
                         _item(dev.vendor), _item(f"{seen.plugs} fois"), _item(seen.first),
                         _item("maintenant")]
            else:
                grey, label = NET_STATES["absent"]
                ips = ", ".join(seen.ports)
                cells = [_item("●", label, grey),
                         self._name_cell(key, seen, f"adresses vues : {ips}", grey),
                         _item(x.get("cartes", ""), None, grey),
                         _item(x.get("variables", ""), None, grey),
                         _item(seen.ports[-1] if seen.ports else "", f"adresses vues : {ips}", grey),
                         _item(x.get("mac", ""), None, grey),
                         _item(x.get("fabricant", ""), None, grey),
                         _item(f"{seen.plugs} fois", None, grey), _item(seen.first, None, grey),
                         _item(seen.last, None, grey)]
            cells[0].setTextAlignment(Qt.AlignCenter)
            for c, it in enumerate(cells):
                self.net_table.setItem(r, c, it)

    # ------------------------------------------------------------ autoriser
    def _access_cell(self, dev):
        allowed = authorize.authorized().get((dev.vid.lower(), dev.pid.lower()))
        if dev.access == "ok" and allowed:
            return _item("autorisé", "Ouvert par le bouton « Autoriser » (règle udev :"
                         f" {authorize.RULES}, types : {', '.join(sorted(allowed))})")
        if dev.access == "ok":
            return _item("ouvert")
        return _item("")

    def _access_button(self, dev):
        """Bouton « Autoriser » sur une ligne dont un nœud utile est fermé."""
        if dev.access not in ("refusé", "partiel") or authorize.command(dev) is None:
            return None
        busy = dev.vid_pid in self.running
        button = QPushButton("En cours…" if busy else "Autoriser")
        kinds = ", ".join(authorize.kinds_needed(dev))
        if not authorize.installed():
            button.setEnabled(False)
            button.setToolTip("Installez d'abord l'assistant : "
                              + authorize.script_installation())
        else:
            button.setEnabled(not busy)
            button.setToolTip(f"Ouvrir l'accès ({kinds}) à tous les « {dev.name} »"
                              f" ({dev.vid_pid}) pour l'utilisateur de cette session")
        button.clicked.connect(lambda _=False, d=dev: self.authorize(d))
        return button

    def authorize(self, dev):
        text = authorize.warning(dev)
        if text and QMessageBox.question(self, "Autoriser ce périphérique ?", text,
                                         QMessageBox.Yes | QMessageBox.No,
                                         QMessageBox.No) != QMessageBox.Yes:
            return
        cmd = authorize.command(dev)
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.finished.connect(lambda code, _status, d=dev, p=proc: self._authorized(d, p, code))
        proc.errorOccurred.connect(lambda _err, d=dev, p=proc: self._authorized(d, p, -1))
        self.running[dev.vid_pid] = proc
        self._journal(f"autorisation demandée : {dev.name} ({dev.vid_pid},"
                      f" {', '.join(authorize.kinds_needed(dev))})")
        proc.start(cmd[0], cmd[1:])
        self.fill()

    def _authorized(self, dev, proc, code):
        if self.running.pop(dev.vid_pid, None) is None:
            return                           # déjà traité (erreur puis fin)
        out = bytes(proc.readAll()).decode("utf-8", "replace").strip()
        if code == 0:
            self._journal(f"accès ouvert : {dev.name} ({dev.vid_pid})")
        elif code in (126, 127):             # pkexec : refus de polkit ou fenêtre fermée
            self._journal(f"autorisation refusée par le système : {dev.name} — {out}")
        else:
            self._journal(f"échec de l'autorisation ({code}) : {dev.name} — {out}")
        proc.deleteLater()
        self.watcher.refresh()
        QTimer.singleShot(1500, self.watcher.refresh)    # droits posés par udev un peu après

    def _journal(self, text):
        self.journal.insertItem(0, f"{time.strftime('%H:%M:%S')}   {text}")
