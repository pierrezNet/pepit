"""Panneau d'annonces : description des voyants, état selon X-Plane, profil du 146,
écran du PC (config/ecrans.yaml)."""

import os
import tempfile
import unittest

from pepit.hw import screens
from pepit.logic import config
from pepit.logic.annunciator_panel import AnnunciatorPanel

ICI = os.path.dirname(os.path.abspath(__file__))
PROFIL_146 = os.path.join(ICI, "..", "config", "avions", "bae146-jf")


def panneau(**kw):
    voyants = [{"texte": "ENG 1|FIRE", "couleur": "rouge", "barres": 2},
               "APU", None, {"texte": "ELECT", "couleur": "ambre", "barres": 1, "fleche": True},
               {"texte": "PARK BRK|ON", "couleur": "ambre"}]
    return AnnunciatorPanel("annonces", "x/AnnLtA", voyants, colonnes=2, premier=1, **kw)


class TestPanneau(unittest.TestCase):
    def test_description(self):
        p = panneau()
        self.assertEqual(p.rangees, 3)
        self.assertEqual(p.taille, (55.0, 33.0))
        self.assertEqual(p.cases[0].lignes, ("ENG 1", "FIRE"))
        self.assertEqual(p.cases[1].couleur, "blanc")                 # par défaut
        self.assertIsNone(p.cases[2])
        self.assertTrue(p.cases[3].fleche)
        # une case vide garde sa place : le 4e voyant est l'élément 4 du tableau
        self.assertEqual(p.sim_datarefs(), ["x/AnnLtA[1]", "x/AnnLtA[2]", "x/AnnLtA[4]",
                                            "x/AnnLtA[5]"])
        x, y = p.position(3)                                          # rangée 2, colonne 2
        self.assertAlmostEqual(x, 27.5 + 0.75)
        self.assertAlmostEqual(y, 11 + 0.65)

    def test_erreurs(self):
        for voyants in ([{"texte": "A", "couleur": "violet"}], [{"texte": "A", "barres": 3}],
                        [{"texte": ""}], [{"texte": "A", "clignote": True}], []):
            with self.assertRaises(ValueError):
                AnnunciatorPanel("a", "x", voyants)

    def test_etat_selon_x_plane(self):
        p = panneau()
        p.on_sim("x/AnnLtA[1]", 1.0, 0)
        p.on_sim("x/AnnLtA[5]", 0.52, 0)
        p.on_sim("x/AnnLtA[4]", 0.01, 0)                              # sous le seuil : éteint
        self.assertEqual(p.etat(), (0, 0, None, 0, 0))                # X-Plane pas relié
        p.sim_connected = True
        self.assertEqual(p.etat(), (1.0, 0, None, 0, 0.5))
        self.assertEqual(p.poll(0), "2 allumé(s) : ENG 1 FIRE, PARK BRK ON")
        self.assertIsNone(p.poll(1))                                  # rien de neuf
        p.on_sim("x/AnnLtA[1]", 3.0, 2)                               # borné à 1
        self.assertIsNone(p.poll(2))
        p.on_sim("x/AnnLtA[1]", 0.0, 3)
        p.on_sim("x/AnnLtA[5]", 0.0, 3)
        self.assertEqual(p.poll(3), "tout éteint")

    def test_essai(self):
        p = panneau()
        p.essai = True
        self.assertEqual(p.etat(), (1.0, 1.0, None, 1.0, 1.0))
        self.assertTrue(p.poll(0).startswith("4 allumé(s)"))


class TestProfil146(unittest.TestCase):
    def test_charge(self):
        c = config.load(PROFIL_146)
        p = c.instruments["panneau_annonces"].controls["annonces"]
        self.assertEqual(c.cards["ecran_annonces"].product, "ECRAN")
        self.assertEqual((p.colonnes, p.rangees, p.taille), (4, 19, (110.0, 209.0)))
        # relevé dans l'objet 3D du 146 : AnnLtA[24] = OIL 4 LO PRESS, [67] = PARK BRK ON
        self.assertEqual(p.cases[23].lignes, ("OIL 4", "LO PRESS"))
        self.assertEqual(p.cases[23].indice, 24)
        self.assertEqual(p.cases[66].lignes, ("PARK BRK", "ON"))
        self.assertIsNone(p.cases[54])                                # case sans voyant

    def test_carte_ecran_obligatoire(self):
        data = {"cards": {"tq": {"product": "TCA Q-Eng 1&2"}},
                "instruments": {"p": {"card": "tq", "controls": {
                    "a": {"type": "annunciator_panel", "dataref": "x/AnnLtA", "voyants": ["A"]}}}}}
        with self.assertRaisesRegex(config.ConfigError, "écran du PC"):
            config.parse(data)
        data["cards"]["tq"]["product"] = "ECRAN"
        config.parse(data)


class TestEcrans(unittest.TestCase):
    def test_rotation_gardee(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "ecrans.yaml")
            screens.save_screens({"annonces": screens.ScreenSetup("HDMI-0", [10, 0, 10, 0], 90),
                                  "cdu1": screens.ScreenSetup("HDMI-2")}, f)
            lu = screens.load_screens(f)
            self.assertEqual(lu["annonces"].rotation, 90)
            self.assertEqual(lu["annonces"].margins, [10, 0, 10, 0])
            self.assertEqual(lu["cdu1"].rotation, 0)
            with open(f) as fh:
                self.assertNotIn("rotation: 0", fh.read())            # rien de neuf pour le CDU


if __name__ == "__main__":
    unittest.main()
