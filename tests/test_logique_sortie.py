"""0.7 : les calculs sortis des fenêtres, testés sans Qt."""

import unittest

from pepit.hw import authorize, mastercard, nano
from pepit.logic import controls
from pepit.logic.gauges import format_value


class TestFormatValeur(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_value(-3350, "ft/min"), "−3\u202f350 ft/min")
        self.assertEqual(format_value(18, "°"), "18°")
        self.assertEqual(format_value(2.5, ""), "2,5")
        self.assertEqual(format_value(-0.01, "%"), "0%")


class TestDme(unittest.TestCase):
    def dme(self, distance, mode="ID", ident="LUL", gs=240):
        d = controls.make("dme", {"type": "dme_indicator"})
        d.set_sim(distance=distance, groundspeed=gs, ident=ident)
        d.mode = mode
        return d

    def test_dixiemes_sous_200(self):
        cells, dot, lit = self.dme(12.34).cellules()
        self.assertEqual(cells[:4], ["", "1", "2", "3"])
        self.assertEqual(dot, 2)
        self.assertEqual(cells[5:9], list("LUL "))
        self.assertIn("NM", lit)

    def test_entier_au_dela(self):
        cells, dot, _ = self.dme(250.7, mode="KT").cellules()
        self.assertEqual(cells[1:4], list("250"))
        self.assertIsNone(dot)
        self.assertEqual(cells[5:9], list(" 240"))

    def test_sans_signal(self):
        cells, _, _ = self.dme(None).cellules()
        self.assertEqual(cells[1:4], list("---"))
        self.assertEqual(cells[6:9], list("---"))


class TestManette(unittest.TestCase):
    def test_ecran(self):
        m = controls.make("g", {"type": "throttle_axis", "axis": 0, "datarefs": ["a"],
                                "ralenti": 0.72, "plein_gaz": 0.0, "coupure": 0.8,
                                "valeur_coupure": -1})
        self.assertIsNone(m.affichage())
        m.on_axis(0, 0.0, 0)
        self.assertEqual(m.affichage()[0], "100 %")
        self.assertIn("plein gaz", m.affichage()[1])
        m.on_axis(0, 0.75, 1)
        self.assertIn("derrière le cran", m.affichage()[1])
        m.on_axis(0, 0.9, 2)
        self.assertEqual(m.affichage()[0], "OFF")


class TestMasqueSorties(unittest.TestCase):
    def test_une_puis_toutes(self):
        m = mastercard.MasqueSorties()
        seg, bits, rapport = m.changer(11, True)
        self.assertEqual(rapport, mastercard.output_report(seg, bits))
        self.assertTrue(bits)
        _, bits2, _ = m.changer(11, False)
        self.assertEqual(bits2, 0)
        rapports = m.tout([11, 12, 40], True)
        self.assertEqual([s for s, _ in rapports], sorted({mastercard.output_location(n)[0]
                                                           for n in (11, 12, 40)}))


class TestDivers(unittest.TestCase):
    def test_broches(self):
        self.assertIn("LED", nano.conseil_broche(13))
        self.assertIn("A0", nano.conseil_broche(14))
        self.assertIn("GPIO16", nano.conseil_broche(16, "d1mini"))

    def test_pkexec(self):
        self.assertTrue(authorize.resultat(0, "TCA", "044f:0407").startswith("accès ouvert"))
        self.assertIn("refusée", authorize.resultat(126, "TCA", "044f:0407", "non"))
        self.assertIn("(3)", authorize.resultat(3, "TCA", "044f:0407"))


if __name__ == "__main__":
    unittest.main()
