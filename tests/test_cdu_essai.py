"""Page d'essai du MCDU (logic/cdu_essai) et vue du CDU dans la page Simulateur : l'écran
et son réglage, sans touches à cliquer (elles s'essaient dans la page Cartes)."""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from pepit.logic import cdu_essai  # noqa: E402

APP = QApplication.instance() or QApplication([])


class TestPageEssai(unittest.TestCase):
    def test_taille_de_l_ecran(self):
        for colonnes, lignes in ((24, 16), (25, 14)):
            page = cdu_essai.page(colonnes, lignes)
            self.assertEqual(len(page), lignes)
            for texte, styles in page:
                self.assertEqual((len(texte), len(styles)), (colonnes, colonnes))

    def test_lignes_face_aux_lsk(self):
        page = cdu_essai.page()
        for n in range(1, 7):                       # LSK n : ligne de données 2n
            texte, _ = page[2 * n]
            self.assertEqual((texte[0], texte[-1]), ("<", ">"), texte)

    def test_couleurs_tailles_inverse(self):
        page = cdu_essai.page()
        styles = {s for _t, ligne in page for s in ligne}
        self.assertEqual({s & 0x07 for s in styles} - {0}, set(range(1, 8)))   # 7 couleurs
        self.assertTrue(any(s & cdu_essai.GROS for s in styles))
        self.assertTrue(any(s and not s & cdu_essai.GROS for s in styles))
        texte, bas = page[-1]
        self.assertTrue(all(s & cdu_essai.INVERSE for s in bas))
        self.assertIn("VIDEO INVERSE", texte)


class Concentrateur:
    present, cards = [], {}

    def refresh(self):
        return []

    def release(self, card, owner):
        pass


class TestVueCdu(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.dossier.name)
        patch = mock.patch("pepit.panel.app.remember")
        patch.start()
        self.addCleanup(patch.stop)
        ecrans = mock.patch("pepit.hw.screens.save_screens")     # config/ecrans.yaml intact
        ecrans.start()
        self.addCleanup(ecrans.stop)
        from pepit.panel.app import PanelWindow
        self.w = PanelWindow("config/avions/b738-laminar", hub=Concentrateur())
        for minuterie in (self.w.watch, self.w.retry, self.w.tick):
            minuterie.stop()
        self.w.balise.close()

    def tearDown(self):
        self.w.close()
        self.dossier.cleanup()

    def test_ecran_sans_touches(self):
        page = self.w.pages["cdu"]
        self.assertFalse([b for b in page.findChildren(QPushButton)
                          if b.text() == "—" or b.text().startswith("LSK")])
        clavier = self.w.widgets[("cdu", "touches")]
        self.assertFalse(clavier.findChildren(QPushButton))

    def test_page_d_essai_sur_les_deux_ecrans(self):
        ecran = self.w.widgets[("cdu", "ecran")]
        ecran.essai.setChecked(True)                         # la logique montre la page
        self.assertTrue(ecran.ctrl.essai)                    # (l'aperçu et l'écran physique
        self.assertEqual(ecran.ctrl.lines(), cdu_essai.page())   # dessinent ctrl.lines())
        ecran.screen.grab()                                  # dessin sans erreur
        ecran.window.canvas.grab()
        ecran.essai.setChecked(False)
        self.assertFalse(ecran.ctrl.essai)
        self.assertNotEqual(ecran.ctrl.lines(), cdu_essai.page())


class TestCadreApercu(unittest.TestCase):
    def test_centre_et_jamais_plus_haut_que_la_vue(self):
        from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget
        from pepit.panel.outils import CadreApercu
        zone = QScrollArea()
        zone.setWidgetResizable(True)
        contenu = QWidget()
        lay = QVBoxLayout(contenu)
        lay.setContentsMargins(0, 0, 0, 0)
        apercu = QWidget()
        cadre = CadreApercu(apercu, 0.5)                  # deux fois plus haut que large
        lay.addWidget(cadre)
        lay.addStretch()
        zone.setWidget(contenu)
        zone.resize(600, 400)
        zone.show()
        self.addCleanup(zone.deleteLater)
        APP.processEvents()
        visible = zone.viewport().height()
        self.assertLessEqual(apercu.height(), visible - CadreApercu.MARGE_BAS)
        self.assertAlmostEqual(apercu.width() / apercu.height(), 0.5, delta=0.02)
        gauche = apercu.x()
        droite = cadre.width() - apercu.x() - apercu.width()
        self.assertLessEqual(abs(gauche - droite), 1)       # centré
        self.assertEqual(apercu.y(), 0)                     # calé en haut


class TestTailleSelonLaDefinition(unittest.TestCase):
    def test_petits_ecrans_agrandis_d_un_facteur_entier(self):
        from pepit.panel.outils import taille_max
        self.assertEqual(taille_max((128, 64)), (384, 192))      # carburant : × 3
        self.assertEqual(taille_max((128, 128)), (384, 384))     # compas : × 3
        self.assertEqual(taille_max((480, 320)), (480, 320))     # radar : tel quel
        self.assertEqual(taille_max((540, 960)), (540, 960))

    def test_l_apercu_ne_depasse_pas(self):
        from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget
        from pepit.panel.outils import CadreApercu
        zone = QScrollArea()
        zone.setWidgetResizable(True)
        contenu = QWidget()
        lay = QVBoxLayout(contenu)
        apercu = QWidget()
        lay.addWidget(CadreApercu(apercu, 2, definition=(128, 64)))
        lay.addStretch()
        zone.setWidget(contenu)
        zone.resize(1400, 900)
        zone.show()
        self.addCleanup(zone.deleteLater)
        APP.processEvents()
        self.assertEqual((apercu.width(), apercu.height()), (384, 192))


class TestEcransEnDeuxColonnes(unittest.TestCase):
    """Règle de la page Simulateur : la vue d'un écran ou d'un afficheur dessiné montre
    l'écran à gauche (CadreApercu), ses réglages à droite (deux_colonnes), moitié-moitié."""

    def verifier(self, vue):
        from PySide6.QtWidgets import QHBoxLayout
        from pepit.panel.outils import CadreApercu
        self.addCleanup(vue.deleteLater)
        self.assertIsInstance(vue.layout(), QHBoxLayout, type(vue).__name__)
        self.assertEqual(len(vue.findChildren(CadreApercu)), 1, type(vue).__name__)
        lay = vue.layout()
        self.assertEqual([lay.stretch(i) for i in range(lay.count())], [1, 1])

    def test_dme(self):
        from pepit.logic.dme_indicator import DmeIndicator
        from pepit.panel.instruments import DmeWidget
        self.verifier(DmeWidget(DmeIndicator("dme")))

    def test_radar(self):
        from pepit.logic.weather_radar import WeatherRadar
        from pepit.panel.ecran_radar import RadarWidget
        self.verifier(RadarWidget(WeatherRadar("image", portee=40)))

    def test_cartes_wifi(self):
        from pepit.hw import miroirs
        from pepit.panel.ecran_wifi import EcranWifiWidget
        for nom in miroirs.PROGRAMMES:
            self.verifier(EcranWifiWidget(miroirs.copie(nom), nom, []))

    def test_carte_ecran(self):
        from pathlib import Path
        from pepit.logic import config
        from pepit.panel.planche import PlancheWidget
        cockpit = config.load(Path(__file__).parent.parent / "config/avions/exemple-ecran-esp32")
        inst = cockpit.instruments["ecran"]
        self.verifier(PlancheWidget(next(iter(inst.controls.values())), lambda: None,
                                    cockpit.cards[inst.card].ecran))


if __name__ == "__main__":
    unittest.main()
