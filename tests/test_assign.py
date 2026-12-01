"""Assistant « Assigner » : reconnaître la commande actionnée, chercher la cible, écrire un
YAML que Pepit accepte tel quel."""

import os
import shutil
import tempfile
import unittest

import yaml

from pepit.logic import assign, config, controls
from pepit.logic.catalogue import COMMANDE, DATAREF, FONCTION, Catalogue, Element, acceptables
from pepit.logic.learn import Detection, Learner

REPOS = [0] * 72


def geste(*evenements, repos=REPOS):
    """(t, entrée, valeur) → commande reconnue."""
    l = Learner(repos)
    for t, i, v in evenements:
        l.feed(i, v, t)
    return l.result()


class TestReconnaissance(unittest.TestCase):
    def test_interrupteur_reste_bascule(self):
        d = geste((0.0, 12, 1))
        self.assertEqual((d.kind, d.inputs, d.active_level), ("interrupteur", [12], 1))

    def test_poussoir_revient_vite(self):
        self.assertEqual(geste((0.0, 5, 1), (0.2, 5, 0)).kind, "poussoir")

    def test_bascule_aller_retour_lent(self):
        d = geste((0.0, 5, 1), (2.5, 5, 0))
        self.assertEqual(d.kind, "interrupteur")
        self.assertTrue(d.message)

    def test_encodeur_dans_le_sens_horaire(self):
        crans = [(0.00, 6, 1), (0.02, 7, 1), (0.05, 6, 0), (0.07, 7, 0), (0.10, 6, 1), (0.12, 7, 1)]
        d = geste(*crans)
        self.assertEqual((d.kind, d.inputs), ("encodeur", [6, 7]))

    def test_selecteur_tourne_position_par_position(self):
        # chaque position s'enclenche un instant avant que la précédente ne lâche
        d = geste((0.0, 20, 1), (1.0, 21, 1), (1.05, 20, 0), (2.0, 22, 1), (2.03, 21, 0))
        self.assertEqual((d.kind, d.positions), ("selecteur", [20, 21, 22]))
        self.assertEqual(d.message, "")

    def test_repos_a_un_entree_actionnee_a_zero(self):
        repos = list(REPOS)
        repos[3] = 1                              # carte active à 0, ou interrupteur levé
        d = geste((0.0, 3, 0), repos=repos)
        self.assertEqual((d.kind, d.active_level), ("interrupteur", 0))

    def test_rien_fait(self):
        self.assertIsNone(Learner(REPOS).result())


class TestCatalogue(unittest.TestCase):
    def setUp(self):
        dico = config.load("config/avions/b738-laminar").dictionary
        self.cat = Catalogue.construire(
            dico,
            commandes=[{"name": "sim/lights/landing_lights_on", "description": "Landing lights on."},
                       {"name": "sim/lights/landing_lights_off", "description": "Landing lights off."},
                       {"name": "sim/lights/landing_lights_toggle", "description": "Landing lights toggle."}],
            datarefs=[{"name": "sim/cockpit2/switches/landing_lights_on", "value_type": "int",
                       "is_writable": True},
                      {"name": "sim/time/total_running_time_sec", "value_type": "float",
                       "is_writable": False}])

    def test_fonctions_d_abord_puis_commandes_puis_datarefs(self):
        found = self.cat.rechercher("landing lights")
        self.assertEqual([e.kind for e in found][:1], [COMMANDE])
        self.assertIn(DATAREF, [e.kind for e in found])
        self.assertEqual(self.cat.rechercher("transpondeur")[0].kind, FONCTION)
        self.assertEqual(self.cat.rechercher("TRANSPONDEUR code")[0].name, "transpondeur.code")

    def test_filtre_selon_la_commande_du_cockpit(self):
        poussoir = self.cat.rechercher("landing", acceptables("poussoir"))
        self.assertTrue(poussoir and all(e.kind == COMMANDE for e in poussoir))
        encodeur = self.cat.rechercher("landing", acceptables("encodeur"))
        self.assertEqual([e.name for e in encodeur], ["sim/cockpit2/switches/landing_lights_on"])

    def test_commande_opposee(self):
        self.assertEqual(self.cat.oppose("sim/lights/landing_lights_on"),
                         "sim/lights/landing_lights_off")
        self.assertIsNone(self.cat.oppose("sim/lights/landing_lights_toggle"))


class TestYaml(unittest.TestCase):
    """Chaque YAML produit est accepté par Pepit (dictionnaire résolu compris)."""

    def setUp(self):
        self.dico = config.load("config/avions/b738-laminar").dictionary

    def accepte(self, nom, spec):
        return controls.make(nom, self.dico.resolve(spec, nom))

    def test_poussoir(self):
        nom, spec = assign.construire(Detection("poussoir", [5]),
                                      Element(COMMANDE, "sim/lights/landing_lights_toggle"))
        self.assertEqual(spec, {"type": "commands", "inputs": {5: "sim/lights/landing_lights_toggle"}})
        self.assertEqual(nom, "landing_lights")
        self.accepte(nom, spec)

    def test_interrupteur_deux_commandes(self):
        nom, spec = assign.construire(Detection("interrupteur", [12]),
                                      Element(COMMANDE, "sim/lights/landing_lights_on"),
                                      {"commande_off": "sim/lights/landing_lights_off"})
        self.assertEqual(spec["command_off"], "sim/lights/landing_lights_off")
        self.accepte(nom, spec)

    def test_interrupteur_inverse_selon_la_polarite(self):
        _n, spec = assign.construire(Detection("interrupteur", [3], active_level=0),
                                     Element(COMMANDE, "sim/lights/beacon_lights_on"),
                                     card_active_level=1)
        self.assertTrue(spec["invert"])

    def test_interrupteur_fonction_du_dictionnaire(self):
        e = next(x for x in Catalogue.construire(self.dico).elements if x.name == "fd.gauche")
        nom, spec = assign.construire(Detection("interrupteur", [15]), e)
        self.assertEqual(spec, {"type": "switch", "input": 15, "fonction": "fd.gauche"})
        self.accepte(nom, spec)

    def test_interrupteur_sur_un_dataref(self):
        nom, spec = assign.construire(Detection("interrupteur", [9]),
                                      Element(DATAREF, "sim/cockpit2/switches/landing_lights_on",
                                              writable=True, value_type="int"))
        self.assertEqual(spec["dataref_values"], {"ON": 1, "OFF": 0})
        self.accepte(nom, spec)

    def test_selecteur(self):
        nom, spec = assign.construire(
            Detection("selecteur", [20, 21, 22], positions=[20, 21, 22]),
            Element(DATAREF, "sim/cockpit2/radios/actuators/transponder_mode", writable=True,
                    value_type="int"),
            {"libelles": ["STBY", "ON", "ALT"], "defaut": "OFF",
             "valeurs": {"OFF": 0, "STBY": 1, "ON": 2, "ALT": 3}})
        self.assertEqual(spec["positions"], {"STBY": 20, "ON": 21, "ALT": 22})
        self.accepte(nom, spec)

    def test_encodeur(self):
        nom, spec = assign.construire(Detection("encodeur", [6, 7]),
                                      Element(DATAREF, "sim/cockpit2/autopilot/heading_dial_deg_mag_pilot",
                                              writable=True, value_type="float"),
                                      {"min": 0, "max": 359, "boucle": True})
        self.assertEqual((spec["inputs"], spec["wrap"]), ([6, 7], True))
        self.accepte(nom, spec)

    def test_refus(self):
        with self.assertRaises(assign.AssignError):
            assign.construire(Detection("poussoir", [5]),
                              Element(DATAREF, "sim/x", writable=True, value_type="int"))


class TestFichiers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.avion = os.path.join(self.tmp, "avion")
        shutil.copytree("config/avions/b738-laminar", self.avion)
        shutil.copy("config/materiel.yaml", self.tmp)        # cherché au-dessus du profil

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_enregistrer_puis_charger_le_profil(self):
        ck = config.load(self.avion)
        cid = assign.carte_du_profil(ck, "USB32I04AD", "1-14")
        self.assertEqual(cid, "io32")
        libre = next(i for i in range(32) if i not in assign.entrees_utilisees(ck, cid))
        nom, spec = assign.construire(Detection("poussoir", [libre]),
                                      Element(COMMANDE, "sim/lights/landing_lights_toggle"))
        self.assertEqual(assign.enregistrer(self.avion, cid, nom, spec), "landing_lights")
        ck2 = config.load(self.avion)
        inst = ck2.instruments["assignations_io32"]
        self.assertEqual(inst.card, "io32")
        self.assertIn("landing_lights", inst.controls)
        self.assertIn(libre, assign.entrees_utilisees(ck2, "io32"))
        # même nom, autre chose : un suffixe
        _n, autre = assign.construire(Detection("poussoir", [libre]),
                                      Element(COMMANDE, "sim/lights/landing_lights_on"))
        self.assertEqual(assign.enregistrer(self.avion, cid, "landing_lights", autre), "landing_lights_2")

    def test_ajouter_une_carte_a_materiel(self):
        materiel = os.path.join(self.tmp, "materiel.yaml")
        cid = assign.ajouter_carte(materiel, "IOCard-MCP", "1-9", {"mcp"})
        self.assertEqual(cid, "iocard_mcp")
        with open(materiel, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.assertEqual(data["cards"][cid], {"product": "IOCard-MCP", "usb_port": "1-9"})
        with open(materiel, encoding="utf-8") as f:
            self.assertIn("# Cartes physiques du cockpit", f.read())    # commentaires gardés


if __name__ == "__main__":
    unittest.main()
