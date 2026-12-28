"""X-Plane sur une autre machine : balise BECN, choix de l'adresse, changement à chaud."""

import socket
import struct
import time
import unittest

from pepit.sim import adresse, balise
from pepit.sim.adresse import AUTO, LOCAL, choisir, est_locale, lire_reglage
from pepit.sim.balise import Annonce, Balise, lire


def becn(nom="PC-JEU", port=49000, role=1, version=121400, majeure=1, appli=1, raknet=True):
    """Trame telle que la doc d'X-Plane la décrit (structure sans bourrage)."""
    data = b"BECN\x00" + struct.pack("<BBiiIH", majeure, 2, appli, version, role, port)
    data += nom.encode() + b"\x00"
    return data + (struct.pack("<H", 49010) if raknet else b"")


class TestTrame(unittest.TestCase):
    def test_annonce(self):
        a = lire(becn(), "192.168.1.20", vu=3.0)
        self.assertEqual((a.adresse, a.port, a.role, a.nom, a.vu), ("192.168.1.20", 49000, 1,
                                                                    "PC-JEU", 3.0))
        self.assertTrue(a.maitre)
        self.assertEqual(a.version_texte, "12")
        self.assertEqual(str(a), "X-Plane 12 sur « PC-JEU » (192.168.1.20)")

    def test_port_change_et_sans_raknet(self):
        a = lire(becn(port=49001, raknet=False), "10.0.0.5")
        self.assertEqual(a.port, 49001)

    def test_visuel_externe(self):
        a = lire(becn(role=2), "10.0.0.6")
        self.assertFalse(a.maitre)
        self.assertIn("visuel externe", str(a))

    def test_trames_ignorees(self):
        self.assertIsNone(lire(b"RREF\x00" + bytes(30), "1.2.3.4"))
        self.assertIsNone(lire(b"BECN\x00\x01", "1.2.3.4"))            # tronquée
        self.assertIsNone(lire(becn(majeure=2), "1.2.3.4"))           # format inconnu
        self.assertIsNone(lire(becn(appli=2), "1.2.3.4"))             # PlaneMaker

    def test_nom_vide(self):
        self.assertEqual(lire(becn(nom=""), "10.0.0.7").nom, "10.0.0.7")


class TestEcoute(unittest.TestCase):
    def test_annonce_recue_puis_oubliee(self):
        # port libre pris au hasard : la vraie balise d'un X-Plane lancé ne gêne pas le test
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        b = Balise(port=port)
        try:
            self.assertEqual(b.poll(), [])
            if b.erreur:
                self.skipTest(f"écoute multicast impossible ici : {b.erreur}")
            envoi = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            envoi.sendto(becn("PC-TEST"), ("127.0.0.1", port))
            envoi.close()
            vues = []
            for _ in range(50):
                vues = b.poll()
                if vues:
                    break
                time.sleep(0.01)
            self.assertEqual([(a.adresse, a.nom) for a in vues], [("127.0.0.1", "PC-TEST")])
            self.assertEqual(b.poll(time.monotonic() + balise.OUBLI + 1), [])
        finally:
            b.close()


def annonce(ip, role=1, port=49000, nom="PC"):
    return Annonce(ip, port, 121400, role, nom)


ICI = {"127.0.0.1", "localhost", "192.168.1.10"}


class TestChoix(unittest.TestCase):
    def test_sans_balise_cette_machine(self):
        c = choisir(AUTO, [], locales=ICI)
        self.assertEqual((c.cle, c.local), (("127.0.0.1", 49000), True))
        self.assertIn("en attente", c.pourquoi)

    def test_balise_d_un_autre_pc(self):
        c = choisir(AUTO, [annonce("192.168.1.20", nom="PC-JEU")], locales=ICI)
        self.assertEqual((c.cle, c.local), (("192.168.1.20", 49000), False))
        self.assertEqual(str(c), "PC-JEU (192.168.1.20)")

    def test_balise_de_cette_machine_reste_locale(self):
        # l'API web d'X-Plane n'écoute que 127.0.0.1 : garder l'adresse locale
        c = choisir(AUTO, [annonce("192.168.1.10", port=49001)], locales=ICI)
        self.assertEqual((c.cle, c.local), (("127.0.0.1", 49001), True))

    def test_le_maitre_avant_les_visuels(self):
        c = choisir(AUTO, [annonce("192.168.1.21", role=2), annonce("192.168.1.30")], locales=ICI)
        self.assertEqual(c.host, "192.168.1.30")

    def test_cette_machine_prioritaire_si_deux(self):
        c = choisir(AUTO, [annonce("192.168.1.20"), annonce("192.168.1.10")], locales=ICI)
        self.assertTrue(c.local)

    def test_reglage_local(self):
        c = choisir(LOCAL, [annonce("192.168.1.20")], locales=ICI)
        self.assertEqual(c.cle, ("127.0.0.1", 49000))

    def test_reglage_adresse(self):
        c = choisir("192.168.1.50", [annonce("192.168.1.20")], locales=ICI)
        self.assertEqual((c.cle, c.local), (("192.168.1.50", 49000), False))
        c = choisir("pc-jeu:49001", [], locales=ICI)
        self.assertEqual(c.cle, ("pc-jeu", 49001))

    def test_reglage_illisible(self):
        c = choisir("pc jeu", [], locales=ICI)
        self.assertTrue(c.local)
        self.assertIn("illisible", c.pourquoi)

    def test_profil_distant_l_emporte_sur_la_balise(self):
        c = choisir(AUTO, [annonce("192.168.1.20")], profil=("192.168.1.99", 49000), locales=ICI)
        self.assertEqual(c.host, "192.168.1.99")

    def test_profil_127_ne_bloque_pas_la_balise(self):
        # les exemples écrivent « adresse: 127.0.0.1 » : ce n'est pas un choix délibéré
        c = choisir(AUTO, [annonce("192.168.1.20")], profil=("127.0.0.1", 49000), locales=ICI)
        self.assertEqual(c.host, "192.168.1.20")

    def test_est_locale(self):
        self.assertTrue(est_locale("127.0.1.1", ICI))
        self.assertTrue(est_locale("LOCALHOST", ICI))
        self.assertTrue(est_locale("192.168.1.10", ICI))
        self.assertFalse(est_locale("192.168.1.20", ICI))
        self.assertTrue(est_locale("127.0.0.1"))                  # vraies adresses de la machine

    def test_lire_reglage(self):
        self.assertEqual(lire_reglage(" 10.0.0.2 "), ("10.0.0.2", None))
        self.assertEqual(lire_reglage("10.0.0.2:49001"), ("10.0.0.2", 49001))
        for faux in ("", "a b", "10.0.0.2:", "10.0.0.2:99999", ":49000", "http://pc"):
            with self.assertRaises(ValueError, msg=faux):
                lire_reglage(faux)

    def test_adresses_locales(self):
        self.assertIn("127.0.0.1", adresse.adresses_locales())


class TestChangementAChaud(unittest.TestCase):
    def test_la_liaison_suit_la_nouvelle_adresse(self):
        from pepit.logic import config
        from pepit.logic.engine import Engine
        from tests.test_xplane import FakeXPlane
        cockpit = config.load("config/avions/b738-laminar")
        cockpit.sim["port"] = 9                    # personne n'écoute là
        e = Engine(cockpit)
        try:
            e.connect_sim()
            ancien = e.sim
            fake = FakeXPlane()
            self.assertTrue(e.changer_adresse("127.0.0.1", fake.port))
            self.assertFalse(e.changer_adresse("127.0.0.1", fake.port))     # déjà là
            self.assertIsNot(e.sim, ancien)
            self.assertEqual(e.sim.addr, ("127.0.0.1", fake.port))
            fake.serve({}, rounds=1)
            self.assertTrue(fake.received and fake.received[0].startswith(b"RREF"))
            fake.sock.close()
        finally:
            e.close()


if __name__ == "__main__":
    unittest.main()
