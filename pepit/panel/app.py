"""Application « panneau virtuel » : lit la configuration, connecte les cartes, affiche les instruments.

Lancement : .venv/bin/python -m pepit.panel [config/avions/rj85-simule | dossier d'avion | fichier .yaml]
"""

import html
import logging
import os
import sys
import time

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                               QMenu, QPushButton, QScrollArea, QSizePolicy, QSplitter,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import langues
from ..gui import erreurs, jetons
from ..gui.journal import Journal
from ..langues import N_, tr, trn
from ..logic import config, conversion
from ..logic.dme_indicator import DmeIndicator
from ..logic.gauges import Gauge
from ..logic.radio_panel import RadioPanel
from ..logic.sim_controls import Commands, Keypad, SimLeds
from ..logic.cdu_screen import CduScreen
from ..logic.ufmc_screen import UfmcScreen
from ..logic.page_gns430 import Gns430Page
from ..logic.weather_radar import WeatherRadar
from ..logic.iocp_lookup import IocpLookup
from ..logic.iocp_outputs import IocpOutputs
from ..hw import miroirs

from .annonces import AnnoncesWidget
from .ecran_radar import RadarWidget
from .ecran_wifi import EcranWifiWidget
from .planche import PlancheWidget
from .entete import EnteteInstrument
from .outils import couleur as couleur_jeton
from .sommaire import ETAT_BRIQUE, Sommaire, couleur, legende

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
    fichier_demande = Signal(str)        # « Ouvrir son fichier » d'un instrument
    # pour la coque de Pepit (barre du haut, pied) : relire etat_barre(), journal_etat()
    barre_changee = Signal()
    journal_change = Signal()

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
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)
        # profil, X-Plane, cartes : dans la barre du haut de Pepit (coque) ; ici seulement
        # quand la page tourne seule (python -m pepit.panel)
        self.barre_profil = QWidget()
        profil_lay = QVBoxLayout(self.barre_profil)
        profil_lay.setContentsMargins(12, 8, 12, 8)
        tools = QHBoxLayout()
        self.profile_label = QLabel(tr("Profil :"))
        tools.addWidget(self.profile_label)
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
        self.auto.toggled.connect(lambda _on: self.barre_changee.emit())
        tools.addWidget(self.auto)
        self.nouveau_btn = QPushButton(tr("Nouveau profil…"))
        self.nouveau_btn.setToolTip(tr("Crée le profil de l'avion chargé dans X-Plane :"
                                       " l'assistant de la page Cartes y mettra ses commandes"))
        self.nouveau_btn.clicked.connect(self.nouveau_profil)
        tools.addWidget(self.nouveau_btn)
        tools.addStretch()
        # barre de la page : ce qui ne vaut que pour le simulateur
        self.barre_page = QWidget()
        self.barre_page.setObjectName("barre_page")
        self.barre_page.setAttribute(Qt.WA_StyledBackground, True)
        self.barre_page.setFixedHeight(jetons.ESPACES["barre_page"])
        page_lay = QHBoxLayout(self.barre_page)
        page_lay.setContentsMargins(jetons.ESPACES["marge_panneau"], 0,
                                    jetons.ESPACES["marge_panneau"], 0)
        page_lay.setSpacing(8)
        self.realigner_btn = QPushButton(tr("Réaligner le cockpit"))
        self.realigner_btn.setToolTip(tr("Renvoie à X-Plane la position de tout le matériel"
                                         " du cockpit (interrupteurs, leviers…), comme à la"
                                         " connexion : après un rechargement de l'avion, par"
                                         " exemple."))
        self.realigner_btn.setEnabled(False)
        self.realigner_btn.clicked.connect(self.realigner)
        page_lay.addWidget(self.realigner_btn)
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
        page_lay.addWidget(pick)
        page_lay.addStretch()
        self.reglages_btn = pick
        self.reload_btn = QPushButton(tr("Relire le profil"))
        self.reload_btn.setToolTip(tr("Pepit relit déjà tout seul un fichier du profil modifié"
                                      " dans un éditeur. Ce bouton force la relecture (après"
                                      " avoir corrigé une erreur, par exemple) et rouvre les"
                                      " cartes."))
        self.reload_btn.clicked.connect(self.load)
        tools.addWidget(self.reload_btn)
        profil_lay.addLayout(tools)
        self.cards_label = QLabel()
        self.cards_label.setTextFormat(Qt.RichText)
        self.cards_label.setWordWrap(True)
        profil_lay.addWidget(self.cards_label)
        self.root.addWidget(self.barre_profil)
        self.root.addWidget(self.barre_page)

        # les instruments : une liste à gauche (elle défile, quel que soit leur nombre),
        # la vue de l'instrument choisi à droite
        self.pages = {}                   # instrument -> sa vue
        self.sommaire = Sommaire()
        self.sommaire.setProperty("role", "cote")
        self.sommaire.choisi.connect(self._choisir)
        self.sommaire.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sommaire.customContextMenuRequested.connect(self._menu_instrument)
        self.stack = QStackedWidget()
        side = QWidget()
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.addWidget(self.sommaire, 1)
        self.legende_label = QLabel(legende())
        self.legende_label.setWordWrap(True)
        self.legende_label.setStyleSheet("padding:2px 4px;")
        side_lay.addWidget(self.legende_label)
        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(side)
        self.split.addWidget(self.stack)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([250, 950])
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
        self._barre = {"xplane": None, "cartes": ("attente", "—", "")}
        self._cible = None                # ligne repérée par l'assistant (surligner)
        self._fill_profiles()
        self._watch_xplane()
        self.watch.start()
        self.load()

    # ------------------------------------------------------------ dans la coque de Pepit
    def dans_la_coque(self):
        """La fenêtre de Pepit montre profil, état d'X-Plane et des cartes, « Relire le
        profil », « Lancer X-Plane », la légende et le bouton du journal pour toutes les
        pages : la page cache les siens. Rend le journal, que la coque place sous les pages
        (il reste tenu ici : _log, _show_log)."""
        for w in (self.barre_profil, self.legende_label, self.log_btn):
            w.hide()
        self.root.removeWidget(self.log)
        return self.log

    def etat_barre(self):
        """{"xplane": (état, valeur courte, infobulle) ou None sans X-Plane dans le profil,
        "cartes": (état, « 3 / 11 », infobulle)} ; états de gui/briques.ETATS."""
        return dict(self._barre)

    def liste_profils(self):
        """[(texte, chemin ou None pour un titre de rubrique, choisi)], relue sur le disque
        (menu du profil de la barre du haut)."""
        self._fill_profiles()
        box = self.profile_box
        return [(box.itemText(i), box.itemData(i), i == box.currentIndex())
                for i in range(box.count())]

    def choisir_profil(self, chemin):
        if chemin and not profiles.same(chemin, self.path):
            self.set_profile(chemin)

    def surligner(self, cible):
        """Repère de l'assistant : « instrument » ou « instrument.élément ». La vue de
        l'instrument s'affiche ; la ligne de l'élément prend la barre accent. Faux si rien ne
        porte ce nom."""
        self.effacer_surlignage()
        inst, _, element = str(cible).partition(".")
        if inst not in self.pages:
            return False
        self.sommaire.choisir(inst)
        if not element:
            return True
        w = self.widgets.get((inst, element))
        if not hasattr(w, "cibler"):
            return False
        w.cibler(True)
        self._cible = w
        self.pages[inst].ensureWidgetVisible(w)
        return True

    def effacer_surlignage(self):
        if self._cible is not None:
            try:
                self._cible.cibler(False)
            except RuntimeError:                    # vue détruite (profil relu)
                pass
            self._cible = None

    def journal_etat(self):
        """(déplié, messages arrivés depuis qu'il est replié)."""
        return self.log_btn.isChecked(), self._unseen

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
                self.barre_changee.emit()
                return
        absent = not os.path.isdir(self.path if os.path.isabs(self.path)
                                   else os.path.join(profiles.ROOT, self.path))
        self.profile_box.addItem(self.path + (tr("  — dossier introuvable") if absent else ""),
                                 self.path)              # dossier hors de config/avions, ou parti
        self.profile_box.setCurrentIndex(self.profile_box.count() - 1)
        self.barre_changee.emit()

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
        self.nouveau_btn.setStyleSheet(
            f"font-weight:bold; color:{couleur_jeton('etat_attente')};" if manque else "")
        self.barre_changee.emit()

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
        self.barre_changee.emit()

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
        self.effacer_surlignage()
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
                               lambda: self.fichier_demande.emit(fichier))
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

    def _convertir(self):
        """Un profil d'avant le format actuel (copié d'un ancien Pepit, du forum…) : mis à
        jour sur place, l'original gardé dans config/sauvegardes/."""
        faits, _echecs = conversion.convertir_profil(self.path)      # échec : load() le dira
        for f in faits:
            self._log(tr("profil converti au format actuel : {fichier} (original gardé dans"
                         " config/sauvegardes)").format(fichier=f.name))

    def load(self):
        self._convertir()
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
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setWidget(page)
            outer = QVBoxLayout(page)
            outer.setContentsMargins(20, 16, 20, 16)
            outer.setSpacing(12)
            entete = EnteteInstrument()            # nom, carte et son état (_show_status)
            outer.addWidget(entete)
            self._entetes[inst.id] = (entete, inst)
            elements = QFrame()                    # un élément par ligne : nom, valeur
            elements.setProperty("role", "elements")
            elements.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            elements_lay = QVBoxLayout(elements)
            elements_lay.setContentsMargins(0, 0, 0, 0)
            elements_lay.setSpacing(0)
            lay = QGridLayout()                    # les vues sur toute la largeur
            for k, (name, ctrl) in enumerate(inst.controls.items()):
                try:
                    if isinstance(ctrl, RjAutopilot):          # sur toute la largeur, sous les afficheurs
                        w = AutopilotWidget(ctrl)
                        lay.addWidget(w, 100, 0, 1, 3)
                    elif isinstance(ctrl, RadioPanel):
                        w = RadioWidget(ctrl)
                        lay.addWidget(w, k // 3, 0, 1, 3)
                    elif isinstance(ctrl, (CduScreen, UfmcScreen)):   # l'écran et son réglage
                        w = CduScreenWidget(ctrl)
                        lay.addWidget(w, 40, 0, 1, 3)
                    elif isinstance(ctrl, (WeatherRadar, Gns430Page)):   # copie de l'écran
                        w = RadarWidget(ctrl)
                        lay.addWidget(w, 45 + k, 0, 1, 3)
                    elif isinstance(ctrl, Keypad):
                        w = KeypadWidget(ctrl)      # lecture seule : essais en page Cartes
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, Planche):             # sur toute la largeur
                        w = PlancheWidget(ctrl, *self._ecran_distant(cockpit, inst.card))
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, AnnunciatorPanel):    # sur toute la largeur
                        w = AnnoncesWidget(ctrl, *self._ecran_distant(cockpit, inst.card))
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, (SimLeds, Commands)):  # sur toute la largeur
                        w = {SimLeds: SimLedsWidget, Commands: CommandsWidget}[type(ctrl)](ctrl)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif ctrl.type == "modes":               # sur toute la largeur
                        w = ModesWidget(ctrl)
                        lay.addWidget(w, 30, 0, 1, 3)
                    elif isinstance(ctrl, DmeIndicator):        # réplique de l'écran
                        w = DmeWidget(ctrl)
                        lay.addWidget(w, 20 + k, 0, 1, 3)
                    else:                                       # un élément : une ligne
                        w = GaugeWidget(ctrl) if isinstance(ctrl, Gauge) else ControlWidget(ctrl)
                        elements_lay.addWidget(w)
                except Exception as e:                    # une vue en défaut n'empêche pas
                    w = None                               # les autres de s'afficher
                    erreur = QLabel(tr("⚠ {nom} : affichage impossible ({type} : {erreur})")
                                    .format(nom=name, type=type(e).__name__, erreur=e))
                    erreur.setStyleSheet(f"color:{couleur_jeton('etat_erreur')};")
                    erreur.setWordWrap(True)
                    lay.addWidget(erreur, 90 + k, 0, 1, 3)
                    self._log(tr("⚠ {instrument}.{nom} : affichage impossible ({erreur})")
                              .format(instrument=inst.id, nom=name, erreur=e))
                    log.exception("%s.%s : affichage impossible", inst.id, name)
                if w is None:
                    continue
                self.widgets[(inst.id, name)] = w
            ecran = self._ecran_wifi(cockpit, inst)
            if ecran is not None:                  # la carte dessine : son écran en tête
                outer.addWidget(ecran)
            if elements_lay.count():
                outer.addWidget(elements)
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

    def _ecran_distant(self, cockpit, cid):
        """(page, carte) d'un instrument dessiné par Pepit : (None, None) sur un écran du PC ;
        sinon la fonction qui rend sa liaison, et l'écran de la carte si c'est une ESP32."""
        spec = cockpit.cards[cid]
        if spec.product not in ("WEB", "PEPIT-ECRAN"):
            return None, None
        return (lambda: self.engine and self.engine.web_page(cid),
                spec.ecran if spec.product == "PEPIT-ECRAN" else None)

    def _ecran_wifi(self, cockpit, inst):
        """Carte wifi qui dessine elle-même (programme connu de hw/miroirs) : la vue de son
        écran, nourrie par les commandes IOCP de tous les instruments de la carte."""
        carte = cockpit.cards.get(inst.card)
        copie = miroirs.copie(carte.programme) if carte is not None else None
        if copie is None:
            return None
        commandes = [c for i in cockpit.instruments.values() if i.card == inst.card
                     for c in i.controls.values() if isinstance(c, (IocpOutputs, IocpLookup))]
        try:
            return EcranWifiWidget(copie, carte.programme, commandes)
        except Exception as e:                    # pas d'aperçu, le reste s'affiche
            self._log(tr("⚠ {instrument} : écran de la carte impossible à montrer ({erreur})")
                      .format(instrument=inst.id, erreur=e))
            log.exception("%s : écran de la carte", inst.id)
            return None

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
            relie = self.engine.sim_connected
            pastille = couleur(sommaire.OK if relie else sommaire.ABSENTE)
            parts.append(f"<span style='color:{pastille}'>●</span> "
                         + tr("<b>X-Plane</b> : {etat}").format(etat=etat))
            court = ((tr("connecté · {avion}").format(avion=plane) if plane else tr("connecté"))
                     if relie else tr("en attente"))
            infobulle = html.unescape(etat)
            autre = relie and profiles.autre_avion(plane, cockpit.sim["aircraft"])
            if autre:
                court = tr("{avion}, pas l'avion du profil").format(avion=plane)
                infobulle += "\n" + tr(
                    "Le profil est fait pour {avions} : le cockpit peut ne pas répondre."
                    " Choisissez le bon profil, à gauche.").format(
                        avions=", ".join(cockpit.sim["aircraft"]))
            self._barre["xplane"] = ("ok" if relie and not autre else "attente", court, infobulle)
        else:
            self._barre["xplane"] = None
        ok, n = sommaire.resume_cartes(status)
        etat_cartes = sommaire.OK if ok == n else sommaire.ATTENTE if ok else sommaire.ABSENTE
        parts.append(f"<span style='color:{couleur(etat_cartes)}'>●</span> "
                     + tr("<b>Cartes</b> : {ok} / {n} connectée(s)").format(ok=ok, n=n))
        self.cards_label.setText(" &nbsp;&nbsp;&nbsp; ".join(parts))
        detail = ("\n".join(tr("{carte} ({materiel}) : {etat}")
                            .format(carte=cid, materiel=cockpit.cards[cid].product,
                                    etat=self.engine.etat_affiche(st))
                            for cid, st in status.items())
                  + "\n\n" + tr("Détail des périphériques : page Périphériques"))
        self.cards_label.setToolTip(detail)
        self._barre["cartes"] = (ETAT_BRIQUE[etat_cartes], f"{ok} / {n}", detail)
        self.barre_changee.emit()
        self.sommaire.mettre_a_jour(sommaire.lignes(cockpit, status, self.engine.etat_affiche))
        for entete, inst in self._entetes.values():
            entete.regler(sommaire.entete(inst, cockpit, status.get(inst.card),
                                          self.engine.etat_affiche))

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
        self.journal_change.emit()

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
