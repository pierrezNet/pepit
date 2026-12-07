"""Boîtier à modes décrit mode par mode (logic/boitier.py) : l'exemple du forum."""

import unittest

from pepit.logic import config
from pepit.logic.boitier import BoitierError, developper
from pepit.logic.engine import Engine

FORUM = {"type": "boitier",
         "encodeurs": {"enc1": [2, 3, 4], "enc2": [5, 6, 7], "enc3": [8, 9, 10]},
         "modes": {"radio": {"enc2": {"turn": "com1_mhz", "push": {"mode": "pilote"}},
                             "enc3": {"turn": "com1_khz", "push": "com1_swap"}},
                   "pilote": {"enc1": {"turn": "ap_speed"},
                              "enc2": {"turn": "ap_heading"},
                              "enc3": {"turn": "ap_altitude", "push": {"mode": "radio"}}}},
         "ecran": {"radio": ["{com1:7.3f}"], "pilote": ["{ap_heading:03.0f}"]},
         "leds": {"radio": "A1", "pilote": "A2"}}


def cockpit(boitier=FORUM):
    return config.parse({"cards": {"nano": {"product": "PEPIT-GENERIQUE"}},
                         "instruments": {"b": {"card": "nano",
                                               "controls": {"boitier": boitier}}}})


class Concentrateur:
    def refresh(self):
        return []

    def close(self):
        pass


class TestDevelopper(unittest.TestCase):
    def test_exemple_du_forum(self):
        c = developper("boitier", FORUM)
        self.assertEqual(c["mode"]["changer"], {"radio": {7: "pilote"}, "pilote": {10: "radio"}})
        self.assertEqual(c["enc2_radio"]["command_up"], "sim/radios/stby_com1_coarse_up_833")
        self.assertEqual((c["enc2_pilote"]["mode"], c["enc2_pilote"]["inputs"]), ("pilote", [5, 6]))
        self.assertEqual(c["enc3_appui_radio"]["inputs"], {10: "sim/radios/com1_standy_flip"})
        self.assertEqual(c["ecran"]["valeurs"]["com1"],
                         "sim/cockpit2/radios/actuators/com1_frequency_hz_833")
        self.assertEqual(c["ecran"]["echelles"], {"com1": 0.001})
        self.assertEqual(c["mode"]["leds"], {"radio": "A1", "pilote": "A2"})

    def test_erreurs(self):
        def avec(**modif):
            return dict(FORUM, **modif)
        with self.assertRaisesRegex(BoitierError, "encodeur inconnu"):
            developper("b", avec(modes={"radio": {"enc9": {"turn": "com1_mhz"}},
                                        "pilote": {"enc2": {"push": {"mode": "radio"}}}}))
        with self.assertRaisesRegex(BoitierError, "inconnu.*com1_mhz"):
            developper("b", avec(modes={"radio": {"enc2": {"turn": "freq"}}}))
        with self.assertRaisesRegex(BoitierError, "mode inconnu"):
            developper("b", avec(modes={"radio": {"enc2": {"push": {"mode": "nav"}}},
                                        "pilote": {}}))
        with self.assertRaisesRegex(config.ConfigError, r"b\.boitier\.modes"):
            cockpit(avec(modes={"radio": {"enc2": {"tourne": "com1_mhz"}}}))

    def test_commandes_en_toutes_lettres(self):
        c = developper("b", dict(FORUM, modes={"radio": {"enc1": {
            "turn": ["laminar/B738/knob/up", "laminar/B738/knob/dn"],
            "push": ["sim/a/b", "com1_swap"]}}}))
        self.assertEqual(c["enc1_radio"]["command_up"], "laminar/B738/knob/up")
        self.assertNotIn("mode", c)                              # un seul mode
        self.assertEqual(c["enc1_appui_radio"]["inputs"][4],
                         ["sim/a/b", "sim/radios/com1_standy_flip"])


class TestAcceleration(unittest.TestCase):
    def test_d_office(self):
        c = developper("b", FORUM)
        self.assertTrue(c["enc2_pilote"]["accel"])               # cap : accéléré
        self.assertFalse(c["enc2_radio"]["accel"])               # fréquence : cran par cran
        c = developper("b", dict(FORUM, modes={"radio": {"enc2": {"turn": "com1_mhz",
                                                                  "accel": True}}}))
        self.assertTrue(c["enc2_radio"]["accel"])

    def test_crans_rapides(self):
        from pepit.logic.controls import Encoder
        e = Encoder("cap", [5, 6], command_up="h/up", command_down="h/dn", accel=True)
        e.sim_connected = True
        e.turn(1, 0.0)
        e.turn(1, 1.0)                                           # lent : 1
        e.turn(1, 1.1)                                           # 0,1 s : ×3
        e.turn(1, 1.15)                                          # 0,05 s : ×10
        self.assertEqual(len(e.take_sim_actions()), 1 + 1 + 3 + 10)
        f = Encoder("khz", [5, 6], command_up="f/up", command_down="f/dn")   # d'office : non
        f.sim_connected = True
        for t in (0.0, 0.05, 0.1):
            f.turn(1, t)
        self.assertEqual(len(f.take_sim_actions()), 3)


class TestMoteur(unittest.TestCase):
    def test_appui_change_de_mode(self):
        moteur = Engine(cockpit(), Concentrateur())
        c = moteur.cockpit.instruments["b"].controls
        etat, t = [0] * 72, 0.0
        moteur.feed("nano", etat, t, 1)
        for v in (1, 0):                                         # appui sur le poussoir d'enc2
            etat[7], t = v, t + 0.4
            moteur.feed("nano", etat, t, 1)
        self.assertEqual(c["boitier.mode"].value, "pilote")
        self.assertEqual([l.strip() for l in c["boitier.ecran"].rendre()], ["---"])


if __name__ == "__main__":
    unittest.main()
