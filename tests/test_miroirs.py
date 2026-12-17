"""Copies des écrans des cartes wifi (hw/miroirs) : Pepit redessine ce que le programme de
la carte affiche avec les valeurs envoyées, et la page Simulateur le montre."""

import importlib.util
import os
import shutil
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QCheckBox  # noqa: E402

from pepit.hw import miroirs  # noqa: E402
from pepit.hw.miroirs import carburant_bae146 as carburant  # noqa: E402
from pepit.hw.miroirs import carte_vitesses_bae146 as vitesses  # noqa: E402
from pepit.hw.miroirs import compas_bae146 as compas  # noqa: E402
from pepit.hw.miroirs import polices  # noqa: E402
from pepit.logic import config  # noqa: E402
from pepit.logic.iocp_outputs import IocpOutputs  # noqa: E402

APP = QApplication.instance() or QApplication([])
ICI = os.path.dirname(os.path.abspath(__file__))
GENERATEUR = os.path.join(ICI, "..", "arduino", "miroirs_polices.py")
MIRE_CARBURANT = {201: 4200, 202: 4150, 203: 1500}


def allumes(ecran, x0, y0, x1, y1):
    """Points allumés de l'OLED dans le rectangle [x0, x1[ × [y0, y1[."""
    return sum(ecran.points[y * carburant.LARGEUR + x] for y in range(y0, y1) for x in range(x0, x1))


class TestRegistre(unittest.TestCase):
    def test_programmes_connus(self):
        for nom in miroirs.PROGRAMMES:
            copie = miroirs.copie(nom)
            self.assertTrue(os.path.isdir(os.path.join(ICI, "..", "arduino", nom)), nom)
            largeur, hauteur, pixels, fmt = copie.image({})
            self.assertEqual((largeur, hauteur), (copie.LARGEUR, copie.HAUTEUR))
            self.assertEqual(len(pixels), largeur * hauteur * (3 if fmt == "rvb" else 1))
        self.assertIsNone(miroirs.copie("inconnu"))
        self.assertIsNone(miroirs.copie(None))

    def test_profil_du_146(self):
        cockpit = config.load("config/avions/bae146-jf")
        self.assertEqual({c.id: c.programme for c in cockpit.cards.values() if c.programme},
                         {"arduino_carburant": "carburant_bae146",
                          "ecran_vitesses": "carte_vitesses_bae146",
                          "compas": "compas_bae146"})

    def test_programme_inconnu_refuse(self):
        with self.assertRaises(config.ConfigError) as e:
            config.parse({"cards": {"x": {"product": "IOCP", "port": 8092, "programme": "y"}}})
        self.assertIn("compas_bae146", str(e.exception))


class TestCarburant(unittest.TestCase):
    def test_bandeau_inverse_et_libelles(self):
        e = carburant.dessiner(MIRE_CARBURANT)
        bandeau = allumes(e, 30, 0, 90, 8)
        self.assertGreater(bandeau, 60 * 8 // 2)           # texte noir sur fond allumé
        self.assertEqual(allumes(e, 30, 8, 90, 14), 0)

    def test_tirets_tant_que_rien_n_est_recu(self):
        vide = carburant.dessiner({})
        tiret = allumes(vide, 4, 14, 52, 30)               # « ---- » : 4 traits de 10 × 2
        self.assertEqual(tiret, 4 * 10 * 2)
        self.assertNotEqual(carburant.dessiner(MIRE_CARBURANT).points, vide.points)

    def test_total_seulement_avec_les_trois(self):
        deux = carburant.dessiner({201: 4200, 202: 4150})
        self.assertEqual(allumes(deux, 64, 50, 112, 64), 4 * 10 * 2)   # « ---- »
        trois = carburant.dessiner(MIRE_CARBURANT)
        self.assertGreater(allumes(trois, 64, 50, 112, 64), 4 * 10 * 2)

    def test_cinq_chiffres_passent_a_la_ligne(self):
        """Comme Adafruit GFX : le 5e chiffre à droite ne tient plus, il repart à x = 0."""
        e = carburant.dessiner({202: 12345})
        self.assertGreater(allumes(e, 0, 30, 12, 32), 0)   # haut du « 5 », ligne suivante


class TestCarteDesVitesses(unittest.TestCase):
    def test_cadre_de_la_masse_et_attente(self):
        e = vitesses.dessiner({})
        self.assertEqual(e.points[18 * vitesses.LARGEUR + 18], vitesses.NOIR)
        self.assertEqual(e.points[0], vitesses.BLANC)
        page = vitesses.dessiner({210: 38000, 211: 128})
        self.assertNotEqual(page.points, e.points)

    def test_case_vide_un_tiret(self):
        a = vitesses.dessiner({210: 38000, 211: 0})
        b = vitesses.dessiner({210: 38000})
        self.assertEqual(a.points, b.points)

    def test_image_en_gris(self):
        _l, _h, pixels, fmt = vitesses.image({})
        self.assertEqual(fmt, "gris")
        self.assertEqual(set(pixels) - {17 * n for n in range(16)}, set())


class TestCompas(unittest.TestCase):
    def test_attente_sans_cap(self):
        e = compas.dessiner({})
        repere = e.couleur_repere
        self.assertEqual(e.fb[0 * compas.W + compas.CX], repere)       # repère en haut
        self.assertNotEqual(e.fb[compas.CY * compas.W + compas.CX], repere)   # pas derrière

    def test_le_tambour_tourne(self):
        a, b = compas.dessiner({230: 450}), compas.dessiner({230: 900})
        self.assertNotEqual(a.fb, b.fb)
        self.assertEqual(compas.dessiner({230: 450 + 3600}).fb, a.fb)

    def test_lampe_ambree(self):
        jour = compas.dessiner({230: 0})
        lampe = compas.dessiner({230: 0, 233: 100, 234: 0})
        r, b = lampe.couleur_repere >> 11, lampe.couleur_repere & 0x1F
        self.assertGreater(r, b)
        self.assertNotEqual(jour.fb, lampe.fb)

    def test_la_rose_bute(self):
        self.assertEqual(compas.dessiner({230: 0, 231: 400}).fb,
                         compas.dessiner({230: 0, 231: 180}).fb)


class TestPolices(unittest.TestCase):
    """polices.py est fabriqué par arduino/miroirs_polices.py : il suit etiquettes.h."""

    def test_etiquettes_a_jour(self):
        spec = importlib.util.spec_from_file_location("miroirs_polices", GENERATEUR)
        gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen)
        self.assertEqual({t: (w, h, d) for t, w, h, d in gen.etiquettes()}, polices.ETIQUETTES)

    def test_degre_et_chiffres(self):
        for police in (polices.ROBOTO, polices.ROBOTO12):
            for c in "0123456789VRFTOE-":
                self.assertIsNotNone(police.glyphe(ord(c)), c)
        self.assertIsNotNone(polices.ROBOTO.glyphe(0xB0))
        self.assertEqual(len(polices.GLCDFONT), 1280)


class TestVue(unittest.TestCase):
    def test_l_apercu_suit_la_mire(self):
        from pepit.panel.ecran_wifi import ApercuCarteWifi
        ctrl = IocpOutputs("afficheur", {201: "a", 202: "b", 203: "c"}, essai=MIRE_CARBURANT)
        vue = ApercuCarteWifi(carburant, [ctrl])
        self.addCleanup(vue.deleteLater)
        avant = vue.image()
        ctrl.essai = True
        self.assertEqual(vue.valeurs(), MIRE_CARBURANT)
        self.assertNotEqual(vue.image(), avant)

    def test_page_simulateur_du_146(self):
        from tests.test_largeurs import fenetre, sans_materiel
        from pepit.panel.ecran_wifi import EcranWifiWidget
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier, True)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, dossier)
        with sans_materiel():
            win, _coque, pages = fenetre(dossier)
            sim = pages["simulateur"]
            for inst in ("carburant", "carte_vitesses", "compas"):
                self.assertEqual(len(sim.pages[inst].findChildren(EcranWifiWidget)), 1, inst)
            self.assertEqual(sim.pages["radar"].findChildren(EcranWifiWidget), [])
            vue = sim.pages["compas"].findChildren(EcranWifiWidget)[0].apercu
            self.assertEqual(len(vue.commandes), 3)          # cap, lampe, jour
            for case in sim.pages["compas"].findChildren(QCheckBox, "essai"):
                case.setChecked(True)
            self.assertEqual(vue.valeurs(), {230: 450, 231: 150, 232: 50, 233: 100, 234: 20})
            for p in pages.values():
                p.close()
            win.close()
            win.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    unittest.main()
