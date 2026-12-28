"""Manette USB générique : un joystick que Pepit ne connaît pas par son nom (Thrustmaster
MFD…) devient une carte « JOYSTICK », reconnue par sa puce USB, aux boutons assignables."""

import os
import tempfile
import unittest

import yaml

from pepit.hw import evdev
from pepit.hw.cards import JOYSTICK, TCA_QENG, classify
from pepit.hw.hidraw import HidInfo
from pepit.hw.manager import _joystick
from pepit.logic import assign
from pepit.logic.config import CardSpec

# bits « key » de sysfs, mot de poids fort d'abord
MFD = "ffffffff00000000 0 0 0 0"         # BTN_JOYSTICK… (0x120-0x13f) : 32 boutons
CLAVIER = "fffffffffffffffe"             # touches 1 à 63 : un clavier
MFD_2 = HidInfo("/dev/hidraw7", "Thrustmaster F16 MFD 2", "F16 MFD 2", "Thrustmaster",
                "1-3.2", "044f:b352")


class TestEstJoystick(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sysfs = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def peripherique(self, hidraw, cles="", js=False):
        entree = os.path.join(self.sysfs, hidraw, "device", "input", "input12")
        os.makedirs(os.path.join(entree, "capabilities"))
        with open(os.path.join(entree, "capabilities", "key"), "w") as f:
            f.write(cles + "\n")
        if js:
            os.makedirs(os.path.join(entree, "js0"))

    def test_boutons_de_joystick(self):
        self.peripherique("hidraw7", MFD)
        self.assertTrue(evdev.est_joystick("/dev/hidraw7", self.sysfs))

    def test_noeud_js(self):
        self.peripherique("hidraw7", "0", js=True)       # joydev l'a reconnu
        self.assertTrue(evdev.est_joystick("/dev/hidraw7", self.sysfs))

    def test_clavier_et_sans_entree(self):
        self.peripherique("hidraw2", CLAVIER)
        self.assertFalse(evdev.est_joystick("/dev/hidraw2", self.sysfs))
        os.makedirs(os.path.join(self.sysfs, "hidraw3", "device"))   # carte HID sans evdev
        self.assertFalse(evdev.est_joystick("/dev/hidraw3", self.sysfs))

    def test_codes_des_boutons(self):
        codes = evdev.parse_caps(MFD)
        self.assertEqual((codes[0], codes[-1], len(codes)), (0x120, 0x13f, 32))


class TestDetection(unittest.TestCase):
    def test_joystick_inconnu_devient_manette_usb(self):
        d = _joystick(MFD_2, est_joystick=lambda path: True)
        self.assertIs(d.type, JOYSTICK)
        self.assertEqual(d.info.product, "JOYSTICK")
        self.assertEqual(d.info.hid_name, "Thrustmaster F16 MFD 2")     # son vrai nom gardé
        self.assertEqual((d.info.usb_port, d.info.vid_pid), ("1-3.2", "044f:b352"))
        self.assertEqual(d.label, "Thrustmaster F16 MFD 2 (manette USB)")
        self.assertTrue(d.known and d.cockpit)              # listé dans la page Cartes
        self.assertEqual(d.type.protocol, "evdev")          # lu comme la TCA, jamais écrit
        self.assertFalse(d.type.send_init)

    def test_le_reste_ne_change_pas(self):
        self.assertIsNone(_joystick(MFD_2, est_joystick=lambda path: False))   # clavier…
        tca = HidInfo("/dev/hidraw5", "Thrustmaster TCA Q-Eng 1&2", "TCA Q-Eng 1&2",
                      "Thrustmaster", "1-4", "044f:0407")
        self.assertIsNone(_joystick(tca, est_joystick=lambda path: True))     # type à elle
        self.assertIs(classify("TCA Q-Eng 1&2"), TCA_QENG)
        self.assertIs(classify("JOYSTICK"), JOYSTICK)


class TestProfil(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.materiel = os.path.join(self._tmp.name, "materiel.yaml")
        with open(self.materiel, "w", encoding="utf-8") as f:
            f.write("# Cartes du cockpit\ncartes:\n  mcp:\n    produit: IOCard-MCP\n")

    def tearDown(self):
        self._tmp.cleanup()

    def test_ajoutee_par_l_assistant(self):
        cid = assign.ajouter_carte(self.materiel, "JOYSTICK", "1-3.2", {"mcp"},
                                   nom="Thrustmaster F16 MFD 2", usb="044f:b352")
        self.assertEqual(cid, "thrustmaster_f16_mfd_2")
        with open(self.materiel, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.assertEqual(data["cartes"][cid], {"produit": "JOYSTICK", "usb": "044f:b352",
                                              "port_usb": "1-3.2"})
        self.assertEqual(assign.carte_du_materiel(self.materiel, "JOYSTICK", "1-3.2",
                                                  "044f:b352"), cid)
        self.assertIsNone(assign.carte_du_materiel(self.materiel, "JOYSTICK", "1-3.2",
                                                   "044f:b351"))      # l'autre MFD

    def test_deux_manettes_departagees_par_leur_puce(self):
        class Cockpit:
            cards = {"mfd1": CardSpec("mfd1", "JOYSTICK", usb="044f:b351"),
                     "mfd2": CardSpec("mfd2", "JOYSTICK", usb="044f:b352")}
        self.assertEqual(assign.carte_du_profil(Cockpit, "JOYSTICK", "1-3.2", "044f:b352"),
                         "mfd2")
        self.assertEqual(assign.carte_du_profil(Cockpit, "JOYSTICK", "1-3.1", "044f:b351"),
                         "mfd1")



class FauxConcentrateur:
    """Deux MFD branchés ; on note lequel le moteur ouvre pour chaque carte du profil."""

    def __init__(self, presents):
        self.presents, self.ouvertes = presents, []

    def refresh(self):
        return self.presents

    def open(self, detected):
        import queue
        self.ouvertes.append(detected.info.vid_pid)

        class Carte:
            info, type = detected.info, detected.type

            def listen(self):
                return queue.Queue()
        return Carte()

    def claim(self, card, who):
        pass

    def close(self):
        pass


class TestMoteur(unittest.TestCase):
    def test_chaque_mfd_sa_carte(self):
        from dataclasses import replace
        from pepit.logic import config
        from pepit.logic.engine import Engine
        mfd1 = replace(MFD_2, path="/dev/hidraw6", hid_name="Thrustmaster F16 MFD 1",
                       product="F16 MFD 1", usb_port="1-3.1", vid_pid="044f:b351")
        presents = [_joystick(i, est_joystick=lambda path: True) for i in (MFD_2, mfd1)]
        cockpit = config.parse({
            "sim": {"type": "xplane"},
            "cards": {"gauche": {"product": "JOYSTICK", "usb": "044F:B351"},
                      "droit": {"product": "JOYSTICK", "usb": "044f:b352"}},
            "instruments": {"mfd": {"card": "gauche", "controls": {
                "osb1": {"type": "commands", "inputs": {0: "sim/GPS/g430n1_nav_com_tog"}}}}}})
        hub = FauxConcentrateur(presents)
        moteur = Engine(cockpit, hub)
        moteur.connect_sim = lambda: None                    # pas de X-Plane ici
        etat = moteur.connect()
        self.assertEqual(hub.ouvertes, ["044f:b351", "044f:b352"])     # gauche, puis droit
        self.assertTrue(etat["gauche"].startswith("connectée (/dev/hidraw6"))
        self.assertTrue(etat["droit"].startswith("connectée (/dev/hidraw7"))


if __name__ == "__main__":
    unittest.main()
