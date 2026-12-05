"""Suivi des commandes actionnées dans X-Plane (API web) : ce qui est écarté, l'ordre."""

import unittest

from pepit.sim import xplane_web


class TestCommandes(unittest.TestCase):
    def test_vue_ecartee(self):
        self.assertFalse(xplane_web.commande_utile("sim/general/right"))
        self.assertFalse(xplane_web.commande_utile("sim/view/forward_with_panel"))
        self.assertTrue(xplane_web.commande_utile("sim/autopilot/heading_up"))
        self.assertTrue(xplane_web.commande_utile("sim/operation/pause_toggle"))

    def test_poll_dans_l_ordre(self):
        c = xplane_web.XPlaneCommandes()
        c._actives = ["sim/a", "sim/b", "sim/a"]
        self.assertEqual(c.poll(), ["sim/a", "sim/b", "sim/a"])
        self.assertEqual(c.poll(), [])


if __name__ == "__main__":
    unittest.main()
