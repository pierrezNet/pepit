"""Modes d'une carte (logic/modes.py) : un boîtier radio / pilote automatique, comme une
Octavi — la demande du forum (3 encodeurs à poussoir sur un Nano)."""

import unittest

from pepit.logic import config
from pepit.logic.engine import Engine

GRAY = [(0, 0), (1, 0), (1, 1), (0, 1)]


class Concentrateur:
    def refresh(self):
        return []

    def close(self):
        pass


def profil(extra=None):
    """Encodeur 2 (entrées 5, 6 ; poussoir 4), encodeur 3 (8, 9 ; poussoir 7)."""
    controls = {
        "mode": {"type": "modes", "modes": ["radio", "pilote"],
                 "changer": {"radio": {4: "pilote"}, "pilote": {7: "radio"}},
                 "leds": {"radio": "D11", "pilote": "D12"}},
        "mhz": {"type": "encoder", "inputs": [5, 6], "mode": "radio",
                "command_up": "sim/radios/stby_com1_coarse_up_833",
                "command_down": "sim/radios/stby_com1_coarse_down_833"},
        "cap": {"type": "encoder", "inputs": [5, 6], "mode": "pilote",
                "command_up": "sim/autopilot/heading_up",
                "command_down": "sim/autopilot/heading_down"},
        "echange": {"type": "commands", "mode": "radio",
                    "inputs": {7: "sim/radios/com1_standy_flip"}},
        "ecran": {"type": "lcd_text",
                  "lignes": {"radio": ["RADIO"], "pilote": ["PILOTE", "CAP"]}},
    }
    controls.update(extra or {})
    return {"cards": {"nano": {"product": "PEPIT-GENERIQUE"}},
            "instruments": {"boitier": {"card": "nano", "controls": controls}}}


class TestModes(unittest.TestCase):
    def setUp(self):
        self.moteur = Engine(config.parse(profil()), Concentrateur())
        self.c = self.moteur.cockpit.instruments["boitier"].controls
        for c in self.c.values():
            c.sim_connected = True
        self.t, self.etat = 0.0, [0] * 72
        self._envoyer()

    def _envoyer(self, **bits):
        for k, v in bits.items():
            self.etat[int(k[1:])] = v
        self.t += 0.05
        self.moteur.feed("nano", list(self.etat), self.t, 1)

    def _cran(self, a=5, b=6):
        for x, y in GRAY[1:] + [GRAY[0]]:
            self._envoyer(**{f"e{a}": x, f"e{b}": y})

    def _appui(self, i):
        self._envoyer(**{f"e{i}": 1})
        self.t += 0.4
        self._envoyer(**{f"e{i}": 0})
        self.t += 0.4

    def _actions(self):
        return [a for c in self.c.values() for a in c.take_sim_actions()]

    def test_meme_encodeur_selon_le_mode(self):
        self.c["mhz"].transitions = self.c["cap"].transitions = 4
        self._cran()
        self.assertEqual(self._actions(), [("cmd", "sim/radios/stby_com1_coarse_up_833")])
        self._appui(4)                                       # radio → pilote
        self.assertEqual(self.c["mode"].value, "pilote")
        self._cran()
        self.assertEqual(self._actions(), [("cmd", "sim/autopilot/heading_up")])

    def test_reveil_sans_saut(self):
        """Un encodeur tourné dans un autre mode ne fait rien au retour dans le sien."""
        self.c["mhz"].transitions = self.c["cap"].transitions = 4
        self._appui(4)                                       # pilote
        self._envoyer(e5=1, e6=0)                            # un quart de cran en pilote
        self._actions()
        self._appui(7)                                       # retour radio
        self.assertEqual(self.c["mode"].value, "radio")
        self._envoyer(e5=1, e6=0)                            # rien n'a bougé : pas de cran
        self.assertEqual(self._actions(), [])

    def test_l_appui_qui_change_de_mode_n_agit_pas_en_plus(self):
        """En pilote, l'entrée 7 ramène en radio ; en radio, elle échange les fréquences :
        l'appui qui ramène en radio ne doit pas échanger aussi."""
        self._appui(4)
        self._appui(7)
        self.assertEqual(self.c["mode"].value, "radio")
        self.assertNotIn(("cmd", "sim/radios/com1_standy_flip"), self._actions())
        self._appui(7)                                       # en radio : l'échange
        self.assertIn(("cmd", "sim/radios/com1_standy_flip"), self._actions())

    def test_leds_et_ecran(self):
        from pepit.hw.cards import PEPIT_NANO
        from pepit.hw.hidraw import HidInfo
        self.moteur.cards["nano"] = type("C", (), {
            "nano": {"carte": "nano"}, "type": PEPIT_NANO,
            "info": HidInfo("/dev/ttyUSB0", "Pepit Nano", "PEPIT-GENERIQUE", "Pepit", "1-3",
                            "1a86:7523")})()
        self.moteur.resend_all("nano")
        self.moteur.poll(self.t)
        trames = list(self.moteur._pending["nano"].values())
        self.assertIn(b"O 11 1\n", trames)
        self.assertIn(b"O 12 0\n", trames)
        self.assertEqual(self.c["ecran"].texte[0].strip(), "RADIO")
        self._appui(4)
        self.moteur.poll(self.t)
        trames = list(self.moteur._pending["nano"].values())
        self.assertIn(b"O 12 1\n", trames)
        self.assertEqual([l.strip() for l in self.c["ecran"].texte], ["PILOTE", "CAP"])
        self._appui(7)
        self.moteur.poll(self.t)
        self.assertEqual([l.strip() for l in self.c["ecran"].texte], ["RADIO", ""])   # effacée

    def test_suivant(self):
        c = config.parse(profil({"mode": {"type": "modes", "modes": ["a", "b", "c"],
                                          "changer": {4: "suivant"}},
                                 "mhz": {"type": "commands", "inputs": {1: "x/y"}},
                                 "cap": {"type": "commands", "inputs": {2: "x/z"}},
                                 "echange": {"type": "commands", "inputs": {3: "x/w"}},
                                 "ecran": {"type": "lcd_text", "lignes": ["x"]}}))
        m = c.instruments["boitier"].controls["mode"]
        for attendu in ("b", "c", "a"):
            m.aller("suivant")
            self.assertEqual(m.value, attendu)


class TestConfig(unittest.TestCase):
    def test_meme_entree_dans_deux_modes(self):
        config.parse(profil())                               # 5, 6 en radio et en pilote

    def test_meme_entree_dans_le_meme_mode(self):
        with self.assertRaisesRegex(config.ConfigError, "entrée 5 déjà utilisée.*radio"):
            config.parse(profil({"cap": {"type": "encoder", "inputs": [5, 6], "mode": "radio",
                                         "command_up": "a/up", "command_down": "a/dn"}}))

    def test_entree_du_changement_de_mode(self):
        """L'entrée 4 change de mode en radio : libre en pilote, prise en radio."""
        config.parse(profil({"ap": {"type": "commands", "mode": "pilote",
                                    "inputs": {4: "sim/autopilot/servos_toggle"}}}))
        with self.assertRaisesRegex(config.ConfigError, "entrée 4"):
            config.parse(profil({"ap": {"type": "commands", "mode": "radio",
                                        "inputs": {4: "sim/autopilot/servos_toggle"}}}))

    def test_mode_inconnu_et_sans_modes(self):
        with self.assertRaisesRegex(config.ConfigError, "mode inconnu nav"):
            config.parse(profil({"cap": {"type": "encoder", "inputs": [5, 6], "mode": "nav",
                                         "command_up": "a/up", "command_down": "a/dn"}}))
        sans = profil()
        del sans["instruments"]["boitier"]["controls"]["mode"]
        with self.assertRaisesRegex(config.ConfigError, "type: modes"):
            config.parse(sans)


class TestAssistant(unittest.TestCase):
    def test_remplacement_dans_le_meme_mode_seulement(self):
        import tempfile
        from pepit.logic import assign
        with tempfile.TemporaryDirectory() as d:
            assign.enregistrer(d, "nano", "flip", {"type": "commands", "mode": "radio",
                                                   "inputs": {7: "sim/radios/com1_standy_flip"}})
            _n, remplacees = assign.enregistrer(d, "nano", "ap", {
                "type": "commands", "mode": "pilote", "inputs": {7: "sim/autopilot/servos_toggle"}})
            self.assertEqual(remplacees, [])                     # autre mode : les deux restent
            _n, remplacees = assign.enregistrer(d, "nano", "flip2", {
                "type": "commands", "mode": "radio", "inputs": {7: "sim/radios/nav1_standy_flip"}})
            self.assertEqual(remplacees, ["flip"])               # même mode : remplacée
            self.assertEqual(sorted((l.nom, l.mode) for l in assign.liste(d, "nano")),
                             [("ap", "pilote"), ("flip2", "radio")])


if __name__ == "__main__":
    unittest.main()
