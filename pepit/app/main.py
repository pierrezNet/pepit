"""Pepit en tâche de fond : un seul processus, une seule fenêtre, trois pages.

- Simulateur : le cockpit (logique et liaison X-Plane). Il est créé au démarrage et tourne
  même fenêtre cachée.
- Cartes : le banc de test, créé à la première demande.
- Périphériques : les périphériques USB, leur accès et leur historique. Le veilleur
  tourne dès le démarrage, pour que l'historique soit tenu même page fermée.

Les pages se partagent une seule fenêtre (gui/coque.py) : on passe de l'une à l'autre par
le rail à gauche, le menu de l'icône de la barre du haut, ou Ctrl+1, 2, 3, 4. La barre du
haut de la fenêtre (profil, X-Plane, cartes) et son pied (journal) valent pour toutes les
pages ; le menu ⋯ réunit mises à jour, thème, langue, assistant, diagnostic et « Quitter
Pepit ». Fermer la fenêtre la cache ; seul « Quitter Pepit » arrête tout (sans barre
d'icônes, fermer la fenêtre arrête Pepit).

Lancement : python -m pepit.app [--page cartes|simulateur|peripheriques] [--fond] [profil]
(sans --page : la dernière page affichée ; c'est l'icône « Pepit » du menu)
"""

import argparse
import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import (QEvent, QLibraryInfo, QLocale, QObject, QProcess, QSettings, Qt,
                            QTimer, QTranslator, QUrl, Signal)
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSystemTrayIcon)

from ..gui import erreurs, theme
from ..gui.coque import Coque
from ..gui.peripheriques import PeripheriquesPage, UsbWatcher
from ..gui.qtenv import prepare
from ..gui.winstate import forget, remember
from .. import devmode, journal, langues
from ..langues import N_, tr, trn
from ..chemins import PROGRAMME, REGLAGES, preparer
from ..hw.hub import DeviceHub
from ..logic import assistant
from ..logic.profiles import same as same_profile
from . import instance
from .ia import Ia

ROOT = REGLAGES                       # les chemins de profil se lisent depuis les réglages
# réglages que Pepit écrit lui-même (pages Cartes, écrans) : pas de relecture du profil
REGLAGES_PROPRES = ("config/ecrans.yaml", "config/fdbus.yaml", "config/nano.yaml")
ICON = PROGRAMME / "docs" / "assets" / "favicon.svg"
PAGES = {"simulateur": N_("Simulateur"), "cartes": N_("Cartes"),
         "peripheriques": N_("Périphériques"), "profil": N_("Profil")}
DEFAULT_PROFILE = "config/avions/rj85-simule"
DERNIERE = "derniere"                  # message à l'instance : garder la page affichée
log = logging.getLogger(__name__)


def parse(argv):
    p = argparse.ArgumentParser(prog="pepit", description="Pepit : cockpit de simulateur sous Linux")
    p.add_argument("--page", choices=sorted(PAGES),
                   help="page à afficher (défaut : la dernière affichée)")
    p.add_argument("--fond", action="store_true",
                   help="démarrer sans fenêtre (icône dans la barre du haut seulement)")
    p.add_argument("profil", nargs="?", help="dossier d'avion pour le simulateur")
    return p.parse_args(argv)


def settings():
    return QSettings("pepit", "app")


def page_derniere(defaut="simulateur"):
    """La dernière page affichée (retenue d'un lancement à l'autre), sinon `defaut`."""
    page = settings().value("page")
    return page if page in PAGES else defaut


def traduire_qt(app, langue="fr"):
    """Les textes propres à Qt dans la langue de Pepit : Oui / Non / Annuler, menus
    contextuels des champs. Rend le traducteur (None si les traductions de Qt sont
    absentes, ou pour l'anglais, la langue d'origine de Qt)."""
    if langue == "en":
        return None
    t = QTranslator(app)
    if not t.load(QLocale(langue), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        log.info("traductions de Qt introuvables : boutons standard en anglais")
        return None
    app.installTranslator(t)
    return t


class _HideOnClose(QObject):
    """Fermer la fenêtre la cache, tant que Pepit ne s'arrête pas."""

    def __init__(self, app):
        super().__init__()
        self.app = app

    def eventFilter(self, window, event):
        if event.type() == QEvent.Close and not self.app.quitting and self.app.tray is not None:
            event.ignore()
            window.hide()
            return True
        return False


class AssignContext:
    """Ce que l'application offre à l'assistant « Assigner » de la page Cartes : le profil
    chargé dans la page Simulateur, son cockpit, la liaison X-Plane, le rechargement."""

    def __init__(self, pepit):
        self.pepit = pepit

    def _panel(self):
        return self.pepit.page("simulateur")

    def _engine(self):
        return getattr(self._panel(), "engine", None)

    def cockpit(self):
        e = self._engine()
        return e.cockpit if e is not None else None

    def sim(self):
        e = self._engine()
        return e.sim if e is not None else None

    def profile_path(self):
        path = self._panel().path
        return path if os.path.isabs(path) else os.path.join(ROOT, path)

    def profil(self):
        """Le profil où l'assistant écrit : (nom du dossier, codes OACI de son avion,
        erreur de chargement ou « »)."""
        panel = self._panel()
        c = self.cockpit()
        avions = tuple((c.sim or {}).get("aircraft") or ()) if c is not None else ()
        return (os.path.basename(os.path.normpath(str(panel.path))), avions,
                getattr(panel, "erreur", None) or "")

    def changer_profil(self):
        """Le profil se choisit dans la page Simulateur : on y va."""
        self.pepit.show("simulateur")

    def relais(self):
        """Cartes du profil reliées par le cockpit lui-même (série, IOCP, tablette…)."""
        e = self._engine()
        return e.relais() if e is not None else []

    def renvoyer(self, cid):
        e = self._engine()
        return e.renvoyer(cid) if e is not None else False

    def aircraft(self):
        """Code OACI de l'avion chargé dans X-Plane, « » s'il n'est pas connu."""
        e = self._engine()
        try:
            return (e.aircraft or "") if e is not None else ""
        except Exception:
            log.debug("avion chargé illisible", exc_info=True)
            return ""

    def materiel_path(self):
        from ..logic.config import find_materiel
        return find_materiel(self.profile_path()) or os.path.join(ROOT, "config", "materiel.yaml")

    def web_address(self):
        c = self.cockpit()
        sim = c.sim if c is not None else None
        return (sim["host"], sim["web_port"]) if sim else ("127.0.0.1", 8086)

    def reload(self):
        self._panel().load()

    def fournisseur(self):
        """Ce qui répond dans le volet d'une autre fenêtre (logic/assistant), ou None : une
        conversation à elle."""
        return self.pepit.nouveau_fournisseur()

    def regler_assistant(self, parent=None):
        """Vrai si la clé ou le modèle a changé."""
        return self.pepit.regler_assistant(parent)


class PepitWindow(QMainWindow):
    """La fenêtre de Pepit : la coque (rail, barre du haut, assistant, pied) et ses pages
    empilées, une seule visible à la fois."""

    fichier_demande = Signal(str)                     # « Ouvrir … » d'une erreur

    def __init__(self):
        super().__init__()
        self.setWindowIcon(QIcon(str(ICON)))
        self.coque = Coque(settings(), PAGES)
        self.stack = self.coque.pages
        # bandeau « Pepit 0.4.0 est disponible » : visible sur toutes les pages
        self.bandeau = QFrame()
        self.bandeau.setObjectName("bandeau_info")
        bl = QHBoxLayout(self.bandeau)
        bl.setContentsMargins(16, 6, 12, 6)
        self.bandeau_texte = QLabel()
        bl.addWidget(self.bandeau_texte, 1)
        self.bandeau_voir = QPushButton(tr("Voir les nouveautés et mettre à jour"))
        self._maj_ouvrir = None
        self.bandeau_voir.clicked.connect(lambda: self._maj_ouvrir and self._maj_ouvrir())
        bl.addWidget(self.bandeau_voir)
        plus_tard = QPushButton(tr("Plus tard"))
        plus_tard.clicked.connect(self.bandeau.hide)
        bl.addWidget(plus_tard)
        self.bandeau.hide()
        self.coque.bandeaux.addWidget(self.bandeau)
        # bandeau rouge des erreurs (gui/erreurs.signaler) : la seule façon d'en montrer une
        self.erreur = QFrame()
        self.erreur.setObjectName("bandeau_erreur")
        el = QHBoxLayout(self.erreur)
        el.setContentsMargins(16, 6, 12, 6)
        self.erreur_texte = QLabel()
        self.erreur_texte.setWordWrap(True)
        self.erreur_texte.setTextFormat(Qt.PlainText)
        el.addWidget(self.erreur_texte, 1)
        self.erreur_fichier = QPushButton(tr("Ouvrir le fichier"))
        self.erreur_fichier.clicked.connect(self.ouvrir_fichier_erreur)
        el.addWidget(self.erreur_fichier)
        details = QPushButton(tr("Détails…"))
        details.clicked.connect(self.details_erreurs)
        el.addWidget(details)
        fermer = QPushButton(tr("Fermer"))
        fermer.clicked.connect(self.fermer_erreurs)
        el.addWidget(fermer)
        self.erreur.hide()
        self.erreurs = []           # [titre, texte, détails, fois, fichier], la dernière à la fin
        self.coque.bandeaux.addWidget(self.erreur)
        self.setCentralWidget(self.coque)
        remember(self, "pepit", (1250, 760))          # position et taille mémorisées
        self.stack.currentChanged.connect(lambda _i: self._title())

    def montrer_maj(self, version, ouvrir):
        """Le bandeau de la nouvelle version ; `ouvrir` : la fenêtre de mise à jour."""
        self.bandeau_texte.setText(tr("Pepit {version} est disponible.").format(version=version))
        self._maj_ouvrir = ouvrir
        self.bandeau.show()

    MAX_ERREURS = 50                                  # gardées pour « Détails… »

    def montrer_erreur(self, titre, texte, details="", fichier=""):
        """Une erreur dans le bandeau rouge, quelle que soit la page affichée. Les suivantes
        s'ajoutent (« et 2 autres ») ; une erreur identique à la précédente n'est que comptée."""
        if self.erreurs and self.erreurs[-1][:2] == [titre, texte]:
            self.erreurs[-1][3] += 1
        else:
            self.erreurs.append([titre, texte, details, 1, fichier])
            del self.erreurs[:-self.MAX_ERREURS]
        self._afficher_erreurs()

    def oublier_erreurs(self, titre):
        """Les erreurs de ce titre sont réglées (un profil corrigé) : retirées du bandeau."""
        self.erreurs = [e for e in self.erreurs if e[0] != titre]
        self._afficher_erreurs()

    def _afficher_erreurs(self):
        if not self.erreurs:
            self.erreur.hide()
            return
        titre, texte, _d, fois, fichier = self.erreurs[-1]
        ligne = (tr("{titre} : {texte}").format(titre=titre, texte=texte)
                 if titre != "Erreur" else texte)
        self.erreur_fichier.setVisible(bool(fichier))
        if fichier:
            self.erreur_fichier.setText(
                tr("Ouvrir {fichier}").format(fichier=os.path.basename(fichier)))
            self.erreur_fichier.setToolTip(fichier)
        if fois > 1:
            ligne += f" (×{fois})"
        if len(self.erreurs) > 1:
            autres = len(self.erreurs) - 1
            ligne += trn(" — et {n} autre", " — et {n} autres", autres).format(n=autres)
        self.erreur_texte.setText(ligne)
        self.erreur.show()

    def ouvrir_fichier_erreur(self):
        """Le fichier de la dernière erreur : dans la page Profil s'il est du profil chargé,
        sinon dans l'éditeur de texte du bureau."""
        if self.erreurs and self.erreurs[-1][4]:
            self.fichier_demande.emit(self.erreurs[-1][4])

    def fermer_erreurs(self):
        self.erreurs.clear()
        self.erreur.hide()

    def details_erreurs(self):
        """Toutes les erreurs du bandeau, la plus récente d'abord, et le journal."""
        texte = "\n\n".join(
            tr("{titre} : {texte}").format(titre=tr("Erreur") if titre == "Erreur" else titre,
                                           texte=texte)
            + (f" (×{fois})" if fois > 1 else "") + (f"\n{d}" if d else "")
            for titre, texte, d, fois, _f in reversed(self.erreurs))
        boite = QMessageBox(QMessageBox.Warning, tr("Erreurs de Pepit"),
                            tr("{n} erreur(s) depuis la dernière fermeture du bandeau. Tout est"
                               " aussi dans le journal :\n{chemin}").format(
                                   n=len(self.erreurs), chemin=journal.chemin()),
                            QMessageBox.Close, self)
        boite.setDetailedText(texte)
        ouvrir = boite.addButton(tr("Ouvrir le journal"), QMessageBox.ActionRole)
        boite.exec()
        if boite.clickedButton() is ouvrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(journal.chemin())))

    def add(self, page):
        forget(page)                                  # la fenêtre commune retient sa géométrie
        page.setWindowFlags(Qt.Widget)
        self.stack.addWidget(page)
        page.windowTitleChanged.connect(lambda _t: self._title())

    def _title(self):
        page = self.stack.currentWidget()
        if page is not None:
            self.setWindowTitle(page.windowTitle())   # « Pepit — simulateur (…) »


class Pepit(QObject):
    nano_found = Signal()                # un Arduino Nano Pepit vient d'être reconnu (autre fil)

    def __init__(self, app, profile=None):
        super().__init__()
        self.app = app
        from ..hw import nano
        nano.sondeur().sur_nouveau = self.nano_found.emit
        self.nano_found.connect(self._nano_found)
        self.quitting = False
        self.pages = {}
        from .lenteurs import CHRONO
        self.hub = DeviceHub()               # chaque carte ouverte une fois, pour toutes les pages
        self.usb = UsbWatcher()              # branchements et historique, en fond
        self.usb.updated.connect(self.on_usb)
        self.usb.network_source = self._network
        self.usb.start()
        CHRONO.etape("périphériques USB")
        self.window = PepitWindow()
        erreurs.hub().signalee.connect(self.window.montrer_erreur)
        erreurs.hub().effacee.connect(self.window.oublier_erreurs)
        journal.avertir(lambda titre, texte, details:
                        erreurs.signaler(texte, details, titre, journal=False))
        self.current = "simulateur"
        self.tray = self._make_tray()
        app.setQuitOnLastWindowClosed(self.tray is None)
        self._hide_filter = _HideOnClose(self)
        self.window.installEventFilter(self._hide_filter)
        for i, name in enumerate(PAGES, 1):           # Ctrl+1, 2, 3, 4 : changer de page
            QShortcut(QKeySequence(f"Ctrl+{i}"), self.window, lambda n=name: self.show(n))
        self.window.coque.rail.choisi.connect(self.show)
        self.window.fichier_demande.connect(self.ouvrir_fichier)
        self._menu_plus()
        # le volet de l'assistant : Claude avec la clé de l'utilisateur, rien sans elle, ou les
        # exemples (PEPIT_ASSISTANT=factice)
        self.ia = Ia(settings())
        panneau = self.window.coque.panneau
        panneau.brancher(self.nouveau_fournisseur(), self._contexte_assistant)
        panneau.reglages.connect(self.regler_assistant)
        panneau.repere.connect(self._surligner)
        self.profile = profile or settings().value("profil", DEFAULT_PROFILE)
        if not profile and not os.path.isdir(os.path.join(ROOT, self.profile)):
            self.profile = DEFAULT_PROFILE           # profil retenu, puis supprimé ou renommé
        CHRONO.etape("fenêtre et icône")
        self._brancher_simulateur(self.page("simulateur"))   # le cockpit tourne dès le démarrage
        CHRONO.etape("page Simulateur (profil, cartes, X-Plane)")
        from ..gui.maj_dialog import Verifieur
        self.maj = Verifieur(settings(), self)
        self.maj.resultat.connect(self._maj_resultat)
        self._maj_manuelle = False
        self._maj_auto_montrer()
        QTimer.singleShot(4000, self._maj_au_lancement)
        QTimer.singleShot(1500, self._quoi_de_neuf)
        # un fichier du profil modifié (à la main, dans un éditeur) : le profil est relu tout
        # seul, sans relancer Pepit. Les réglages que Pepit écrit lui-même sont écartés.
        self._yaml = devmode.YamlWatch(("config/**/*.yaml",), REGLAGES_PROPRES, REGLAGES)
        self._yaml_changed = []
        self._yaml_settle = QTimer(self, singleShot=True, interval=400, timeout=self._reload_yaml)
        self._yaml_timer = QTimer(self, interval=500, timeout=self._poll_yaml)
        self._yaml_timer.start()

    # ------------------------------------------------------------ assistant
    def nouveau_fournisseur(self):
        return assistant.depuis_l_environnement() or self.ia.fournisseur()

    def regler_assistant(self, parent=None):
        from ..gui.ia_dialog import IaDialog
        if not IaDialog(self.ia, parent or self.window).exec():
            return False
        self.window.coque.panneau.brancher(self.nouveau_fournisseur())
        return True

    def _contexte_assistant(self):
        page = self.pages.get(self.current)
        return assistant.Contexte(page=self.current, profil=self.profile,
                                  selection=str(getattr(page, "selection", "") or ""))

    def _surligner(self, cible):
        """Un repère cliqué dans le volet : la page affichée le montre (page.surligner)."""
        page = self.pages.get(self.current)
        if page is not None and hasattr(page, "surligner") and not page.surligner(cible):
            log.info("assistant : rien ne porte le nom %s dans la page %s", cible, self.current)

    # ------------------------------------------------------------ pages
    def page(self, name):
        window = self.pages.get(name)
        if window is None:
            if name == "simulateur":
                from ..panel.app import PanelWindow
                window = PanelWindow(self.profile, self.hub)
                window.profile_changed.connect(self._remember_profile)
                window.fichier_demande.connect(self.ouvrir_fichier)
                settings().setValue("profil", self.profile)
            elif name == "cartes":
                from ..gui.app import MainWindow
                window = MainWindow(self.hub, AssignContext(self))
                window.dans_la_coque()
            elif name == "profil":
                from ..gui.page_profil import PageProfil
                window = PageProfil(AssignContext(self))
            else:
                window = PeripheriquesPage(self.usb, self.hub, self.utilisation, self.carte_du_port)
                window.renamed.connect(self._renamed)
                window.dans_la_coque(self.page("simulateur")._log)    # le journal de Pepit
            self.window.add(window)
            self.pages[name] = window
        return window

    def show(self, name, profile=None):
        page = self.page(name)
        if name == "simulateur" and profile and not same_profile(profile, page.path):
            page.set_profile(profile)                # → _remember_profile
        self.current = name
        settings().setValue("page", name)            # retrouvée au prochain lancement
        self.window.stack.setCurrentWidget(page)
        self._actions[name].setChecked(True)         # la coche du menu suit la page
        self.window.coque.rail.cocher(name)
        w = self.window
        w.show()
        w.setWindowState(w.windowState() & ~Qt.WindowMinimized)
        w.raise_()
        w.activateWindow()

    def ouvrir_fichier(self, chemin):
        """Un fichier du profil dans la page Profil ; un autre, dans l'éditeur du bureau."""
        page = self.page("profil")
        page.regler_profil()
        if page.ouvrir(chemin):
            self.show("profil")
            page.champ.setFocus()
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(chemin))

    # ------------------------------------------------------------ coque
    def _brancher_simulateur(self, panel):
        """La barre du haut et le pied valent pour toutes les pages, mais c'est la page
        Simulateur qui tient le profil, X-Plane, les cartes et le journal."""
        coque = self.window.coque
        coque.journal.addWidget(panel.dans_la_coque())
        barre = coque.barre
        menu = QMenu(barre.profil)
        menu.setToolTipsVisible(True)
        menu.aboutToShow.connect(lambda: self._menu_profils(menu, panel))
        barre.profil.setMenu(menu)
        barre.relire.setToolTip(panel.reload_btn.toolTip())
        barre.relire.clicked.connect(panel.load)
        barre.lancer.clicked.connect(panel.launch_xplane)
        coque.pied.journal_bascule.connect(panel.log_btn.setChecked)
        panel.barre_changee.connect(lambda: self._maj_barre(panel))
        panel.journal_change.connect(lambda: coque.pied.regler_journal(*panel.journal_etat()))
        self._maj_barre(panel)
        coque.pied.regler_journal(*panel.journal_etat())

    def _maj_barre(self, panel):
        barre = self.window.coque.barre
        barre.regler_profil(panel.profile_box.currentText().strip())
        etat = panel.etat_barre()
        barre.xplane.setVisible(etat["xplane"] is not None)     # profil sans X-Plane
        if etat["xplane"] is not None:
            barre.xplane.regler(*etat["xplane"])
        barre.cartes.regler(*etat["cartes"])
        bouton = panel.xplane_btn                   # lancé, introuvable, sur un autre PC…
        barre.lancer.setText(bouton.text())
        barre.lancer.setEnabled(bouton.isEnabled())
        barre.lancer.setToolTip(bouton.toolTip())

    def _menu_profils(self, menu, panel):
        """Menu du profil, refait à chaque ouverture : les profils par rubrique (un dossier
        créé à la main apparaît), « Suivre l'avion d'X-Plane », « Nouveau profil… »."""
        menu.clear()
        groupe = QActionGroup(menu)
        groupe.setExclusive(True)
        for texte, chemin, choisi in panel.liste_profils():
            if chemin is None:                      # titre de rubrique
                menu.addAction(texte).setEnabled(False)
                continue
            action = QAction(texte, groupe)
            action.setCheckable(True)
            action.setChecked(choisi)
            action.triggered.connect(lambda _=False, c=chemin: panel.choisir_profil(c))
            menu.addAction(action)
        menu.addSeparator()
        suivre = menu.addAction(tr("Suivre l'avion d'X-Plane"))
        suivre.setCheckable(True)
        suivre.setChecked(panel.auto.isChecked())
        suivre.setToolTip(panel.auto.toolTip())
        suivre.toggled.connect(panel.auto.setChecked)
        nouveau = menu.addAction(panel.nouveau_btn.text())
        nouveau.setToolTip(panel.nouveau_btn.toolTip())
        nouveau.triggered.connect(panel.nouveau_profil)

    def _menu_plus(self):
        """Le menu ⋯ de la barre du haut : ce qui n'est propre à aucune page."""
        coque = self.window.coque
        menu = QMenu(coque.barre.plus)
        menu.setToolTipsVisible(True)
        menu.addAction(self._maj_action)
        menu.addAction(self._maj_auto)
        menu.addSeparator()
        menu.addMenu(self._theme_menu)
        menu.addMenu(self._langue_menu)
        self._assistant_action = menu.addAction(tr("Assistant"))
        self._assistant_action.setCheckable(True)
        self._assistant_action.setChecked(coque.assistant_actif())
        self._assistant_action.setToolTip(tr("Le panneau de l'assistant, à droite. Décoché :"
                                             " il disparaît, Pepit reste complet."))
        self._assistant_action.toggled.connect(coque.activer_assistant)
        menu.addSeparator()
        menu.addAction(self._diag_action)
        menu.addSeparator()
        menu.addAction(self._quit_action)
        coque.barre.plus.setMenu(menu)
        self._menu_plus_ref = menu

    def _poll_yaml(self):
        changes = self._yaml.changes()
        if changes:
            self._yaml_changed += changes
            self._yaml_settle.start()                # laisse l'éditeur finir d'écrire

    def _reload_yaml(self):
        changes, self._yaml_changed = self._yaml_changed, []
        panel = self.pages.get("simulateur")
        if panel is None:
            return
        # ce que Pepit a écrit lui-même (assistant « Assigner ») est déjà rechargé
        loaded = getattr(panel, "loaded_at", 0)
        profil = os.path.relpath(panel.path if os.path.isabs(panel.path)
                                 else os.path.join(ROOT, panel.path), ROOT)
        utiles = lambda f: (f.startswith(profil + os.sep) or f.endswith("materiel.yaml")  # noqa: E731
                            or f.startswith(os.path.join("config", "dictionnaire")))
        names = sorted({f for f, mtime in changes
                        if utiles(f) and (mtime is None or mtime / 1e9 > loaded)})
        if names:
            panel.load()
            if "cartes" in self.pages:           # profil devenu valide (ou invalide)
                self.pages["cartes"].maj_profil()
            if "profil" in self.pages:           # un fichier de plus, une carte déclarée…
                self.pages["profil"].regler_profil()
            fichiers = ", ".join(names[:3]) + (" …" if len(names) > 3 else "")
            panel._log(tr("fichier modifié : {fichiers} — profil relu")
                       .format(fichiers=fichiers))

    def _remember_profile(self, path):
        self.profile = path
        settings().setValue("profil", path)
        if "cartes" in self.pages:               # ses cartes reliées par le cockpit changent
            QTimer.singleShot(300, self.pages["cartes"].rescan)
        if "profil" in self.pages:
            self.pages["profil"].regler_profil()

    def launch_xplane(self):
        self.page("simulateur").launch_xplane()

    def on_message(self, line):
        """Message d'un autre lanceur : « afficher<TAB>page[<TAB>profil] »."""
        fields = instance.decode(line)
        if len(fields) >= 2 and fields[0] == "afficher" and fields[1] in (*PAGES, DERNIERE):
            page = self.current if fields[1] == DERNIERE else fields[1]
            self.show(page, fields[2] if len(fields) > 2 else None)

    def _nano_found(self):
        """Nano reconnu quelques secondes après son branchement : la page Cartes le montre
        (le cockpit le prend à son prochain essai de connexion, toutes les 2 s)."""
        if "cartes" in self.pages:
            self.pages["cartes"].rescan()
        if self.tray is not None:
            self.tray.showMessage("Pepit", tr("Carte Arduino reconnue (programme générique"
                                              " Pepit) : voir la page Cartes."),
                                  QSystemTrayIcon.Information, 5000)

    def annoncer_conversion(self, n):
        """Des fichiers d'un Pepit plus ancien viennent d'être mis au format actuel."""
        if self.tray is not None:
            self.tray.showMessage("Pepit", trn(
                "{n} fichier de profil mis au format actuel. L'original est gardé dans"
                " config/sauvegardes.",
                "{n} fichiers de profil mis au format actuel. Les originaux sont gardés dans"
                " config/sauvegardes.", n).format(n=n),
                QSystemTrayIcon.Information, 8000)

    def _renamed(self, key):
        if "cartes" in self.pages:
            self.pages["cartes"].refresh_names(key)

    def _network(self):
        """Cartes wifi connectées aux serveurs IOCP du cockpit, pour la page Périphériques."""
        window = self.pages.get("simulateur")
        engine = getattr(window, "engine", None)
        return engine.network_devices() if engine is not None else ([], [])

    def on_usb(self, changes):
        """Branchement d'une carte de cockpit : la page Cartes se met à jour, et une
        bulle prévient si Pepit n'y a pas accès."""
        cockpit = [(kind, seen, dev) for kind, seen, dev in changes
                   if seen.cockpit and seen.kind == "usb"]          # le wifi : rien à rouvrir
        if not cockpit:
            return
        if "cartes" in self.pages and any(k != "accès" for k, _s, _d in cockpit):
            self.pages["cartes"].rescan()
        refused = [seen.name for kind, seen, dev in cockpit
                   if dev is not None and dev.access in ("refusé", "partiel")]
        if refused and self.tray is not None:
            self.tray.showMessage("Pepit", tr("Accès refusé : {cartes}. Voir la page"
                                              " Périphériques.").format(cartes=", ".join(refused)),
                                  QSystemTrayIcon.Warning, 8000)

    # ------------------------------------------------------------ barre du haut
    def _make_tray(self):
        group = QActionGroup(self)                   # une seule page cochée à la fois
        group.setExclusive(True)
        self._actions = {}
        for name, label in PAGES.items():
            action = QAction(langues.tr(label), group)
            action.setCheckable(True)
            action.triggered.connect(lambda _=False, n=name: self.show(n))
            self._actions[name] = action
        self._maj_action = QAction(tr("Vérifier les mises à jour"), self)
        self._maj_action.triggered.connect(self.maj_menu)
        # la réponse donnée au premier lancement, qu'on peut changer ici
        self._maj_auto = QAction(tr("Chercher les nouvelles versions au lancement"), self)
        self._maj_auto.setCheckable(True)
        self._maj_auto.toggled.connect(self._maj_auto_change)
        self._diag_action = QAction(tr("Rapport de diagnostic (pour le forum)…"), self)
        self._diag_action.triggered.connect(self.diagnostic)
        self._theme_menu = self._menu_theme()
        self._langue_menu = self._menu_langue()
        self._quit_action = QAction(tr("Quitter Pepit"), self)
        self._quit_action.triggered.connect(lambda: self.quit())
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(QIcon(str(ICON)), self)
        tray.setToolTip("Pepit")
        menu = QMenu()
        for action in self._actions.values():
            menu.addAction(action)
        menu.addSeparator()
        xplane = QAction(tr("Lancer X-Plane"), menu)
        xplane.triggered.connect(self.launch_xplane)
        menu.addAction(xplane)
        menu.addSeparator()
        menu.addAction(self._maj_action)
        menu.addAction(self._maj_auto)
        menu.addMenu(self._theme_menu)
        menu.addMenu(self._langue_menu)
        menu.addAction(self._diag_action)
        menu.addSeparator()
        menu.addAction(self._quit_action)
        tray.setContextMenu(menu)
        self._menu = menu                    # garder une référence
        tray.activated.connect(lambda reason: self.show(self.current)
                               if reason == QSystemTrayIcon.Trigger else None)
        tray.show()
        return tray

    def _menu_theme(self):
        """Sous-menu « Thème » : comme le système, clair ou sombre (appliqué tout de suite)."""
        menu = QMenu(tr("Thème"))
        group = QActionGroup(menu)
        group.setExclusive(True)
        actuel = theme.lire(settings())
        for nom, texte in theme.CHOIX.items():
            action = QAction(langues.tr(texte), group)
            action.setCheckable(True)
            action.setChecked(nom == actuel)
            action.triggered.connect(lambda _=False, n=nom: self.changer_theme(n))
            menu.addAction(action)
        return menu

    def _menu_langue(self):
        """Sous-menu « Langue » : celle du système, ou une langue choisie (au redémarrage)."""
        menu = QMenu(tr("Langue"))
        group = QActionGroup(menu)
        group.setExclusive(True)
        actuel = settings().value(langues.CLE, langues.SYSTEME)
        choix = {langues.SYSTEME: tr("Comme le système"), **langues.LANGUES}
        for code, texte in choix.items():
            action = QAction(texte, group)
            action.setCheckable(True)
            action.setChecked(code == actuel)
            action.triggered.connect(lambda _=False, c=code: self.changer_langue(c))
            menu.addAction(action)
        return menu

    def changer_langue(self, code):
        """La langue est lue au lancement : proposer de redémarrer Pepit."""
        settings().setValue(langues.CLE, code)
        nouvelle = langues.langue_systeme() if code == langues.SYSTEME else code
        if nouvelle == langues.langue():
            return
        r = QMessageBox.question(self.window if self.window.isVisible() else None,
                                 tr("Langue"),
                                 tr("La nouvelle langue s'affichera au redémarrage de Pepit."
                                    " Redémarrer maintenant ?"))
        if r == QMessageBox.Yes:
            self.relancer()

    def changer_theme(self, nom):
        settings().setValue(theme.CLE, nom)
        theme.appliquer(self.app, nom)

    # ------------------------------------------------------------ nouvelles versions
    def _maj_au_lancement(self):
        """Version installée : demander une fois l'accord, puis vérifier (une fois par jour)."""
        from .. import maj
        if maj.installation() is None or os.environ.get(devmode.DEV):
            return                               # clone git : on se met à jour par git pull
        if self.maj.accord() is None:
            self.maj.demander_accord(self.window if self.window.isVisible() else None)
            self._maj_auto_montrer()
        if self.maj.peut_verifier():
            self.maj.verifier()

    def _maj_auto_montrer(self):
        """La case du menu suit la réponse enregistrée ; grisée dans un clone git."""
        from .. import maj
        self._maj_auto.blockSignals(True)
        self._maj_auto.setChecked(self.maj.accord() is True)
        self._maj_auto.blockSignals(False)
        self._maj_auto.setEnabled(maj.installation() is not None)

    def _maj_auto_change(self, oui):
        from .. import maj
        self.maj.changer_accord(oui)
        if oui and maj.installation() is not None and not os.environ.get(devmode.DEV):
            self.maj.verifier()                  # on vient d'accepter : vérifier tout de suite

    def _quoi_de_neuf(self):
        """Premier lancement après une mise à jour : ce qui a changé depuis la version
        d'avant (CHANGELOG.md), une seule fois."""
        from .. import __version__, maj
        vue = settings().value("maj/version_vue")
        settings().setValue("maj/version_vue", __version__)
        if not vue or vue == __version__ or not maj.plus_recente(__version__, vue):
            return                               # première installation, ou rien de neuf
        texte = maj.nouveautes(vue, __version__)
        if not texte:
            return
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout
        d = QDialog(self.window if self.window.isVisible() else None)
        d.setWindowTitle(tr("Quoi de neuf dans Pepit {version}").format(version=__version__))
        d.resize(640, 520)
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel(tr("Pepit est passé de la version {avant} à la {version}.")
                             .format(avant=vue, version=__version__)))
        vue_texte = QTextBrowser()
        vue_texte.setOpenExternalLinks(True)
        vue_texte.setMarkdown(texte)
        lay.addWidget(vue_texte, 1)
        ok = QDialogButtonBox(QDialogButtonBox.Ok)
        ok.accepted.connect(d.accept)
        lay.addWidget(ok)
        self._nouveautes = d
        d.show()

    def maj_menu(self):
        if self.maj.publication is not None:
            self.maj_ouvrir()
            return
        self._maj_manuelle = True
        self._maj_action.setText(tr("Vérification…"))
        self.maj.verifier()

    def _maj_resultat(self, publication, erreur):
        from .. import __version__
        manuelle, self._maj_manuelle = self._maj_manuelle, False
        if publication is not None:
            self._maj_action.setText(
                tr("Mettre à jour Pepit ({version})…").format(version=publication.version))
            self.window.montrer_maj(publication.version, self.maj_ouvrir)
            if self.tray is not None:
                self.tray.showMessage("Pepit", tr("Pepit {version} est disponible : menu de"
                                                  " l'icône, « Mettre à jour Pepit ».")
                                      .format(version=publication.version),
                                      QSystemTrayIcon.Information, 8000)
            if manuelle:
                self.maj_ouvrir()
            return
        self._maj_action.setText(tr("Vérifier les mises à jour"))
        if manuelle:
            QMessageBox.information(self.window if self.window.isVisible() else None,
                                    "Pepit",
                                    tr("Impossible de vérifier : {erreur}").format(erreur=erreur)
                                    if erreur else
                                    tr("Pepit {version} est à jour.").format(version=__version__))

    def maj_ouvrir(self):
        from ..gui.maj_dialog import MajDialog
        self._maj_dialog = MajDialog(self.maj.publication)
        self._maj_dialog.relancer.connect(self.relancer)
        self._maj_dialog.show()

    def carte_du_port(self, port):
        """(carte du profil, présentation) ouverte sur ce port série, ou None."""
        engine = getattr(self.pages.get("simulateur"), "engine", None)
        return None if engine is None else engine.carte_du_port(port)

    def utilisation(self, port):
        """Qui, dans Pepit, utilise ce port série : « carte « radar » du profil bae146-jf
        (PEPIT RADAR 1.0) », ou « » si personne."""
        trouve = self.carte_du_port(port)
        if trouve is None:
            return ""
        cid, banniere = trouve
        panel = self.pages.get("simulateur")
        profil = os.path.basename(os.path.normpath(getattr(panel, "path", "") or ""))
        texte = tr("carte « {carte} » du profil {profil}").format(carte=cid, profil=profil)
        return texte + (f" ({banniere})" if banniere else "")

    def diagnostic(self):
        from .. import diagnostic
        from ..gui.diagnostic_dialog import DiagnosticDialog, rassembler
        self._diag_dialog = DiagnosticDialog(diagnostic.rapport(rassembler(self)))
        self._diag_dialog.show()

    def _profil_enregistre(self):
        """Avant de fermer : les fichiers non enregistrés de la page Profil. Faux : rester."""
        page = self.pages.get("profil")
        if page is None or not page.non_enregistres():
            return True
        self.show("profil")
        return page.quitter()

    def relancer(self):
        if not self._profil_enregistre():
            return
        from ..gui.maj_dialog import commande_relance
        argv = commande_relance(self.current)
        QProcess.startDetached(argv[0], argv[1:])
        self.quit(demander=False)

    def quit(self, demander=True):
        if demander and not self._profil_enregistre():
            return
        self.quitting = True
        self.window.coque.panneau.arreter()
        self.usb.stop()
        for page in self.pages.values():
            page.close()                     # chacune se désabonne ; le cockpit ferme sa liaison
        self.window.close()
        self.hub.close()                     # puis les cartes elles-mêmes
        if self.tray is not None:
            self.tray.hide()
        self.app.quit()


def main(argv=None):
    args = parse(sys.argv[1:] if argv is None else argv)
    derniere = args.page is None             # l'icône « Pepit » du menu : la dernière page
    if os.environ.get(devmode.RELANCE) or derniere:   # (et la relance du mode développement)
        args.page = page_derniere(args.page or "simulateur")
    from .lenteurs import CHRONO
    debut = getattr(sys.modules.get("__main__"), "DEBUT", None)   # app/__main__.py
    if debut is not None:
        CHRONO.debut = CHRONO._dernier = debut
    CHRONO.etape("chargement du programme")
    prepare()
    profil_demande = Path(args.profil).resolve() if args.profil else None   # avant chdir
    preparer()                                   # installé : ~/Pepit et ses exemples
    os.chdir(REGLAGES)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Pepit")
    traduire_qt(app, langues.choisir(settings().value(langues.CLE, langues.SYSTEME)))
    theme.appliquer(app, theme.lire(settings()))      # avant la première fenêtre
    CHRONO.etape("Qt")
    from .lenteurs import Sentinelle             # sablier : noter où l'interface bloque
    app.sentinelle = Sentinelle().demarrer(app)   # gardée vivante avec l'application
    from . import bureau                         # l'icône du dock (pas la roue dentée)
    app.setDesktopFileName(bureau.NOM)
    bureau.installer()
    profile = (str(profil_demande.relative_to(ROOT)) if profil_demande is not None and
               profil_demande.is_relative_to(ROOT) else
               str(profil_demande) if profil_demande is not None else None)
    CHRONO.etape("préparation")
    message = instance.encode("afficher", DERNIERE if derniere else args.page,
                              *([profile] if profile else []))
    if not args.fond and instance.send(message):
        print(tr("Pepit est déjà ouvert : fenêtre au premier plan.") if derniere else
              tr("Pepit est déjà ouvert : page « {page} » affichée.")
              .format(page=langues.tr(PAGES[args.page])), flush=True)
        return 0
    if args.fond and instance.send(instance.encode("rien")):
        return 0                             # déjà en fond : rien à faire
    journal.installer()                          # l'instance qui reste écrit le journal
    from .. import __version__
    log.info("Pepit %s démarré (réglages : %s)", __version__, REGLAGES)
    channel = instance.Instance()
    if not channel.listen():
        log.error("impossible d'ouvrir le canal de l'instance unique")
    CHRONO.etape("instance unique")
    from ..logic import conversion               # profils d'un Pepit plus ancien
    convertis, _echecs = conversion.convertir_reglages()    # échec : dit en ouvrant le profil
    pepit = Pepit(app, profile)
    if convertis:
        pepit.annoncer_conversion(len(convertis))
    channel.message.connect(pepit.on_message)
    from .service import Service                 # les questions du serveur MCP
    pepit.service = Service(channel, AssignContext(pepit), pepit.hub, pepit)
    if not args.fond or pepit.tray is None:
        pepit.show(args.page)
        CHRONO.etape(f"page {PAGES[args.page]}")

    def premiere_image():
        CHRONO.etape("premier affichage")
        CHRONO.fin()                             # noté seulement si c'est lent
    QTimer.singleShot(0, premiere_image)
    code = app.exec()
    channel.close()
    return code
