"""Assistant « Assigner une commande » : repérage, conflits d'entrées et « Essayer »,
sortis de la fenêtre (0.7) et testés sans Qt."""

import unittest

from pepit.logic import assign, config, essai
from pepit.logic.reperage import Reperage
from tests.test_modes import profil


class TestReperage(unittest.TestCase):
    def test_calage_puis_ce_qui_bouge(self):
        r = Reperage(calage=1.5)
        self.assertFalse(r.valeurs({"a/temp": 20.0, "b/pompe": 0}, 0.0))   # références
        self.assertFalse(r.valeurs({"a/temp": 20.5}, 1.0))                # bouge seul : bruit
        self.assertEqual(r.bruit, {"a/temp"})
        self.assertFalse(r.calage_fini(1.0))
        self.assertTrue(r.calage_fini(1.6))
        self.assertFalse(r.calage_fini(1.7))                               # annoncé une fois
        self.assertFalse(r.valeurs({"a/temp": 21.0}, 2.0))                 # toujours écarté
        self.assertTrue(r.valeurs({"b/pompe": 1}, 2.1))
        self.assertTrue(r.valeurs({"b/pompe": 0}, 2.2))                    # revenu : a bougé
        self.assertEqual(r.bouges["b/pompe"], (0, 0))
        self.assertEqual(r.vus["b/pompe"], [1, 0])
        self.assertEqual(r.recents, ["b/pompe"])

    def test_commandes_et_ordre(self):
        r = Reperage()
        r.commandes([], 0)                                 # connexion : le calage part
        r.commandes(["sim/lights/beacon_lights_toggle"], 2)
        r.valeurs({"x": 0}, 0)
        r.valeurs({"x": 1}, 5)
        r.commandes(["sim/lights/beacon_lights_toggle"], 6)
        self.assertEqual(r.recents, [("cmd", "sim/lights/beacon_lights_toggle"), "x"])
        self.assertEqual(r.clics["sim/lights/beacon_lights_toggle"], 2)
        self.assertTrue(r.commande_cliquee("sim/lights/beacon_lights_toggle"))

    def test_commandes_que_l_avion_active_lui_meme(self):
        """Le 146 active pitch_sync et wing_leveler à chaque image : ni pendant le calage,
        ni en rafale, elles ne passent pour des clics."""
        r = Reperage()
        image = ["sim/autopilot/pitch_sync", "sim/autopilot/wing_leveler"]
        for k in range(8):                                 # 0 à 1,4 s : le calage
            r.commandes(image * 10, k * 0.2)
        self.assertEqual(r.recents, [])
        gardees = r.commandes(image * 10 + ["thranda/switches/SwitchUp50"], 2.0)
        self.assertEqual(gardees, ["thranda/switches/SwitchUp50"])
        self.assertEqual(r.recents, [("cmd", "thranda/switches/SwitchUp50")])
        # une commande qui se met à tourner après le calage (pilote automatique engagé)
        for k in range(6):
            r.commandes(["sim/autopilot/heading_sync"] * 10, 3.0 + k * 0.2)
        self.assertFalse(r.commande_cliquee("sim/autopilot/heading_sync"))
        self.assertNotIn("sim/autopilot/heading_sync", r.clics)
        # des clics, même rapides (une molette), restent des clics
        for k in range(10):
            r.commandes(["sim/autopilot/heading_up"], 5.0 + k * 0.1)
        self.assertEqual(r.clics["sim/autopilot/heading_up"], 10)
        # une nouvelle écoute : nouveau calage, le bruit connu reste du bruit
        r.ecoute_commandes()
        r.commandes([], 10.0)
        self.assertEqual(r.commandes(["sim/autopilot/pitch_sync"], 12.0), [])

    def test_nouvelle_ecoute_garde_ce_qui_a_bouge(self):
        r = Reperage()
        r.valeurs({"x": 0}, 0)
        r.valeurs({"x": 1}, 5)
        r.repartir()
        self.assertTrue(r.a_bouge("x"))
        self.assertFalse(r.valeurs({"x": 1}, 6))          # nouvelle référence
        r.oublier()                                        # nouvelle commande du cockpit
        self.assertEqual((r.recents, r.bouges, r.clics), ([], {}, {}))


class TestConflits(unittest.TestCase):
    """Le boîtier de test_modes : entrée 7 = changer de mode (pilote) ou « échange » (radio) ;
    plus un phare sur l'entrée 10, lu dans tous les modes."""

    def setUp(self):
        self.ck = config.parse(profil({"phare": {"type": "switch", "input": 10,
                                                  "command_on": "a/on", "command_off": "a/off"}}))

    def test_entree_prise_dans_certains_modes(self):
        self.assertEqual(assign.conflits(self.ck, "nano", [7], etape_commande=True), [])
        self.assertEqual(assign.conflits(self.ck, "nano", [7], "radio"),
                         [(7, "boitier.echange")])
        self.assertEqual(assign.conflits(self.ck, "nano", [7], "pilote"),
                         [(7, "boitier.mode")])
        self.assertEqual(len(assign.conflits(self.ck, "nano", [7])), 2)   # tous les modes

    def test_entree_prise_partout(self):
        self.assertEqual(assign.conflits(self.ck, "nano", [10], etape_commande=True),
                         [(10, "boitier.phare")])

    def test_entrees_prises(self):
        self.assertEqual(assign.entrees_prises(self.ck, "nano", [4, 10, 11]),
                         {4: "boitier.mode", 10: "boitier.phare"})


class TestEssai(unittest.TestCase):
    def test_commandes(self):
        actions, msg = essai.essayer({"type": "commands", "inputs": {3: ["a/x", "a/y"]}}, True)
        self.assertEqual(actions, [("cmd", "a/x"), ("cmd", "a/y")])
        self.assertEqual(msg, "Commandes envoyées : a/x, a/y")

    def test_interrupteur(self):
        spec = {"type": "switch", "command_on": "pompe/on", "command_off": "pompe/off"}
        self.assertEqual(essai.essayer(spec, False)[0], [("cmd", "pompe/off")])
        self.assertEqual(essai.essayer({"type": "switch"}, True),
                         ([], "Pas de commande pour cette position."))

    def test_selecteur_et_poussoir_a_valeur(self):
        spec = {"type": "selector", "dataref": "thranda/x",
                "dataref_values": {"ON": 2, "OFF": 1, "APPUYE": 2, "RELACHE": 1}}
        self.assertEqual(essai.essayer(spec, True),
                         ([("dref", "thranda/x", 2)], "Écrit : thranda/x = 2"))
        self.assertEqual(essai.position(spec, "RELACHE")[0], [("dref", "thranda/x", 1)])

    def test_repetition_comme_le_vrai_bouton(self):
        spec = {"type": "commands", "inputs": {17: "trim/left"}, "repeter": 0.1,
                "accelerer": False}
        r = essai.Repetition(spec, debut=0.0)
        self.assertEqual(r.prochaines(0.05), [])                  # délai avant répétition
        envois = [t / 100 for t in range(0, 300) if r.prochaines(t / 100)]
        self.assertTrue(envois)
        self.assertTrue(all(b - a >= 0.099 for a, b in zip(envois, envois[1:])))
        self.assertEqual(r.envois, 1 + len(envois))


if __name__ == "__main__":
    unittest.main()
