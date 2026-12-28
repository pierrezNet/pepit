"""Écran de référence 1280 × 800 (0.9, étape 9) : la fenêtre entière, en français et en
anglais, assistant ouvert ou replié, tient sans rien couper ; la page Cartes empile ses deux
colonnes quand la place manque.

Aucun matériel ni réseau : ports série, serveur de la tablette et sondeur des Nano sont
remplacés (le profil du 146 a une carte série, le radar, et une tablette)."""

import os
import shutil
import tempfile
import unittest
from contextlib import ExitStack
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QBoxLayout, QCheckBox, QMainWindow  # noqa: E402

APP = QApplication.instance() or QApplication([])

from pepit import langues  # noqa: E402

LARGEUR, HAUTEUR = 1280, 800
PROFIL = "config/avions/bae146-jf"


def _port_refuse(*_a, **_k):
    raise OSError("test : aucun port ouvert")


class _Vide:
    def trouves(self):
        return []


def sans_materiel():
    """Les remplacements qui empêchent d'ouvrir un port ou un serveur, et de parler à un
    X-Plane lancé à côté (ExitStack) : aucun paquet UDP ne part (ni abonnement, ni
    écriture, ni commande), l'API web n'est ni lue ni écoutée."""
    pile = ExitStack()
    for cible in ("pepit.hw.serial_link.ouvrir_port", "pepit.hw.nano.ouvrir_port",
                  "pepit.hw.iocp_serie.ouvrir_port", "pepit.hw.page_web.ThreadingHTTPServer",
                  "pepit.hw.ecran_reseau.ouvrir", "pepit.hw.reglage_ecran.ouvrir_port",
                  "pepit.sim.xplane_catalog._get"):
        pile.enter_context(mock.patch(cible, _port_refuse))
    pile.enter_context(mock.patch("pepit.sim.xplane.XPlane._send", lambda *_a, **_k: None))
    for classe in ("xplane_web.XPlaneWeb", "xplane_web.XPlaneCommandes",
                   "xplane_radar.XPlaneRadar"):     # radar : sans socket, rien ne part
        pile.enter_context(mock.patch(f"pepit.sim.{classe}.start", lambda self: self))
    pile.enter_context(mock.patch("pepit.hw.nano.sondeur", lambda: _Vide()))
    pile.enter_context(mock.patch("pepit.gui.peripheriques.remember", lambda *a, **k: None))
    pile.enter_context(mock.patch("pepit.panel.app.remember"))
    pile.enter_context(mock.patch("pepit.hw.screens.save_screens"))
    return pile


class ContexteProfil:
    """Ce que la page Profil demande à l'application (app/main.AssignContext)."""

    def __init__(self, dossier):
        self.dossier = os.path.abspath(dossier)

    def profile_path(self):
        return self.dossier

    def cockpit(self):
        from pepit.logic import config
        try:
            return config.load(self.dossier)
        except config.ConfigError:
            return None

    def web_address(self):
        return "127.0.0.1", 8086


def fenetre(dossier):
    """La coque et ses quatre pages, comme app/main.py les assemble (barre du haut
    remplie par la page Simulateur) ; rend (fenêtre, coque, pages)."""
    from pepit.gui.app import MainWindow
    from pepit.gui.coque import Coque
    from pepit.gui.page_profil import PageProfil
    from pepit.gui.peripheriques import PeripheriquesPage
    from pepit.panel.app import PanelWindow
    from tests.test_page_cartes import ConcentrateurAvecCarte, Contexte, FausseCarte, io32
    from tests.test_page_peripheriques import HUB, SERIE, Veilleur
    from tests.test_page_simulateur import Concentrateur

    coque = Coque(QSettings("pepit", "app"))
    win = QMainWindow()
    win.setCentralWidget(coque)
    sim = PanelWindow(PROFIL, hub=Concentrateur())
    for t in (sim.watch, sim.retry, sim.tick):
        t.stop()
    sim.balise.close()
    sim.balise.poll = lambda now=None: []
    coque.journal.addWidget(sim.dans_la_coque())
    coque.barre.regler_profil(sim.profile_box.currentText().strip())
    etat = sim.etat_barre()
    coque.barre.xplane.regler(*etat["xplane"])
    coque.barre.cartes.regler(*etat["cartes"])
    coque.barre.lancer.setText(sim.xplane_btn.text())
    cartes = MainWindow(ConcentrateurAvecCarte(FausseCarte(), io32()),
                        Contexte(("bae146-jf", ("B461", "B462", "B463"), "")))
    cartes.dans_la_coque()
    veilleur = Veilleur(dossier)
    veilleur.brancher(HUB, SERIE)
    peri = PeripheriquesPage(veilleur)
    peri.dans_la_coque(lambda *_a: None)
    profil = PageProfil(ContexteProfil(PROFIL))
    pages = {"simulateur": sim, "cartes": cartes, "peripheriques": peri, "profil": profil}
    for p in pages.values():
        p.setWindowFlags(Qt.Widget)
        coque.pages.addWidget(p)
    win.resize(LARGEUR, HAUTEUR)
    return win, coque, pages


class TestEcranDeReference(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.dossier)
        pile = sans_materiel()
        self.addCleanup(pile.close)

    def tearDown(self):
        langues.choisir("fr")
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        shutil.rmtree(self.dossier, ignore_errors=True)

    def ouvrir(self, langue):
        langues.choisir(langue)               # avant les fenêtres : tr() à la construction
        win, coque, pages = fenetre(self.dossier)
        self.addCleanup(self.fermer, win, pages)
        win.show()
        APP.processEvents()
        return win, coque, pages

    @staticmethod
    def fermer(win, pages):
        for p in pages.values():
            p.close()
        win.close()
        win.deleteLater()

    def test_tout_tient_en_francais_et_en_anglais(self):
        for langue in ("fr", "en"):
            with self.subTest(langue=langue):
                win, coque, pages = self.ouvrir(langue)
                for ouvert in (False, True):
                    coque.ouvrir_assistant(ouvert)
                    APP.processEvents()
                    m = win.minimumSizeHint()
                    self.assertLessEqual(m.width(), LARGEUR, f"{langue}, assistant {ouvert}")
                    self.assertLessEqual(m.height(), HAUTEUR, f"{langue}, assistant {ouvert}")
                    barre = coque.barre.minimumSizeHint().width()
                    self.assertLessEqual(barre, LARGEUR - coque.rail.width(), langue)

    def test_colonnes_de_la_carte_empilees_si_etroit(self):
        win, coque, pages = self.ouvrir("en")
        cartes = pages["cartes"]
        coque.pages.setCurrentWidget(cartes)
        vue = cartes.stack.currentWidget()
        top = vue._colonnes[0]
        coque.ouvrir_assistant(False)
        APP.processEvents()
        self.assertEqual(top.direction(), QBoxLayout.LeftToRight)
        coque.ouvrir_assistant(True)                     # 340 px de moins
        APP.processEvents()
        self.assertEqual(top.direction(), QBoxLayout.TopToBottom)
        defile = vue._defile
        self.assertFalse(defile.horizontalScrollBar().isVisible())   # rien de coupé à droite



class TestRienNeSort(unittest.TestCase):
    """Sous sans_materiel(), la page Simulateur qui tourne (horloge du moteur, mire du radar)
    n'envoie rien : ni à X-Plane (UDP, API web), ni ailleurs. Un X-Plane lancé à côté ne
    reçoit donc ni abonnement, ni écriture, ni commande."""

    def test_aucun_paquet(self):
        import socket
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier, True)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, dossier)
        envois = []
        with sans_materiel(), \
                mock.patch.object(socket.socket, "sendto",
                                  lambda _s, _p, adresse: envois.append(adresse)), \
                mock.patch("socket.create_connection",
                           lambda adresse, *_a, **_k: envois.append(adresse)):
            win, _coque, pages = fenetre(dossier)
            sim = pages["simulateur"]
            sim.surligner("radar")
            for case in sim.pages["radar"].findChildren(QCheckBox, "essai"):
                case.setChecked(True)
            for _ in range(5):
                sim.tick.timeout.emit()
                APP.processEvents()
            for p in pages.values():
                p.close()
            win.close()
            win.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertEqual(envois, [])


class TestAssistantDAssignation(unittest.TestCase):
    """La fenêtre de l'assistant (1000 × 720) tient dans les deux langues, volet ouvert."""

    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.dossier)
        patch = mock.patch("pepit.sim.xplane_catalog.lister", return_value=([], []))
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        langues.choisir("fr")
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        shutil.rmtree(self.dossier, ignore_errors=True)

    def test_tient_dans_sa_taille(self):
        import yaml
        from pepit.logic.assistant import Factice
        from tests.test_assistant_fenetre import Contexte, FausseVue
        profil = os.path.join(self.dossier, "profil")
        os.makedirs(profil)
        with open(os.path.join(profil, "sim.yaml"), "w") as f:
            yaml.safe_dump({"sim": {"type": "xplane", "adresse": "127.0.0.1", "port": 49000}}, f)
        with open(os.path.join(profil, "materiel.yaml"), "w") as f:
            yaml.safe_dump({"cartes": {"io32": {"produit": "USB32I04AD"}}}, f)
        QSettings("pepit", "app").setValue("assistant/ouvert", True)
        for langue in ("fr", "en"):
            with self.subTest(langue=langue):
                langues.choisir(langue)
                from pepit.gui.assistant import AssignDialog
                ctx = Contexte(profil)
                ctx.fournisseur = Factice
                d = AssignDialog(FausseVue(), ctx)
                for n in range(3):
                    d.pages.setCurrentIndex(n)
                    m = d.minimumSizeHint()
                    self.assertLessEqual(m.width(), 1000, f"{langue}, étape {n + 1}")
                    self.assertLessEqual(m.height(), 720, f"{langue}, étape {n + 1}")
                d.close()
                d.deleteLater()


if __name__ == "__main__":
    unittest.main()
