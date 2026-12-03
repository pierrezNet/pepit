"""IOCP par le câble USB (Arduino sans wifi) : la liaison série, face à un faux Arduino
(pseudo-terminal) ; les entrées IOCP → commandes X-Plane ; le profil d'exemple."""

import os
import select
import time
import unittest

from pepit.hw.iocp_serie import IocpSerie
from pepit.logic import config
from pepit.logic.engine import Engine
from pepit.logic.iocp_inputs import IocpInputs

ICI = os.path.dirname(os.path.abspath(__file__))
EXEMPLE = os.path.join(ICI, "..", "config", "avions", "exemple-radio-usb")


def lire_ligne(fd, delai=3.0):
    fin, buf = time.monotonic() + delai, b""
    while b"\n" not in buf and time.monotonic() < fin:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            buf += os.read(fd, 256)
    return buf.decode()


def attendre(cond, delai=3.0):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if cond():
            return True
        time.sleep(0.02)
    return False


class TestLiaison(unittest.TestCase):
    def setUp(self):
        self.arduino, esclave = os.openpty()          # le côté « Arduino » du câble
        self.chemin = os.ttyname(esclave)
        self._esclave = esclave
        self.link = IocpSerie(self.chemin).start()

    def tearDown(self):
        self.link.stop()
        os.close(self.arduino)
        os.close(self._esclave)

    def test_annonce_valeurs_entrees(self):
        self.link.set_values({1: 118000, 2: 127715, 3: 7})
        time.sleep(0.1)
        self.assertFalse(self.link.ready)                 # rien n'est envoyé avant l'annonce
        os.write(self.arduino, b"Arn.Inicio:1:2:\r\n")
        self.assertEqual(lire_ligne(self.arduino), "Arn.Resp:1=118000:2=127715:\n")
        self.assertTrue(self.link.ready)
        self.assertEqual(self.link.wanted, {1, 2})
        self.link.set_values({2: 121500})
        self.assertEqual(lire_ligne(self.arduino), "Arn.Resp:2=121500:\n")    # seulement ce qui change
        # un appui et son relâché, arrivés ensemble : deux événements, dans l'ordre
        os.write(self.arduino, b"Arn.Resp:11=-2:\nArn.Resp:13=1:\nArn.Resp:13=0:\nbruit\n")
        recu = []
        self.assertTrue(attendre(lambda: recu.extend(self.link.poll_inputs()) or len(recu) >= 3))
        self.assertEqual(recu, [(11, -2), (13, 1), (13, 0)])

    def test_reannonce_renvoie_tout(self):
        self.link.set_values({1: 118000})
        os.write(self.arduino, b"Arn.Inicio:1:\n")
        lire_ligne(self.arduino)
        self.link.restarted = False
        os.write(self.arduino, b"Arn.Inicio:1:\n")       # l'Arduino a redémarré
        self.assertEqual(lire_ligne(self.arduino), "Arn.Resp:1=118000:\n")
        self.assertTrue(self.link.restarted)


class TestEntrees(unittest.TestCase):
    def entrees(self):
        return IocpInputs("boutons", {11: ["x/up", "x/down"], 13: "x/flip"})

    def test_encodeur_et_poussoir(self):
        c = self.entrees()
        c.sim_connected = True
        c.on_iocp(11, 2, 0)
        c.on_iocp(11, -1, 0)
        c.on_iocp(13, 1, 0)
        c.on_iocp(13, 0, 0)                               # relâché : rien
        c.on_iocp(99, 1, 0)                               # pas à elle : rien
        self.assertEqual(c.take_sim_actions(), [("cmd", "x/up"), ("cmd", "x/up"),
                                                ("cmd", "x/down"), ("cmd", "x/flip")])
        self.assertEqual(c.poll(0), "13 : appui → flip")

    def test_sans_x_plane(self):
        c = self.entrees()
        c.on_iocp(11, 1, 0)
        self.assertEqual(c.take_sim_actions(), [])
        self.assertTrue(c.poll(0).endswith("(X-Plane absent)"))

    def test_erreurs(self):
        for entrees in ({}, {1: ["a"]}, {1: 5}):
            with self.assertRaises(ValueError):
                IocpInputs("b", entrees)


class TestMoteurBoutEnBout(unittest.TestCase):
    """Le moteur ouvre la liaison (faux port série), le « Nano » s'annonce, reçoit les
    fréquences, envoie un appui."""

    def test_nano(self):
        from unittest import mock
        arduino, esclave = os.openpty()
        data = {"cards": {"nano": {"product": "IOCP-USB", "usb": "1a86:7523"}},
                "instruments": {"radio": {"card": "nano", "controls": {
                    "afficheur": {"type": "iocp_outputs", "variables": {1: "x/actif", 2: "x/attente"}},
                    "boutons": {"type": "iocp_inputs", "entrees": {13: "x/echange"}}}}}}
        moteur = Engine(config.parse(data), Concentrateur())
        try:
            with mock.patch.object(Engine, "_serial_node", lambda self, spec: os.ttyname(esclave)):
                self.assertEqual(moteur.connect()["nano"], f"en attente de la carte ({os.ttyname(esclave)})")
            ctrls = dict(moteur.cockpit.instruments["radio"].controls)
            ctrls["afficheur"].sim_connected = True
            ctrls["afficheur"].on_sim("x/actif", 118000, 0)
            ctrls["afficheur"].on_sim("x/attente", 127715, 0)
            os.write(arduino, b"Arn.Inicio:1:2:\n")
            self.assertTrue(attendre(lambda: moteur.step() is not None and moteur.iocp_links["nano"].ready))
            moteur.step()
            self.assertEqual(lire_ligne(arduino), "Arn.Resp:1=118000:2=127715:\n")
            self.assertEqual(moteur.status["nano"], f"connectée ({os.ttyname(esclave)}, variables 1, 2)")
            os.write(arduino, b"Arn.Resp:13=1:\nArn.Resp:13=0:\n")
            vus = []
            self.assertTrue(attendre(lambda: vus.extend(c.value for c in moteur.step()) or vus))
            self.assertEqual(vus, ["13 : appui → echange (X-Plane absent)"])
        finally:
            moteur.close()
            os.close(arduino)
            os.close(esclave)
        self.assertEqual(moteur.iocp_links, {})


class Concentrateur:
    def refresh(self):
        return []

    def close(self):
        pass


class TestProfilExemple(unittest.TestCase):
    def test_charge_et_relie(self):
        c = config.load(EXEMPLE)
        self.assertEqual(c.cards["boite_radio"].product, "IOCP-USB")
        moteur = Engine(c, Concentrateur())
        moteur.sim_step({}, True, 0)                       # X-Plane relié
        moteur.iocp_inputs("boite_radio", [(11, 1), (12, -1), (13, 1), (13, 0)], 0)
        cmds = [a[1] for a in moteur.sim_step({}, True, 0)]
        self.assertEqual(cmds, ["sim/radios/stby_com1_coarse_up_833",
                                "sim/radios/stby_com1_fine_down_833",
                                "sim/radios/com1_standy_flip"])
        moteur.sim_step({"sim/cockpit2/radios/actuators/com1_frequency_hz_833": 118000,
                         "sim/cockpit2/radios/actuators/com1_standby_frequency_hz_833": 127715},
                        True, 1)
        moteur.poll(1)
        valeurs = {}
        for ctrl in moteur._card_controls("boite_radio"):
            if hasattr(ctrl, "take_values"):
                valeurs.update(ctrl.take_values())
        self.assertEqual(valeurs, {1: 118000, 2: 127715})

    def test_carte_iocp_obligatoire(self):
        data = {"cards": {"t": {"product": "TCA Q-Eng 1&2"}},
                "instruments": {"p": {"card": "t", "controls": {
                    "b": {"type": "iocp_inputs", "entrees": {1: "x/y"}}}}}}
        with self.assertRaisesRegex(config.ConfigError, "carte IOCP"):
            config.parse(data)


if __name__ == "__main__":
    unittest.main()
