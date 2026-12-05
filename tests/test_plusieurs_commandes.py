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


if __name__ == "__main__":
    unittest.main()
