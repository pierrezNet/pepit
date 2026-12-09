"""Boîtier à modes (logic/boitier.py) : un raccourci d'écriture, rien de plus. Il doit
donner exactement le cockpit qu'on aurait écrit en forme détaillée, avec les noms du
dictionnaire, et eux seuls."""

import unittest

from pepit.logic import config
from pepit.logic.boitier import BoitierError, developper
from pepit.logic.engine import Engine

ENCODEURS = {"enc1": [2, 3, 4], "enc2": [5, 6, 7], "enc3": [8, 9, 10]}

BOITIER = {"type": "boitier", "encodeurs": ENCODEURS,
           "modes": {"radio": {"enc2": {"turn": "radio.com1.mhz", "push": {"mode": "pilote"}},
                               "enc3": {"turn": "radio.com1.khz", "push": "radio.com1.echange"}},
                     "pilote": {"enc1": {"turn": "pa.vitesse.molette"},
                                "enc2": {"turn": "pa.cap.molette"},
                                "enc3": {"turn": "pa.altitude.molette",
                                         "push": {"mode": "radio"}}}},
           "ecran": {"radio": ["{act:7.3f}"], "pilote": ["{cap:03.0f}"]},
           "valeurs": {"act": "radio.com1.active", "cap": "pa.cap"},
           "leds": {"radio": "A1", "pilote": "A2"}}

# le même boîtier, écrit à la main en forme détaillée
DETAILLE = {
    "mode": {"type": "modes", "modes": ["radio", "pilote"],
             "changer": {"radio": {7: "pilote"}, "pilote": {10: "radio"}},
             "leds": {"radio": "A1", "pilote": "A2"}},
    "mhz": {"type": "encoder", "mode": "radio", "inputs": [5, 6], "transitions": 4,
            "fonction": "radio.com1.mhz"},
    "khz": {"type": "encoder", "mode": "radio", "inputs": [8, 9], "transitions": 4,
            "fonction": "radio.com1.khz"},
    "echange": {"type": "commands", "mode": "radio", "inputs": {10: "radio.com1.echange"}},
    "vitesse": {"type": "encoder", "mode": "pilote", "inputs": [2, 3], "transitions": 4,
                "fonction": "pa.vitesse.molette"},
    "cap": {"type": "encoder", "mode": "pilote", "inputs": [5, 6], "transitions": 4,
            "fonction": "pa.cap.molette"},
    "altitude": {"type": "encoder", "mode": "pilote", "inputs": [8, 9], "transitions": 4,
                 "fonction": "pa.altitude.molette"},
    "ecran": {"type": "lcd_text", "lignes": {"radio": ["{act:7.3f}"], "pilote": ["{cap:03.0f}"]},
              "valeurs": {"act": "radio.com1.active", "cap": "pa.cap"}},
}

def cockpit(controls):
    return config.parse({"sim": {"type": "xplane"},
                         "cards": {"nano": {"product": "PEPIT-GENERIQUE"}},
                         "instruments": {"b": {"card": "nano", "controls": controls}}})


def empreinte(cp):
    """Ce que fait le cockpit, sans les noms des commandes : pour comparer deux écritures."""
    out = []
    for c in cp.instruments["b"].controls.values():
        if c.type == "modes":
            out.append(("modes", tuple(c.modes), repr(c.regles), repr(c.leds)))
        elif c.type == "encoder":
            out.append(("encoder", tuple(c.indexes), c.modes_actifs, c.commands, c.transitions,
                        tuple(map(tuple, c.accel))))
        elif c.type == "commands":
            out.append(("commands", c.modes_actifs, repr(c.commands)))
        elif c.type == "lcd_text":
            out.append(("lcd", repr(c.par_mode), repr(sorted(c.valeurs.items())),
                        repr(sorted(c.echelles.items()))))
    return sorted(out, key=repr)


class TestEquivalence(unittest.TestCase):
    def test_boitier_egal_forme_detaillee(self):
        self.assertEqual(empreinte(cockpit({"boitier": BOITIER})), empreinte(cockpit(DETAILLE)))

    def test_noms_courts_refuses(self):
        """Seuls les noms du dictionnaire : « com1_mhz » (ancien nom court) est refusé."""
        with self.assertRaisesRegex(config.ConfigError, "absente du dictionnaire"):
            cockpit({"boitier": dict(BOITIER, modes={"radio": {"enc2": {"turn": "com1_mhz"}}})})


class TestResolution(unittest.TestCase):
    def test_resolu(self):
        c = cockpit({"boitier": BOITIER}).instruments["b"].controls
        self.assertEqual(c["boitier.enc2_radio"].commands,
                         ("sim/radios/stby_com1_coarse_up_833", "sim/radios/stby_com1_coarse_down_833"))
        self.assertEqual(c["boitier.enc3_appui_radio"].commands, {10: "sim/radios/com1_standy_flip"})
        self.assertEqual(c["boitier.ecran"].valeurs["act"],
                         "sim/cockpit2/radios/actuators/com1_frequency_hz_833")
        self.assertEqual(c["boitier.ecran"].echelles, {"act": 0.001})    # du dictionnaire

    def test_acceleration_du_dictionnaire(self):
        c = cockpit({"boitier": BOITIER}).instruments["b"].controls
        self.assertTrue(c["boitier.enc2_pilote"].accel)                  # cap : accéléré
        self.assertFalse(c["boitier.enc2_radio"].accel)                  # fréquence : non
        sans = dict(BOITIER, modes={"pilote": {"enc2": {"turn": "pa.cap.molette",
                                                         "accel": False}}})
        c = cockpit({"boitier": sans}).instruments["b"].controls
        self.assertFalse(c["boitier.enc2_pilote"].accel)

    def test_commandes_en_toutes_lettres(self):
        c = developper("b", dict(BOITIER, modes={"radio": {"enc1": {
            "turn": ["laminar/B738/knob/up", "laminar/B738/knob/dn"],
            "push": ["sim/a/b", "radio.com1.echange"]}}}))
        self.assertEqual(c["enc1_radio"]["command_up"], "laminar/B738/knob/up")
        self.assertNotIn("mode", c)                              # un seul mode
        self.assertEqual(c["enc1_appui_radio"]["inputs"][4], ["sim/a/b", "radio.com1.echange"])

    def test_erreurs(self):
        def avec(**modif):
            return dict(BOITIER, **modif)
        with self.assertRaisesRegex(BoitierError, "encodeur inconnu"):
            developper("b", avec(modes={"radio": {"enc9": {"turn": "radio.com1.mhz"}},
                                        "pilote": {"enc2": {"push": {"mode": "radio"}}}}))
        with self.assertRaisesRegex(BoitierError, "molette du dictionnaire"):
            developper("b", avec(modes={"radio": {"enc2": {"turn": 12}}}))
        with self.assertRaisesRegex(BoitierError, "mode inconnu"):
            developper("b", avec(modes={"radio": {"enc2": {"push": {"mode": "nav"}}},
                                        "pilote": {}}))
        with self.assertRaisesRegex(config.ConfigError, "absente du dictionnaire.*pa.cap.molette"):
            cockpit({"boitier": avec(modes={"radio": {"enc2": {"turn": "pa.cap.molete"}}})})


class Concentrateur:
    def refresh(self):
        return []

    def close(self):
        pass


class TestMoteur(unittest.TestCase):
    def test_appui_change_de_mode(self):
        moteur = Engine(cockpit({"boitier": BOITIER}), Concentrateur())
        c = moteur.cockpit.instruments["b"].controls
        etat, t = [0] * 72, 0.0
        moteur.feed("nano", etat, t, 1)
        for v in (1, 0):                                         # appui sur le poussoir d'enc2
            etat[7], t = v, t + 0.4
            moteur.feed("nano", etat, t, 1)
        self.assertEqual(c["boitier.mode"].value, "pilote")
        self.assertEqual([l.strip() for l in c["boitier.ecran"].rendre()], ["---"])

    def test_acceleration_de_bout_en_bout(self):
        """Un KY-040 (4 changements par cran) tourné vite, passé par le moteur : le cap
        accélère (×3, puis ×10)."""
        moteur = Engine(cockpit({"boitier": BOITIER}), Concentrateur())
        c = moteur.cockpit.instruments["b"].controls
        etat, t = [0] * 72, 0.0
        moteur.feed("nano", etat, t, 1)
        for v in (1, 0):                                         # mode pilote
            etat[7], t = v, t + 0.4
            moteur.feed("nano", etat, t, 1)
        cap = c["boitier.enc2_pilote"]
        cap.sim_connected = True

        def crans(n, ecart):
            nonlocal t
            t += 2
            for _ in range(n):
                for a, b in ((1, 0), (1, 1), (0, 1), (0, 0)):
                    etat[5], etat[6], t = a, b, t + ecart / 4
                    moteur.feed("nano", etat, t, 1)
            return [a for a in cap.take_sim_actions() if a == ("cmd", "sim/autopilot/heading_up")]
        self.assertEqual(len(crans(4, 0.5)), 4)                  # lent : un cran, une commande
        self.assertEqual(len(crans(4, 0.1)), 1 + 3 * 3)
        self.assertEqual(len(crans(4, 0.04)), 1 + 3 * 10)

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


if __name__ == "__main__":
    unittest.main()
