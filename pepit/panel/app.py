"""Application « panneau virtuel » : lit la configuration, connecte les cartes, affiche les instruments.

Lancement : .venv/bin/python -m pepit.panel [config/avions/rj85-simule | dossier d'avion | fichier .yaml]
"""

import html
import logging
import os
import sys
import time

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu,
                               QPushButton, QScrollArea, QSplitter, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from .. import langues
from ..gui import erreurs
from ..gui.journal import Journal
from ..langues import N_, tr, trn
from ..logic import config
from ..logic.dme_indicator import DmeIndicator
from ..logic.gauges import Gauge
from ..logic.radio_panel import RadioPanel
from ..logic.sim_controls import Commands, Keypad, SimLeds
from ..logic.cdu_screen import CduScreen
from ..logic.ufmc_screen import UfmcScreen

from .annonces import AnnoncesWidget
from .planche import PlancheWidget
from .sommaire import COULEURS, Sommaire, legende

from ..logic import sommaire
from ..logic.annunciator_panel import AnnunciatorPanel
from ..logic.planche import Planche
from ..logic.rj_autopilot import RjAutopilot
from ..gui.qtenv import prepare
from ..gui.winstate import remember
from ..logic.engine import Engine
from ..logic import profiles
from ..sim import adresse, launcher
from ..sim.balise import Balise

from .liaison import CLE as CLE_ADRESSE, LiaisonDialog
from .commandes import CommandsWidget, ControlWidget, ModesWidget, SimLedsWidget
from .instruments import (AutopilotWidget, CduScreenWidget, DmeWidget, GaugeWidget,
                          KeypadWidget, RadioWidget)

log = logging.getLogger(__name__)
PROFIL_INVALIDE = N_("Profil invalide")     # titre du bandeau, et sa clé (même langue)


class _ListeProfils(QComboBox):
    """Liste des profils relue à chaque ouverture : un dossier créé, renommé ou supprimé à
    la main dans config/avions/ y apparaît sans relancer Pepit."""

    def __init__(self, relire):
        super().__init__()
        self._relire = relire

    def showPopup(self):
        self._relire()
        super().showPopup()


class PanelWindow(QMainWindow):
    # profil changé (choix dans la liste, avion chargé, autre lanceur) : chemin du dossier
    profile_changed = Signal(str)

    def __init__(self, path, hub=None):
        super().__init__()
        self.path = path
        self.hub = hub            # cartes partagées avec le banc (None : le moteur ouvre les siennes)
        self.engine = None
        self.widgets = {}
        self.settings = QSettings("pepit", "app")
        self._aircraft = ""       # dernier avion vu dans X-Plane (choix automatique du profil)
        self._xplane = None       # X-Plane lancé par Pepit (processus)
        self.balise = Balise()    # X-Plane qui s'annoncent sur le réseau (ou sur cette machine)
        self.annonces = []
        self.choix = None         # où joindre X-Plane (sim/adresse.Choix)
        self._profil_sim = (adresse.LOCALE, adresse.PORT)   # host et port écrits dans le profil
        self.setWindowTitle(tr("Pepit — simulateur ({path})").format(path=path))
        remember(self, "cockpit_virtuel", (1200, 700))   # position et taille mémorisées

        central = QWidget()
        self.root = QVBoxLayout(central)
        tools = QHBoxLayout()
        tools.addWidget(QLabel(tr("Profil :")))
        self.profile_box = _ListeProfils(self._fill_profiles)
        self.profile_box.setToolTip(tr("Dossier de config/avions/ : cartes, instruments et"
                                       " liaison de cet avion"))
        self.profile_box.activated.connect(self._profile_chosen)
        tools.addWidget(self.profile_box)
        self.auto = QCheckBox(tr("Changer de profil avec l'avion d'X-Plane"))
        self.auto.setToolTip(tr("Coché : quand X-Plane charge un autre avion, Pepit passe tout"
                                " seul au profil de cet avion (celui dont le sim.yaml dit"
                                " « avion: C172 »).\nDécoché : le profil choisi dans la liste"
                                " reste, quel que soit l'avion."))
        self.auto.setChecked(self.settings.value("simulateur/profil_auto", True, bool))
        self.auto.toggled.connect(lambda on: self.settings.setValue("simulateur/profil_auto", on))
        tools.addWidget(self.auto)
        self.nouveau_btn = QPushButton(tr("Nouveau profil…"))
        self.nouveau_btn.setToolTip(tr("Crée le profil de l'avion chargé dans X-Plane :"
                                       " l'assistant de la page Cartes y mettra ses commandes"))
        self.nouveau_btn.clicked.connect(self.nouveau_profil)
        tools.addWidget(self.nouveau_btn)
        tools.addStretch()
        self.realigner_btn = QPushButton(tr("Réaligner le cockpit"))
        self.realigner_btn.setToolTip(tr("Renvoie à X-Plane la position de tout le matériel"
                                         " du cockpit (interrupteurs, leviers…), comme à la"
                                         " connexion : après un rechargement de l'avion, par"
                                         " exemple."))
        self.realigner_btn.setEnabled(False)
        self.realigner_btn.clicked.connect(self.realigner)
        tools.addWidget(self.realigner_btn)
        self.xplane_btn = QPushButton(tr("Lancer X-Plane"))
        self.xplane_btn.clicked.connect(self.launch_xplane)
        tools.addWidget(self.xplane_btn)
        pick = QToolButton()
        pick.setText(tr("Réglages X-Plane"))
        pick.setPopupMode(QToolButton.InstantPopup)
        pick.setToolTip(tr("Où est X-Plane : son exécutable, ou la machine du réseau qui le"
                           " fait tourner"))
        menu = QMenu(pick)
        menu.addAction(tr("Exécutable d'X-Plane…"), self._pick_xplane)
        menu.addAction(tr("Adresse d'X-Plane (autre machine du réseau)…"), self.regler_adresse)
        pick.setMenu(menu)
        tools.addWidget(pick)
        reload_btn = QPushButton(tr("Relire le profil"))
        reload_btn.setToolTip(tr("Pepit relit déjà tout seul un fichier du profil modifié dans"
                                 " un éditeur. Ce bouton force la relecture (après avoir corrigé"
                                 " une erreur, par exemple) et rouvre les cartes."))
        reload_btn.clicked.connect(self.load)
        tools.addWidget(reload_btn)
        self.root.addLayout(tools)
        self.cards_label = QLabel()
        self.cards_label.setTextFormat(Qt.RichText)
        self.cards_label.setWordWrap(True)
        self.root.addWidget(self.cards_label)

        # les instruments : une liste à gauche (elle défile, quel que soit leur nombre),
        # la vue de l'instrument choisi à droite
        self.pages = {}                   # instrument -> sa vue
        self.sommaire = Sommaire()
        self.sommaire.choisi.connect(self._choisir)
        self.sommaire.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sommaire.customContextMenuRequested.connect(self._menu_instrument)
        self.stack = QStackedWidget()
        side = QWidget()
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.addWidget(self.sommaire, 1)
        legend = QLabel(legende())
        legend.setWordWrap(True)
        legend.setStyleSheet("padding:2px 4px;")
        side_lay.addWidget(legend)
        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(side)
        self.split.addWidget(self.stack)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([240, 960])
        state = self.settings.value("simulateur/separateur")
        if state is not None:
            self.split.restoreState(state)
        self.split.splitterMoved.connect(
            lambda *_: self.settings.setValue("simulateur/separateur", self.split.saveState()))
        self.root.addWidget(self.split, 1)

        # le journal, replié par défaut : la hauteur va aux instruments
        self.log_btn = QToolButton()
        self.log_btn.setCheckable(True)
        self.log_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.log_btn.setAutoRaise(True)
        self.log = Journal(heure=True, hauteur=160)
        self._unseen = 0                  # messages arrivés journal replié
        self.log_btn.toggled.connect(self._show_log)
        self.root.addWidget(self.log_btn)
        self.root.addWidget(self.log)
        self.log_btn.setChecked(self.settings.value("simulateur/journal", False, bool))
        self._show_log(self.log_btn.isChecked())
        self.setCentralWidget(central)

        self.tick = QTimer(self, interval=20, timeout=self._step)
        self.retry = QTimer(self, interval=2000, timeout=self._connect)
        self.watch = QTimer(self, interval=2000, timeout=self._watch_xplane)
        self._fill_profiles()
        self._watch_xplane()
        self.watch.start()
        self.load()

    # ------------------------------------------------------------ profils
    def _fill_profiles(self):
        """Trois rubriques titrées : vos avions d'X-Plane, les avions simulés par Pepit seul
        (RJ85), les exemples fournis."""
        tous = profiles.list_profiles()
        self.profiles = [p for r in profiles.RUBRIQUES for p in tous if profiles.rubrique(p) == r]
        self.profile_box.clear()
        modele = self.profile_box.model()
        for r in profiles.RUBRIQUES:
            membres = [p for p in self.profiles if profiles.rubrique(p) == r]
            if not membres:
                continue
            self.profile_box.addItem(langues.tr(r).upper())      # titre : pas choisissable
            titre = modele.item(self.profile_box.count() - 1)
            titre.setEnabled(False)
            f = titre.font()
            f.setBold(True)
            titre.setFont(f)
            for p in membres:
                planes = f"  ({', '.join(p.aircraft)})" if p.aircraft else ""
                self.profile_box.addItem(p.name + planes, p.path)
        self._sync_box()

    def _sync_box(self):
        for i in range(self.profile_box.count()):
            path = self.profile_box.itemData(i)
            if path and profiles.same(path, self.path):
                self.profile_box.setCurrentIndex(i)
                return
        absent = not os.path.isdir(self.path if os.path.isabs(self.path)
                                   else os.path.join(profiles.ROOT, self.path))
        self.profile_box.addItem(self.path + (tr("  — dossier introuvable") if absent else ""),
                                 self.path)              # dossier hors de config/avions, ou parti
        self.profile_box.setCurrentIndex(self.profile_box.count() - 1)

    def _profile_chosen(self, index):
        path = self.profile_box.itemData(index)
        if path and not profiles.same(path, self.path):
            self.set_profile(path)

    def set_profile(self, path):
        """Change de profil d'avion (dossier de config/avions/) et le recharge."""
        self.path = path
        self.setWindowTitle(tr("Pepit — simulateur ({path})").format(path=path))
        self._sync_box()
        self.load()
        self.profile_changed.emit(path)

    def _follow_aircraft(self):
        """X-Plane a chargé un autre avion : prendre son profil, s'il y en a un.
        Vrai si le profil a changé."""
        plane = self.engine.aircraft if self.engine else ""
        if not plane or plane == self._aircraft:
            return False              # rien de reçu (moteur rechargé, X-Plane absent) ou inchangé
        self._aircraft = plane
        self._nouveau_texte()
        if not self.auto.isChecked():
            return False
        target = profiles.profile_for(plane, self.profiles)
        if target is None:
            self._log(tr("avion {plane} : aucun profil ne le déclare (sim.yaml, « avion: »),"
                         " profil inchangé ; « Créer le profil du {plane} » en haut")
                      .format(plane=plane))
        elif not profiles.same(target.path, self.path):
            self._log(tr("avion {plane} chargé dans X-Plane : profil {profil}")
                      .format(plane=plane, profil=target.name))
            self.set_profile(target.path)
            return True
        return False

    def _nouveau_texte(self):
        """« Créer le profil du C172… » quand l'avion chargé n'a pas encore de profil."""
        plane = self._aircraft
        manque = bool(plane) and profiles.profile_for(plane, self.profiles) is None
        self.nouveau_btn.setText(tr("Créer le profil du {plane}…").format(plane=plane) if manque
                                 else tr("Nouveau profil…"))
        self.nouveau_btn.setStyleSheet("font-weight:bold; color:#f0c040;" if manque else "")

    def nouveau_profil(self):
        """Crée le profil de l'avion chargé dans X-Plane (ou d'un code OACI saisi) et le
        charge : l'assistant de la page Cartes y écrira ses commandes."""
        plane = self._aircraft or (self.engine.aircraft if self.engine else "")
        if not plane:
            plane, ok = QInputDialog.getText(
                self, tr("Nouveau profil"), tr("X-Plane ne dit pas quel avion est chargé.\n"
                                               "Code OACI de l'avion (C172, B738, B462…) :"))
            if not ok:
                return
        nom, ok = QInputDialog.getText(
            self, tr("Nouveau profil"),
            tr("Profil de l'avion {plane}. Nom du dossier (config/avions/…) :")
            .format(plane=plane.upper()),
            text=plane.strip().lower())
        if not ok:
            return
        try:
            path = profiles.creer(plane, nom)
        except (ValueError, OSError) as e:
            erreurs.signaler(str(e), titre=tr("Nouveau profil"))
            return
        self._log(tr("profil créé : {path} (avion {plane})")
                  .format(path=path, plane=plane.upper()))
        self._fill_profiles()
        self.set_profile(path)
        self._nouveau_texte()

    # ------------------------------------------------------------ X-Plane
    def xplane_path(self):
        return self.settings.value("xplane", "") or launcher.find()

    def reglage_adresse(self):
        return str(self.settings.value(CLE_ADRESSE, adresse.AUTO) or adresse.AUTO)

    def _choisir_adresse(self):
        """Où joindre X-Plane, d'après le réglage, les balises entendues et le profil."""
        self.annonces = self.balise.poll()
        self.choix = adresse.choisir(self.reglage_adresse(), self.annonces, self._profil_sim)
        return self.choix

    def _suivre_adresse(self):
        """X-Plane trouvé ailleurs, ou réglage changé : la liaison suit, sans relire le profil."""
        choix = self._choisir_adresse()
        if self.engine and self.engine.changer_adresse(*choix.cle):
            self._log(tr("X-Plane : {machine} ({pourquoi})").format(machine=str(choix),
                                                                    pourquoi=choix.pourquoi))
            self._show_status()

    def regler_adresse(self):
        d = LiaisonDialog(self, self.reglage_adresse(), lambda: self.balise.poll())
        if d.exec():
            self.settings.setValue(CLE_ADRESSE, d.reglage())
            self._suivre_adresse()
            self._watch_xplane()

    def realigner(self):
        if self.engine and self.engine.realigner():
            self._log(tr("cockpit réaligné : position du matériel renvoyée à X-Plane"))

    def _watch_xplane(self):
        self.realigner_btn.setEnabled(bool(self.engine and self.engine.sim_connected))
        if self._xplane is not None and self._xplane.poll() is not None:
            self._xplane = None                    # X-Plane lancé par Pepit puis quitté
        self._suivre_adresse()
        path = self.xplane_path()
        if self.choix is not None and not self.choix.local:      # X-Plane sur un autre PC
            self.xplane_btn.setText(tr("X-Plane sur {machine}").format(machine=str(self.choix)))
            self.xplane_btn.setEnabled(False)
            self.xplane_btn.setToolTip(tr("X-Plane tourne sur une autre machine ({pourquoi}) :"
                                          " lancez-le là-bas. Réglage : bouton « Réglages"
                                          " X-Plane ».").format(pourquoi=self.choix.pourquoi))
        elif launcher.running(path) or (self.engine and self.engine.sim_connected):
            self.xplane_btn.setText(tr("X-Plane est lancé"))
            self.xplane_btn.setEnabled(False)
            self.xplane_btn.setToolTip(path)
        elif not launcher.usable(path):
            self.xplane_btn.setText(tr("Lancer X-Plane"))
            self.xplane_btn.setEnabled(False)
            self.xplane_btn.setToolTip(tr("X-Plane introuvable : choisissez son exécutable"
                                          " (bouton « Réglages X-Plane »)"))
        else:
            self.xplane_btn.setText(tr("Lancer X-Plane"))
            self.xplane_btn.setEnabled(True)
            self.xplane_btn.setToolTip(path)

    def launch_xplane(self):
        path = self.xplane_path()
        if launcher.running(path):
            self._log(tr("X-Plane tourne déjà"))
            return
        try:
            self._xplane = launcher.launch(path)
        except OSError as e:
            self._log(tr("X-Plane : impossible de le lancer ({erreur})").format(erreur=e))
            return
        self._log(tr("X-Plane lancé ({path}) ; la liaison se fera quand il aura fini de charger")
                  .format(path=path))
        self._watch_xplane()

    def _pick_xplane(self):
        start = self.xplane_path() or launcher.CANDIDATES[0]
        path, _ = QFileDialog.getOpenFileName(self, tr("Exécutable d'X-Plane"),
                                              os.path.expanduser(start))
        if path:
            if not launcher.usable(path):
                self._log(tr("{path} n'est pas un exécutable").format(path=path))
                return
            self.settings.setValue("xplane", path)
            self._log(tr("X-Plane : {path}").format(path=path))
            self._watch_xplane()

    def _clear_body(self):
        """Retire les vues des instruments ; rend l'instrument affiché (pour le retrouver)."""
        current = self.sommaire.choix() or self.settings.value("simulateur/instrument")
        self.sommaire.remplir([])
        for w in self.pages.values():
            self.stack.removeWidget(w)
            w.deleteLater()
        self.pages.clear()
        return current

    def _menu_instrument(self, pos):
        """Clic droit sur un instrument de la liste : son fichier, relire le profil."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QMenu
        from .sommaire import ROLE_ID
        item = self.sommaire.itemAt(pos)
        iid = item.data(ROLE_ID) if item is not None else None
        menu = QMenu(self)
        dossier = self.path if os.path.isabs(self.path) else os.path.join(profiles.ROOT, self.path)
        if iid:
            fichier = profiles.fichier_instrument(dossier, iid)
            a = menu.addAction(tr("Ouvrir son fichier ({fichier})")
                               .format(fichier=os.path.basename(fichier)) if fichier
                               else tr("Ouvrir son fichier"),
                               lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(fichier)))
            a.setEnabled(fichier is not None)
        menu.addAction(tr("Ouvrir le dossier du profil"),
                       lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(dossier)))
        menu.addAction(tr("Relire le profil"), self.load)
        menu.exec(self.sommaire.viewport().mapToGlobal(pos))

    def _choisir(self, inst_id):
        page = self.pages.get(inst_id)
        if page is not None:
            self.stack.setCurrentWidget(page)
            self.settings.setValue("simulateur/instrument", inst_id)

    def load(self):
        self.loaded_at = time.time()     # un YAML plus ancien est déjà pris en compte
        self.tick.stop()
        self.retry.stop()
        if self.engine:
            self.engine.close()
        previous = self._clear_body()
        self.widgets.clear()
        self._entetes = {}
        self.erreur = None               # dernière erreur de chargement (rapport de diagnostic)
        try:
            cockpit = config.load(self.path)
        except Exception as e:                    # YAML invalide inclus
            # l'erreur elle-même est dans le bandeau rouge (une seule façon de la montrer)
            self.cards_label.setText(tr("Profil non chargé : corrigez l'erreur signalée en haut"
                                        " de la fenêtre, il sera relu tout seul."))
            self.erreur = str(e)
            fichier, ligne = getattr(e, "fichier", None), getattr(e, "ligne", None)
            ou = os.path.basename(str(self.path))
            if fichier and os.path.basename(fichier) not in str(e):    # pas déjà dans le message
                ou += f"/{os.path.basename(fichier)}" + (tr(", ligne {ligne}").format(ligne=ligne)
                                                          if ligne else "")
            erreurs.signaler(tr("{ou} : {erreur}").format(ou=ou, erreur=e),
                             titre=langues.tr(PROFIL_INVALIDE), fichier=fichier,
                             journal=not isinstance(e, (OSError, config.ConfigError)))
            self.engine = None
            return
        erreurs.effacer(langues.tr(PROFIL_INVALIDE))    # corrigé : le bandeau l'oublie
        if cockpit.sim:                            # où est X-Plane : réglage de la machine
            self._profil_sim = (cockpit.sim["host"], cockpit.sim["port"])
            choix = self._choisir_adresse()
            cockpit.sim["host"], cockpit.sim["port"] = choix.cle
        self.engine = Engine(cockpit, self.hub)
        for inst in cockpit.instruments.values():
            page = QWidget()
            scroll = QScrollArea()                 # défilement si la fenêtre est trop petite
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            keypad = next((c for c in inst.controls.values() if isinstance(c, Keypad)), None)
            has_screen = any(isinstance(c, (CduScreen, UfmcScreen)) for c in inst.controls.values())
            outer = QVBoxLayout(page)
            entete = QLabel()                      # nom, carte et son état (_show_status)
            entete.setTextFormat(Qt.RichText)
            entete.setWordWrap(True)
            outer.addWidget(entete)
            self._entetes[inst.id] = (entete, inst)
            lay = QGridLayout()
            g = 0                    # rang parmi les commandes rangées en trois colonnes
            for k, (name, ctrl) in enumerate(inst.controls.items()):
                try:
                    if isinstance(ctrl, RjAutopilot):          # sur toute la largeur, sous les afficheurs
                        w = AutopilotWidget(ctrl)
                        lay.addWidget(w, 100, 0, 1, 3)
                    elif isinstance(ctrl, RadioPanel):
                        w = RadioWidget(ctrl)
                        lay.addWidget(w, k // 3, 0, 1, 3)
                    elif isinstance(ctrl, (CduScreen, UfmcScreen)):   # façade : LSK de part et d'autre
                        w = CduScreenWidget(ctrl, keypad)
                        lay.addWidget(w, 40, 0, 1, 3, Qt.AlignHCenter)
                    elif isinstance(ctrl, Keypad):
                        w = KeypadWidget(ctrl, show_lsk=not has_screen)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, Planche):             # sur toute la largeur
                        web = cockpit.cards[inst.card].product == "WEB"
                        w = PlancheWidget(ctrl, (lambda cid=inst.card: self.engine and
                                                 self.engine.web_page(cid)) if web else None)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, AnnunciatorPanel):    # sur toute la largeur
                        web = cockpit.cards[inst.card].product == "WEB"     # tablette en réseau
                        w = AnnoncesWidget(ctrl, (lambda cid=inst.card: self.engine and
                                                  self.engine.web_page(cid)) if web else None)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, (SimLeds, Commands)):  # sur toute la largeur
                        w = {SimLeds: SimLedsWidget, Commands: CommandsWidget}[type(ctrl)](ctrl)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif ctrl.type == "modes":               # sur toute la largeur
                        w = ModesWidget(ctrl)
                        lay.addWidget(w, 30, 0, 1, 3)
                    else:
                        w = (DmeWidget(ctrl) if isinstance(ctrl, DmeIndicator)
                             else GaugeWidget(ctrl) if isinstance(ctrl, Gauge) else ControlWidget(ctrl))
                        lay.addWidget(w, g // 3, g % 3)   # les commandes sur toute la largeur
                        g += 1                             # ne comptent pas (sinon : trous)
                except Exception as e:                    # une vue en défaut n'empêche pas
                    w = None                               # les autres de s'afficher
                    erreur = QLabel(tr("⚠ {nom} : affichage impossible ({type} : {erreur})")
                                    .format(nom=name, type=type(e).__name__, erreur=e))
                    erreur.setStyleSheet("color:#e55;")
                    erreur.setWordWrap(True)
                    lay.addWidget(erreur, 90 + k, 0, 1, 3)
                    self._log(tr("⚠ {instrument}.{nom} : affichage impossible ({erreur})")
                              .format(instrument=inst.id, nom=name, erreur=e))
                    log.exception("%s.%s : affichage impossible", inst.id, name)
                if w is None:
                    continue
                self.widgets[(inst.id, name)] = w
            outer.addLayout(lay)
            outer.addStretch()
            self.stack.addWidget(scroll)
            self.pages[inst.id] = scroll
        lignes = sommaire.lignes(cockpit, self.engine.status, self.engine.etat_affiche)
        self.sommaire.remplir(lignes, previous)
        self._log(tr("configuration chargée : {instruments}")
                  .format(instruments=", ".join(cockpit.instruments)))
        self._connect()
        self.tick.start()
        self.retry.start()

    def _connect(self):
        if not self.engine:
            return
        before = dict(self.engine.status)
        status = self.engine.connect()
        for cid, st in status.items():
            if st != before.get(cid):
                etat = self.engine.etat_affiche(st)
                self._log(tr("carte {carte} : {etat}").format(carte=cid, etat=etat))
        self._show_status(status)

    def _show_status(self, status=None):
        status = status or self.engine.status
        cockpit = self.engine.cockpit
        # X-Plane d'abord, puis le compte des cartes ; le détail est dans la liste à gauche
        parts = []
        if cockpit.sim:
            plane = self.engine.aircraft
            choix = self.choix
            machine = None if choix is None or choix.local else html.escape(str(choix))
            if self.engine.sim_connected:
                etat = (tr("connecté sur {machine}").format(machine=machine) if machine
                        else tr("connecté"))
                if plane:
                    etat = tr("{etat} — avion {avion}").format(etat=etat, avion=plane)
            elif choix is None or choix.local and self.reglage_adresse() == adresse.AUTO:
                etat = tr("en attente (lancez X-Plane, ici ou sur un PC du réseau)")
            elif choix.local:
                etat = tr("en attente (lancez X-Plane)")
            else:
                etat = tr("en attente de X-Plane sur {machine}").format(machine=machine)
            pastille = COULEURS[sommaire.OK if self.engine.sim_connected else sommaire.ABSENTE]
            parts.append(f"<span style='color:{pastille}'>●</span> "
                         + tr("<b>X-Plane</b> : {etat}").format(etat=etat))
        ok, n = sommaire.resume_cartes(status)
        couleur = COULEURS[sommaire.OK if ok == n else sommaire.ATTENTE if ok else sommaire.ABSENTE]
        parts.append(f"<span style='color:{couleur}'>●</span> "
                     + tr("<b>Cartes</b> : {ok} / {n} connectée(s)").format(ok=ok, n=n))
        self.cards_label.setText(" &nbsp;&nbsp;&nbsp; ".join(parts))
        self.cards_label.setToolTip(
            "\n".join(tr("{carte} ({materiel}) : {etat}")
                      .format(carte=cid, materiel=cockpit.cards[cid].product,
                              etat=self.engine.etat_affiche(st))
                      for cid, st in status.items())
            + "\n\n" + tr("Détail des périphériques : page Périphériques"))
        self.sommaire.mettre_a_jour(sommaire.lignes(cockpit, status, self.engine.etat_affiche))
        for entete, inst in self._entetes.values():
            st = status.get(inst.card, "non trouvée")
            couleur = COULEURS[sommaire.etat(st)]
            entete.setText(f"<span style='font-size:large'><b>{html.escape(inst.label)}</b></span><br>"
                           f"<span style='color:{couleur}'>●</span> "
                           + tr("carte « {carte} » ({materiel}) : {etat}").format(
                               carte=html.escape(inst.card),
                               materiel=html.escape(
                                   sommaire.materiel(cockpit.cards[inst.card].product)),
                               etat=html.escape(self.engine.etat_affiche(st))))

    def _step(self):
        if not self.engine:
            return
        was = self.engine.sim_connected
        changes = self.engine.step()
        if self.engine.sim_connected != was:
            self._log(tr("X-Plane connecté") if self.engine.sim_connected else tr("X-Plane perdu"))
            self._show_status()
            self._watch_xplane()
            for w in self.widgets.values():           # données simulées inutiles avec X-Plane
                if hasattr(w, "sim_group"):
                    w.sim_group.setEnabled(not self.engine.sim_connected)
        if self.engine.sim_connected and self._follow_aircraft():
            return                                    # profil changé : moteur et vues recréés
        for ch in changes:
            w = self.widgets.get((ch.instrument, ch.control))
            alert = getattr(getattr(w, "ctrl", None), "alert", None)
            if alert:
                self._log(tr("⚠ {instrument}.{commande} : {alerte}")
                          .format(instrument=ch.instrument, commande=ch.control, alerte=alert))
            if w:
                w.show_value(ch.value)
            if getattr(getattr(w, "ctrl", None), "quiet", False):
                continue                              # valeur continue (jauge) : pas de journal
            self._log(f"{ch.instrument}.{ch.control} = {ch.value}")

    def _log(self, text):
        self.log.ajouter(text)
        if not self.log_btn.isChecked():
            self._unseen += 1
            self._log_title()

    def _show_log(self, shown):
        self.log.setVisible(shown)
        self.log_btn.setArrowType(Qt.DownArrow if shown else Qt.RightArrow)
        self.settings.setValue("simulateur/journal", shown)
        if shown:
            self._unseen = 0
        self._log_title()

    def _log_title(self):
        n = self._unseen
        new = " (" + trn("{n} nouveau", "{n} nouveaux", n).format(n=n) + ")" if n else ""
        self.log_btn.setText(tr("Journal de la logique métier") + new)

    def closeEvent(self, event):
        if self.engine:
            self.engine.close()
        self.balise.close()
        super().closeEvent(event)


def main():
    prepare()
    app = QApplication(sys.argv)
    from ..gui import theme
    theme.appliquer(app, theme.lire(QSettings("pepit", "app")))
    path = sys.argv[1] if len(sys.argv) > 1 else "config/avions/rj85-simule"
    win = PanelWindow(path)
    win.show()
    return app.exec()
