"""Plusieurs commandes X-Plane pour une même position (essuie-glaces ou phares gauche et
droit du RJ sur un seul interrupteur)."""

import unittest

from pepit.logic import config


def cockpit(controls):
    return config.parse({"cards": {"io": {"product": "PEPIT-GENERIQUE"}},
                         "instruments": {"i": {"card": "io", "controls": controls}}})


def etat(**actives):
    bits = [0] * 40
    for i, v in actives.items():
        bits[int(i[1:])] = v
    return bits


class TestListes(unittest.TestCase):
    def test_interrupteur(self):
        c = cockpit({"phares": {"type": "switch", "input": 5, "delay": 0,
                                "command_on": ["sim/lights/landing_01_light_on",
                                               "sim/lights/landing_02_light_on"],
                                "command_off": ["sim/lights/landing_01_light_off",
                                                "sim/lights/landing_02_light_off"]}})
        sw = c.instruments["i"].controls["phares"]
        sw.sim_connected = True
        sw.update(etat(e5=1), 0.0)
        sw.poll(0.1)
        self.assertEqual(sw.take_sim_actions(), [("cmd", "sim/lights/landing_01_light_on"),
                                                 ("cmd", "sim/lights/landing_02_light_on")])
        sw.update(etat(e5=0), 1.0)
        sw.poll(1.1)
        self.assertEqual(sw.take_sim_actions(), [("cmd", "sim/lights/landing_01_light_off"),
                                                 ("cmd", "sim/lights/landing_02_light_off")])

    def test_poussoir(self):
        c = cockpit({"essuie": {"type": "commands",
                                "inputs": {3: ["sim/systems/wipers_up", "sim/systems/wipers2_up"],
                                           4: "sim/systems/wipers_dn"}}})
        p = c.instruments["i"].controls["essuie"]
        p.sim_connected = True
        p.update(etat(), 0.0)
        p.update(etat(e3=1), 1.0)
        self.assertEqual(p.poll(1.0), "wipers_up + wipers2_up")
        self.assertEqual(p.take_sim_actions(), [("cmd", "sim/systems/wipers_up"),
                                                ("cmd", "sim/systems/wipers2_up")])


class TestAffichage(unittest.TestCase):
    def test_page_simulateur(self):
        """Un poussoir à deux commandes s'affiche (le profil se chargeait à moitié)."""
        from pepit.panel.outils import readable
        self.assertEqual(readable(["sim/audio_panel/monitor_audio_nav1",
                                   "sim/audio_panel/monitor_audio_dme"]),
                         "MONITOR AUDIO NAV1 + MONITOR AUDIO DME")
        c = cockpit({"enc": {"type": "encoder", "inputs": [1, 2],
                             "command_up": ["a/up", "b/up"], "command_down": ["a/dn", "b/dn"]}})
        self.assertIn("up + up", c.instruments["i"].controls["enc"].describe())

    def test_noms_courts_distincts(self):
        from pepit.logic import sommaire
        c = config.parse({"cards": {"d1": {"product": "PEPIT-GENERIQUE"},
                                    "tq": {"product": "TCA Q-Eng 1&2"}},
                          "instruments": {
                              "a": {"label": "Assignations (d1)", "card": "d1", "controls": {}},
                              "b": {"label": "Assignations (tq)", "card": "tq", "controls": {}},
                              "r": {"label": "Radio COM1 (écran)", "card": "d1", "controls": {}}}})
        noms = sorted(l.nom for l in sommaire.lignes(c, {}))
        self.assertEqual(noms, ["Assignations (d1)", "Assignations (tq)", "Radio COM1"])


if __name__ == "__main__":
    unittest.main()
