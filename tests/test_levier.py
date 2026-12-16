"""Levier à crans : le levier des volets de la TCA sur celui du BAe 146 (sans matériel)."""

import unittest

from pepit.logic import config
from pepit.logic.engine import Engine
from pepit.logic.lever import MAX_TRIES, LeverAxis

REQ = "sim/cockpit2/controls/flap_handle_request_ratio"
CRANS = {"0°": [0.0, 0], "18°": [0.257, 0.25], "24°": [0.493, 0.5],
         "30°": [0.744, 0.75], "33°": [1.0, 1]}


def levier():
    v = LeverAxis("volets", axis=2, dataref=REQ, crans=CRANS)
    v.sim_connected = True
    return v


class TestCrans(unittest.TestCase):
    def test_le_cran_le_plus_proche_avec_hysteresis(self):
        v = levier()
        self.assertEqual(v.choisir(0.0), 0)
        self.assertEqual(v.choisir(0.26), 1)
        self.assertEqual(v.choisir(0.98), 4)
        # entre 18° et 24° (mi-distance 0,375) : on garde le cran actuel près de la limite
        self.assertEqual(v.choisir(0.39, actuel=1), 1)
        self.assertEqual(v.choisir(0.41, actuel=1), 2)
        self.assertEqual(v.choisir(0.36, actuel=2), 2)
        self.assertEqual(v.choisir(0.34, actuel=2), 1)
        self.assertEqual(v.choisir(0.9, actuel=1), 4)           # saut de plusieurs crans

    def test_ecrit_le_cran_une_fois_par_changement(self):
        v = levier()
        v.on_axis(2, 0.256, 1.0)
        self.assertEqual(v.take_sim_actions(), [("dref", REQ, 0.25)])
        self.assertEqual(v.value, "18°")
        v.on_axis(2, 0.27, 1.1)                                 # même cran : rien
        v.on_axis(0, 0.9, 1.2)                                  # autre axe : ignoré
        self.assertEqual(v.take_sim_actions(), [])
        v.on_axis(2, 0.49, 1.3)
        self.assertEqual(v.take_sim_actions(), [("dref", REQ, 0.5)])

    def test_sans_x_plane_rien_n_est_ecrit_puis_tout_a_la_connexion(self):
        v = levier()
        v.sim_connected = False
        v.on_axis(2, 0.257, 1.0)
        self.assertEqual(v.take_sim_actions(), [])
        self.assertIn("18°", v.summary())
        v.sim_connected = True
        v.sim_sync()
        self.assertEqual(v.take_sim_actions(), [("dref", REQ, 0.25)])

    def test_reecrit_si_x_plane_n_a_pas_le_cran_puis_abandonne(self):
        v = levier()
        v.on_axis(2, 0.257, 1.0)                    # 18° sur la TCA
        v.take_sim_actions()
        v.on_sim(REQ, 0.5, 1.1)                     # l'avion se recharge sur 24°
        v.poll(1.5)                                 # trop tôt après l'écriture : on attend
        self.assertEqual(v.take_sim_actions(), [])
        t = 2.0
        for _ in range(MAX_TRIES):
            v.poll(t)
            self.assertEqual(v.take_sim_actions(), [("dref", REQ, 0.25)])
            t += 1.0
        v.poll(t + 5)                               # X-Plane n'en veut pas : on laisse faire
        self.assertEqual(v.take_sim_actions(), [])
        self.assertIn("encore affecté", v.affichage()[1])
        v.on_sim(REQ, 0.25, t + 6)                  # enfin le bon cran
        v.poll(t + 6)
        self.assertTrue(v.aligne())
        self.assertIn("même cran", v.affichage()[1])

    def test_reglages_incoherents(self):
        with self.assertRaises(ValueError):
            LeverAxis("v", axis=2, dataref=REQ, crans={"0": [0, 0]})
        with self.assertRaises(ValueError):
            LeverAxis("v", axis=2, dataref=REQ, crans={"0": [0, 0], "1": 0.5})
        with self.assertRaises(ValueError):
            LeverAxis("v", axis=2, dataref=REQ, crans={"0": [0, 0], "1": [0, 1]})
        with self.assertRaises(ValueError):
            LeverAxis("v", axis=2, dataref="", crans=CRANS)


class TestProfil(unittest.TestCase):
    def test_bae146_volets_suivent_la_tca_et_le_bouton_realigner(self):
        eng = Engine(config.load("config/avions/bae146-jf"))
        self.assertFalse(eng.realigner())                       # X-Plane absent
        eng.axis("tq", 2, 0.257, 0.5)                           # TCA sur 18° avant X-Plane
        eng.poll(0.5)
        actions = eng.sim_step({}, True, 1.0)                   # X-Plane arrive
        self.assertIn(("dref", REQ, 0.25), actions)
        eng.axis("tq", 2, 1.0, 2.0)                             # 33°
        eng.poll(2.0)
        self.assertIn(("dref", REQ, 1.0), eng.sim_step({}, True, 2.0))
        self.assertTrue(eng.realigner())
        self.assertIn(("dref", REQ, 1.0), eng.sim_step({}, True, 3.0))


if __name__ == "__main__":
    unittest.main()
