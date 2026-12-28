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
        self.assertEqual([e.kind for e in poussoir][:3], [COMMANDE] * 3)   # commandes d'abord
        selecteur = self.cat.rechercher("landing", acceptables("selecteur"))
        self.assertEqual([e.name for e in selecteur], ["sim/cockpit2/switches/landing_lights_on"])
        encodeur = self.cat.rechercher("landing", acceptables("encodeur"))   # valeur ou commandes
        self.assertIn("sim/cockpit2/switches/landing_lights_on", [e.name for e in encodeur])
        self.assertIn(COMMANDE, [e.kind for e in encodeur])

    def test_bascule_remplacee_par_sa_paire(self):
        cat = Catalogue.construire(None, commandes=[
            {"name": "sim/flight_controls/park_brake_set"}, {"name": "sim/flight_controls/park_brake_release"},
            {"name": "sim/flight_controls/park_brake_toggle"}, {"name": "sim/lights/strobe_toggle"},
            {"name": "sim/lights/landing_lights_off"}, {"name": "sim/lights/landing_lights_on"}],
            datarefs=[{"name": "sim/cockpit2/switches/strobe_lights_on", "value_type": "int"},
                      {"name": "sim/cockpit2/controls/parking_brake_ratio", "value_type": "float"}])
        self.assertEqual(cat.paire("sim/flight_controls/park_brake_toggle"),
                         ("sim/flight_controls/park_brake_set", "sim/flight_controls/park_brake_release"))
        self.assertEqual(cat.paire("sim/lights/landing_lights_off"),
                         ("sim/lights/landing_lights_on", "sim/lights/landing_lights_off"))
        self.assertEqual(cat.paire("sim/lights/strobe_toggle"), (None, None))   # pas de paire
        self.assertEqual(cat.etat_de("sim/lights/strobe_toggle"), "sim/cockpit2/switches/strobe_lights_on")
        # sans paire : bascule et état
        nom, spec = assign.construire(Detection("interrupteur", [19]),
                                      Element(COMMANDE, "sim/lights/strobe_toggle"),
                                      {"etat": "sim/cockpit2/switches/strobe_lights_on"})
        self.assertEqual((spec["toggle_command"], spec["state_dataref"]),
                         ("sim/lights/strobe_toggle", "sim/cockpit2/switches/strobe_lights_on"))
        controls.make(nom, spec)

    def test_origine_et_ordre(self):
        cat = Catalogue.construire(None, commandes=[
            {"name": "sim/starters/engage_starter_1", "description": "Engage starter 1."},
            {"name": "thranda/electrical/StarterEngage", "description": "Starter."}],
            datarefs=[{"name": "thranda/electrical/StarterSel", "value_type": "int", "is_writable": True},
                      {"name": "sim/cockpit2/engine/actuators/starter", "value_type": "int",
                       "is_writable": True}])
        found = cat.rechercher("starter")
        self.assertEqual([e.name for e in found], [         # l'avion avant X-Plane, par sorte
            "thranda/electrical/StarterEngage", "sim/starters/engage_starter_1",
            "thranda/electrical/StarterSel", "sim/cockpit2/engine/actuators/starter"])
        self.assertEqual([e.origine for e in found[:2]], ["avion", "X-Plane"])
        seuls = cat.rechercher("starter", origines={"avion"})
        self.assertEqual({e.origine for e in seuls}, {"avion"})
        self.assertEqual(len(cat.rechercher("starter", limite=None)), 4)
        self.assertEqual(self.cat.rechercher("transpondeur")[0].origine, "Pepit")

    def test_nom_complet_colle(self):
        self.assertEqual(self.cat.exact(" sim/time/total_running_time_sec ").kind, DATAREF)
        self.assertEqual(self.cat.exact("sim/cockpit2/switches/landing_lights_on[0]").name,
                         "sim/cockpit2/switches/landing_lights_on")
        self.assertIsNone(self.cat.exact("landing"))
        self.assertIsNone(self.cat.exact("sim/inconnu"))

    def test_valeurs_du_reperage(self):
        # StarterSw du 146 : 1 au repos, 2 quand on clique
        seq = assign.valeurs_reperees(1, [2, 1])
        self.assertEqual(seq, [1, 2])
        self.assertEqual(assign.proposer_valeurs("interrupteur", seq),
                         {"valeur_on": 2, "valeur_off": 1})
        self.assertEqual(assign.proposer_valeurs("poussoir", []), {"valeur_on": 1, "valeur_off": 0})
        # StarterSel : positions prises dans l'ordre
        seq = assign.valeurs_reperees(1, [2, 3, 4, 3])
        self.assertEqual(assign.proposer_valeurs("selecteur", seq, 4), [1, 2, 3, 4])
        self.assertIsNone(assign.proposer_valeurs("selecteur", seq, 5))          # pas assez vu
        self.assertEqual(assign.valeurs_reperees(None, ["texte", True, 0.5]), [0.5])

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

    def test_poussoir_repete_tant_qu_on_appuie(self):
        nom, spec = assign.construire(Detection("poussoir", [18]),
                                      Element(COMMANDE, "sim/flight_controls/rudder_trim_right"),
                                      {"repeter": True})
        c = self.accepte(nom, spec)
        c.sim_connected = True
        etat = [0] * 32
        c.update(etat, 0.0)
        etat[18] = 1
        c.update(etat, 1.0)                                  # appui : une commande
        c.poll(1.0)
        envoyees = [a for a in c.take_sim_actions()]
        for t in (1.2, 1.45, 1.5, 1.6, 1.72):                # maintenu : répétée après 0,4 s
            c.poll(t)
            envoyees += c.take_sim_actions()
        self.assertEqual(len(envoyees), 4)
        etat[18] = 0
        c.update(etat, 1.75)                                 # relâché : plus rien
        c.poll(2.5)
        self.assertEqual(c.take_sim_actions(), [])

    def test_repetition_acceleree(self):
        from pepit.logic.sim_controls import cadence
        self.assertIsNone(cadence(0.1, 0.2))                 # pas encore
        self.assertEqual(cadence(0.1, 0.5), 0.1)
        self.assertEqual(cadence(0.1, 1.5), 0.05)            # 2× plus vite après 1 s
        self.assertEqual(cadence(0.1, 3.0), 0.02)            # 5× après 2,5 s
        self.assertEqual(cadence(0.1, 3.0, accelerer=False), 0.1)
        nom, spec = assign.construire(Detection("poussoir", [18]),
                                      Element(COMMANDE, "sim/flight_controls/rudder_trim_left"),
                                      {"repeter": True})
        c = self.accepte(nom, spec)
        c.sim_connected = True
        etat = [0] * 32
        c.update(etat, 0.0)
        etat[18] = 1
        c.update(etat, 0.0)
        def envois(debut, fin):                               # au rythme du moteur (20 ms)
            n, t = 0, debut
            while t < fin:
                c.poll(t)
                n += len(c.take_sim_actions())
                t += 0.02
            return n
        lent, rapide = envois(0.4, 0.9), envois(3.0, 3.5)
        self.assertGreater(rapide, 3 * lent)                 # nettement plus vite au bout de 3 s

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

    def test_rotatif_entre_deux_crans_rien_n_est_ecrit(self):
        spec = {"type": "selector", "positions": {"1": 25, "2": 24, "OFF": 23}, "default": "AUCUNE",
                "dataref": "thranda/electrical/StarterSel", "dataref_values": {"1": 0, "2": 1, "OFF": 2}}
        c = controls.make("demarrage", spec)
        c.sim_connected = True
        ecrits = []
        def etat(*actives, t):
            bits = [0] * 32
            for i in actives:
                bits[i] = 1
            c.update(bits, t)
            c.poll(t + 0.1)                      # après l'anti-rebond du groupe
            ecrits.extend(a[2] for a in c.take_sim_actions())
        etat(25, t=0.0)                          # position 1
        etat(t=1.0)                              # entre deux crans : rien
        etat(24, t=2.0)                          # position 2
        self.assertEqual(ecrits, [0.0, 1.0])

    def test_encodeur(self):
        nom, spec = assign.construire(Detection("encodeur", [6, 7]),
                                      Element(DATAREF, "sim/cockpit2/autopilot/heading_dial_deg_mag_pilot",
                                              writable=True, value_type="float"),
                                      {"min": 0, "max": 359, "boucle": True})
        self.assertEqual((spec["inputs"], spec["wrap"]), ([6, 7], True))
        self.accepte(nom, spec)

    def test_poussoir_sur_un_dataref(self):
        # ENGINES START du 146 : 2 tant qu'on appuie, 1 relâché
        nom, spec = assign.construire(Detection("poussoir", [27]),
                                      Element(DATAREF, "thranda/electrical/StartEngineSw",
                                              writable=True, value_type="float"),
                                      {"valeur_on": 2, "valeur_off": 1})
        self.assertEqual(spec["dataref_values"], {"APPUYE": 2, "RELACHE": 1})
        c = self.accepte(nom, spec)
        c.sim_connected = True
        ecrits = []
        for t, appui in ((0.0, 0), (1.0, 1), (2.0, 0)):
            bits = [0] * 32
            bits[27] = appui
            c.update(bits, t)
            c.poll(t + 0.1)
            ecrits += [a[2] for a in c.take_sim_actions()]
        self.assertEqual(ecrits, [1.0, 2.0, 1.0])

    def test_refus(self):
        with self.assertRaises(assign.AssignError):
            assign.construire(Detection("encodeur", [5, 6]), Element(COMMANDE, "sim/x"))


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
        self.assertEqual(assign.enregistrer(self.avion, cid, nom, spec), ("landing_lights", []))
        ck2 = config.load(self.avion)
        inst = ck2.instruments["assignations_io32"]
        self.assertEqual(inst.card, "io32")
        self.assertIn("landing_lights", inst.controls)
        self.assertIn(libre, assign.entrees_utilisees(ck2, "io32"))
        # même entrée, autre commande : l'ancienne est remplacée (sinon le profil serait refusé)
        _n, autre = assign.construire(Detection("poussoir", [libre]),
                                      Element(COMMANDE, "sim/lights/landing_lights_on"))
        self.assertEqual(assign.enregistrer(self.avion, cid, "landing_on", autre),
                         ("landing_on", ["landing_lights"]))
        config.load(self.avion)                                  # le profil se charge
        # supprimer
        self.assertEqual(assign.assignations(self.avion, [libre], cid),
                         [("assignations_io32", "landing_on")])
        self.assertTrue(assign.supprimer(self.avion, "assignations_io32", "landing_on"))
        self.assertNotIn("assignations_io32", config.load(self.avion).instruments)

    def test_avant_apres_sans_rien_ecrire(self):
        """L'aperçu de l'étape 3 : exactement ce qu'enregistrer() écrira, sans écrire."""
        chemin = os.path.join(self.avion, assign.FICHIER)
        _n, spec = assign.construire(Detection("poussoir", [30]),
                                     Element(COMMANDE, "sim/lights/landing_lights_toggle"))
        avant, apres, nom, remplacees = assign.avant_apres(self.avion, "io32", "phares", spec)
        self.assertIsNone(avant)                                  # pas encore de fichier
        self.assertEqual((nom, remplacees), ("phares", []))
        self.assertFalse(os.path.exists(chemin))
        assign.enregistrer(self.avion, "io32", "phares", spec)
        with open(chemin, encoding="utf-8") as f:
            self.assertEqual(f.read(), apres)
        # même entrée : la commande d'avant serait remplacée, le fichier ne bouge pas
        _n, autre = assign.construire(Detection("poussoir", [30]),
                                      Element(COMMANDE, "sim/lights/landing_lights_on"))
        avant2, apres2, nom2, remplacees2 = assign.avant_apres(self.avion, "io32", "on", autre)
        self.assertEqual((avant2, nom2, remplacees2), (apres, "on", ["phares"]))
        self.assertNotIn("phares", apres2)
        with open(chemin, encoding="utf-8") as f:
            self.assertEqual(f.read(), apres)

    def test_carte_cherchee_dans_tout_le_materiel(self):
        materiel = os.path.join(self.tmp, "materiel.yaml")
        # déclarée, mais utilisée par aucun instrument de l'avion : pas de doublon
        with open(materiel, "a", encoding="utf-8") as f:
            f.write("  rangee:\n    produit: Carte rangée\n")
        self.assertNotIn("rangee", config.load(self.avion).cards)
        self.assertEqual(assign.carte_du_materiel(materiel, "Carte rangée", "1-4.1.6"), "rangee")
        self.assertIsNone(assign.carte_du_materiel(materiel, "Inconnue", "1-1"))

    def test_ajouter_une_carte_a_materiel(self):
        materiel = os.path.join(self.tmp, "materiel.yaml")
        cid = assign.ajouter_carte(materiel, "IOCard-MCP", "1-9", {"mcp"})
        self.assertEqual(cid, "iocard_mcp")
        with open(materiel, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.assertEqual(data["cartes"][cid], {"produit": "IOCard-MCP", "port_usb": "1-9"})
        with open(materiel, encoding="utf-8") as f:
            self.assertIn("# Cartes physiques du cockpit", f.read())    # commentaires gardés


class TestListe(unittest.TestCase):
    def test_liste_d_une_carte(self):
        import os
        import tempfile
        from pepit.logic import assign
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "radio.yaml"), "w") as f:
                f.write("instruments:\n  radio:\n    carte: nano\n    commandes:\n"
                        "      ecran: {type: ecran_lcd, lignes: [x], valeurs: {a: sim/a/b}}\n"
                        "  autre:\n    carte: mcp\n    commandes:\n"
                        "      hdg: {type: encodeur, entrees: [1, 2]}\n")
            assign.enregistrer(d, "nano", "flip", {"type": "commands",
                                                   "inputs": {4: "sim/radios/com1_standy_flip"}})
            lignes = assign.liste(d, "nano")
            self.assertEqual([(l.nom, l.entrees, l.assistant) for l in lignes],
                             [("flip", [4], True), ("ecran", [], False)])
            self.assertEqual(lignes[0].resume, "sim/radios/com1_standy_flip")
            self.assertEqual(lignes[1].fichier, "radio.yaml")
            self.assertEqual(assign.liste(os.path.join(d, "absent"), "nano"), [])


class TestPlusieursCommandes(unittest.TestCase):
    """Deux commandes sur la même entrée, choisies l'une après l'autre dans l'assistant."""

    def test_interrupteur_deux_phares(self):
        nom, spec = assign.construire(
            Detection("interrupteur", [7]), Element(COMMANDE, "sim/lights/landing_02_light_on"),
            {"commande_on": "sim/lights/landing_02_light_on",
             "commande_off": "sim/lights/landing_02_light_off",
             "en_plus": [{"commande_on": "sim/lights/landing_01_light_on",
                          "commande_off": "sim/lights/landing_01_light_off"}]})
        self.assertEqual(spec["command_on"], ["sim/lights/landing_01_light_on",
                                              "sim/lights/landing_02_light_on"])
        self.assertEqual(spec["command_off"], ["sim/lights/landing_01_light_off",
                                               "sim/lights/landing_02_light_off"])
        sw = controls.make(nom, spec)                  # le cockpit l'accepte tel quel
        self.assertEqual(sw.command_on[0], "sim/lights/landing_01_light_on")

    def test_poussoir_et_encodeur(self):
        _n, spec = assign.construire(Detection("poussoir", [3]),
                                     Element(COMMANDE, "sim/systems/wipers2_up"),
                                     {"en_plus": [{"commande": "sim/systems/wipers_up"}]})
        self.assertEqual(spec["inputs"], {3: ["sim/systems/wipers_up", "sim/systems/wipers2_up"]})
        _n, spec = assign.construire(Detection("encodeur", [2, 3]),
                                     Element(COMMANDE, "b/up"),
                                     {"commande_plus": "b/up", "commande_moins": "b/dn",
                                      "en_plus": [{"commande_plus": "a/up",
                                                   "commande_moins": "a/dn"}]})
        self.assertEqual((spec["command_up"], spec["command_down"]),
                         (["a/up", "b/up"], ["a/dn", "b/dn"]))

    def test_bascule_tog_du_172(self):
        """X-Plane écrit aussi les bascules « _tog » (phares du C172) : la paire _on / _off
        est proposée, comme pour « _toggle »."""
        c = Catalogue.construire(None, [{"name": n, "description": ""} for n in (
            "sim/lights/landing_01_light_tog", "sim/lights/landing_01_light_on",
            "sim/lights/landing_01_light_off")], [])
        self.assertEqual(c.paire("sim/lights/landing_01_light_tog"),
                         ("sim/lights/landing_01_light_on", "sim/lights/landing_01_light_off"))

    def test_bascule_sans_suffixe(self):
        """monitor_audio_nav1 bascule ; sa paire monitor_audio_nav1_on / _off existe."""
        c = Catalogue.construire(None, [{"name": n, "description": ""} for n in (
            "sim/audio_panel/monitor_audio_nav1", "sim/audio_panel/monitor_audio_nav1_on",
            "sim/audio_panel/monitor_audio_nav1_off")], [])
        self.assertEqual(c.paire("sim/audio_panel/monitor_audio_nav1"),
                         ("sim/audio_panel/monitor_audio_nav1_on",
                          "sim/audio_panel/monitor_audio_nav1_off"))

    def test_interrupteurs_up_dn_de_thranda(self):
        """Le 146 de Thranda : SwitchUp49 met l'interrupteur 49 en haut, SwitchDn49 en bas.
        C'est la paire ON / OFF, quelle que soit celle cliquée ; pas d'état à deviner (le
        bonus cockpit2 seul donnait master_caution) ; deux interrupteurs s'enchaînent
        (CONT IGN A et B sur un seul interrupteur du cockpit)."""
        c = Catalogue.construire(None, [{"name": f"thranda/switches/Switch{s}{n}",
                                         "description": ""}
                                        for s in ("Up", "Dn") for n in (49, 50)],
                                 [{"name": "sim/cockpit2/annunciators/master_caution",
                                   "value_type": "int"}])
        paire = ("thranda/switches/SwitchUp49", "thranda/switches/SwitchDn49")
        self.assertEqual(c.paire("thranda/switches/SwitchUp49"), paire)
        self.assertEqual(c.paire("thranda/switches/SwitchDn49"), paire)
        self.assertIsNone(c.etat_de("thranda/switches/SwitchUp49"))
        _nom, spec = assign.construire(
            Detection("interrupteur", [3]), Element(COMMANDE, "thranda/switches/SwitchUp50"),
            {"commande_on": "thranda/switches/SwitchUp50",
             "commande_off": "thranda/switches/SwitchDn50",
             "en_plus": [{"commande_on": paire[0], "commande_off": paire[1]}]})
        self.assertEqual(spec["command_on"],
                         ["thranda/switches/SwitchUp49", "thranda/switches/SwitchUp50"])
        self.assertEqual(spec["command_off"],
                         ["thranda/switches/SwitchDn49", "thranda/switches/SwitchDn50"])

    def test_bascule_refusee(self):
        with self.assertRaises(assign.AssignError):
            assign.construire(Detection("interrupteur", [7]),
                              Element(COMMANDE, "sim/lights/beacon_lights_toggle"),
                              {"etat": "sim/cockpit/electrical/beacon_lights_on",
                               "en_plus": [{"commande_on": "x/on", "commande_off": "x/off"}]})


if __name__ == "__main__":
    unittest.main()
