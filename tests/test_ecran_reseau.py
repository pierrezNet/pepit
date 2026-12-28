"""Petit écran ESP32 (hw/ecran_reseau.py) : une fausse carte fait ce que fait le programme
arduino/pepit_ecran/, et l'on compare son écran à l'image donnée."""

import os
import random
import re
import socket
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pepit.hw import ecran_reseau as er
from pepit.logic import config

RACINE = Path(__file__).resolve().parent.parent
PROFIL = RACINE / "config" / "avions" / "exemple-ecran-esp32"


class FausseCarte:
    def __init__(self, port, l=8, h=40, presentation=None):
        self.l, self.h = l, h
        self.fb = bytearray(l * h * 2)
        self.octets = 0
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.sock.sendall((presentation or f"PEPIT-ECRAN version=1 ecran=essai largeur={l} "
                           f"hauteur={h} rond=1").encode() + b"\n")

    def lire(self, n):
        out = b""
        while len(out) < n:
            data = self.sock.recv(n - len(out))
            if not data:
                raise ConnectionError
            out += data
        self.octets += n
        return out

    def image(self, repondre=True):
        """Reçoit jusqu'à la fin d'image ; rend les zones reçues."""
        zones = []
        while True:
            magie, genre, x, y, l, h, taille = er.ENTETE.unpack(self.lire(er.ENTETE.size))
            assert magie == b"PEPI"
            if genre == er.FIN:
                if repondre:
                    self.sock.sendall(f"OK {x}\n".encode())
                return zones
            assert taille == 2 * l * h and x + l <= self.l and y + h <= self.h
            data = self.lire(taille)
            for j in range(h):
                d = ((y + j) * self.l + x) * 2
                self.fb[d:d + 2 * l] = data[2 * l * j:2 * l * (j + 1)]
            zones.append((x, y, l, h))


def attendre(condition, delai=3):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.005)
    return False


class TestZones(unittest.TestCase):
    def test_rien_ne_change(self):
        self.assertEqual(er.zones(b"\0" * 640, b"\0" * 640, 8, 40), [])

    def test_premiere_image_entiere(self):
        self.assertEqual(er.zones(None, b"\0" * 640, 8, 40), [(0, 0, 8, 40)])

    def test_un_point(self):
        for octet in (0, 1):                        # l'un ou l'autre octet du point
            apres = bytearray(640)
            apres[(20 * 8 + 5) * 2 + octet] = 1
            self.assertEqual(er.zones(bytes(640), bytes(apres), 8, 40), [(5, 20, 1, 1)])

    def test_images_au_hasard(self):
        """Les zones envoyées suffisent toujours à refaire l'image."""
        alea = random.Random(1)
        for _ in range(200):
            avant = bytes(alea.randrange(256) for _ in range(640))
            apres = bytearray(avant)
            for _ in range(alea.randrange(6)):
                apres[alea.randrange(640)] = alea.randrange(256)
            fb = bytearray(avant)
            for x, y, l, h in er.zones(avant, bytes(apres), 8, 40):
                for j in range(y, y + h):
                    fb[(j * 8 + x) * 2:(j * 8 + x + l) * 2] = apres[(j * 8 + x) * 2:(j * 8 + x + l) * 2]
            self.assertEqual(fb, apres)


class TestPresentation(unittest.TestCase):
    def test_bonne(self):
        p = er.lire_presentation("PEPIT-ECRAN version=1 ecran=st7687s largeur=128 hauteur=64 rond=1")
        self.assertEqual((p["taille"], p["rond"], p["ecran"]), ((128, 64), True, "st7687s"))

    def test_refusees(self):
        for ligne in ("", "GET / HTTP/1.1", "PEPIT-ECRAN", "PEPIT-ECRAN version=1 largeur=a hauteur=2",
                      "PEPIT-ECRAN version=2 largeur=8 hauteur=8",
                      "PEPIT-ECRAN version=1 largeur=99999 hauteur=99999"):
            self.assertIsNone(er.lire_presentation(ligne), ligne)


class TestLiaison(unittest.TestCase):
    def setUp(self):
        self.ecran = er.EcranReseau(0, "127.0.0.1", (8, 40)).start()
        self.addCleanup(self.ecran.stop)
        self.port = self.ecran._serveur.getsockname()[1]

    def carte(self, **k):
        c = FausseCarte(self.port, **k)
        self.addCleanup(c.sock.close)
        return c

    def test_image_puis_differences(self):
        carte = self.carte()
        self.assertTrue(attendre(self.ecran.clients))
        self.assertEqual(self.ecran.clients(), [("127.0.0.1", (8, 40))])
        self.assertTrue(self.ecran.rond)
        image = bytearray(i % 251 for i in range(640))
        self.ecran.publier(image, (8, 40))
        self.assertEqual(carte.image(), [(0, 0, 8, 40)])
        self.assertEqual(carte.fb, image)
        image[(20 * 8 + 5) * 2] ^= 0xFF
        self.ecran.publier(image, (8, 40))
        self.assertEqual(carte.image(), [(5, 20, 1, 1)])
        self.assertEqual(carte.fb, image)

    def test_carte_lente_saute_des_images(self):
        carte = self.carte()
        self.ecran.publier(bytes([1]) * 640, (8, 40))
        carte.image(repondre=False)
        for n in range(2, 20):
            self.ecran.publier(bytes([n]) * 640, (8, 40))
        carte.sock.sendall(b"OK 1\n")
        carte.image()
        self.assertEqual(carte.fb, bytes([19]) * 640)

    def test_sans_image_ni_changement_signe_de_vie_espace(self):
        with mock.patch.object(er, "VIVANT", 0.1):
            carte = self.carte()
            t0 = time.monotonic()
            for _ in range(3):
                self.assertEqual(carte.image(), [])
            self.assertGreater(time.monotonic() - t0, 0.25)

    def test_carte_redemarree_recoit_tout(self):
        self.ecran.publier(bytes([7]) * 640, (8, 40))
        self.carte().image()
        nouvelle = self.carte()                     # l'ancienne connexion n'est pas fermée
        self.assertEqual(nouvelle.image(), [(0, 0, 8, 40)])
        self.assertEqual(nouvelle.fb, bytes([7]) * 640)
        self.assertTrue(attendre(lambda: len(self.ecran.clients()) == 1))

    def test_image_d_une_autre_taille_pas_envoyee(self):
        self.ecran.publier(bytes(32), (4, 4))       # rendue avant de connaître la carte
        carte = self.carte()
        self.assertTrue(attendre(self.ecran.clients))
        self.assertEqual(self.ecran.taille, (8, 40))
        self.ecran.publier(bytes([3]) * 640, (8, 40))
        self.assertEqual(carte.image(), [(0, 0, 8, 40)])

    def test_inconnu_refuse(self):
        carte = self.carte(presentation="GET / HTTP/1.1")
        with self.assertRaises(ConnectionError):
            carte.image()
        self.assertEqual(self.ecran.clients(), [])

    def test_carte_muette_abandonnee(self):
        with mock.patch.object(er, "DELAI", 0.2):
            carte = self.carte()
            self.ecran.publier(bytes([1]) * 640, (8, 40))
            carte.image(repondre=False)
            self.assertTrue(attendre(lambda: not self.ecran.clients()))

    def test_recherche(self):
        """La carte demande où est Pepit : seul le Pepit de son port répond."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(2)
            s.sendto(b"n'importe quoi", ("127.0.0.1", self.port))
            s.sendto(b"PEPIT-ECRAN? 1", ("127.0.0.1", self.port))
            s.sendto(b"PEPIT-ECRAN? %d" % self.port, ("127.0.0.1", self.port))
            self.assertEqual(s.recv(64), b"PEPIT-ECRAN! %d" % self.port)
            s.settimeout(0.2)
            with self.assertRaises(TimeoutError):
                s.recv(64)

    def test_recherche_impossible_carte_servie_quand_meme(self):
        with mock.patch.object(er, "ouvrir_recherche", side_effect=OSError("pris")), \
                self.assertLogs(er.log, "WARNING"):
            ecran = er.EcranReseau(0, "127.0.0.1").start()
        self.addCleanup(ecran.stop)
        carte = FausseCarte(ecran._serveur.getsockname()[1])
        self.addCleanup(carte.sock.close)
        self.assertTrue(attendre(ecran.clients))

    def test_mauvaise_taille(self):
        with self.assertRaises(ValueError):
            self.ecran.publier(b"123", (8, 40))


class TestProfil(unittest.TestCase):
    def carte(self, ecran):
        return config.parse({"cards": {"e": dict({"product": "PEPIT-ECRAN"}, **ecran)}}).cards["e"]

    def test_definition(self):
        self.assertEqual(self.carte({}).ecran, {"definition": (240, 240), "rond": False})
        self.assertEqual(self.carte({"ecran": {"definition": [128, 64], "rond": True}}).ecran,
                         {"definition": (128, 64), "rond": True})

    def test_definition_refusee(self):
        for ecran in ({"definition": [0, 5]}, {"definition": 128}, {"rond": 1}, {"x": 1}, []):
            with self.assertRaises(config.ConfigError, msg=ecran):
                self.carte({"ecran": ecran})

    def test_meme_protocole_que_le_programme(self):
        ino = (RACINE / "arduino/pepit_ecran/pepit_ecran.ino").read_text()
        self.assertIn(f"PEPIT-ECRAN version={er.VERSION} ", ino)
        self.assertIn(f"sizeof(Entete) == {er.ENTETE.size}", ino)
        self.assertEqual(int(re.search(r'getUShort\("port", (\d+)\)', ino)[1]), er.DEFAULT_PORT)
        silence = int(re.search(r"SILENCE = (\d+)", ino)[1]) / 1000
        self.assertGreater(silence, 2 * er.VIVANT)


class TestVue(unittest.TestCase):
    """De la planche du profil d'exemple à l'écran de la carte, mire d'essai comprise."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_bout_en_bout(self):
        from pepit.panel.planche import PlancheWidget
        cockpit = config.load(PROFIL)
        inst = cockpit.instruments["ecran"]
        spec = cockpit.cards[inst.card]
        ecran = er.EcranReseau(0, "127.0.0.1", **spec.ecran).start()
        self.addCleanup(ecran.stop)
        carte = FausseCarte(ecran._serveur.getsockname()[1], 128, 128)
        self.addCleanup(carte.sock.close)
        self.assertTrue(attendre(ecran.clients))
        with mock.patch("pepit.hw.screens.save_screens"):
            ctrl = next(iter(inst.controls.values()))
            vue = PlancheWidget(ctrl, lambda: ecran, spec.ecran)
            self.addCleanup(vue.deleteLater)
            vue._minuterie.stop()
            vue._envoyer()
            carte.image()
            self.assertEqual(bytes(carte.fb), ecran.image)
            self.assertGreater(len(set(ecran.image)), 10)          # un vrai dessin
            self.assertEqual(vue.miniature.image().size().width(), 128)
            repos, carte.octets = ecran.image, 0
            ctrl.essai = True
            vue._envoyer()
            self.assertNotEqual(ecran.image, repos)
            carte.image()
            self.assertEqual(bytes(carte.fb), ecran.image)
            self.assertLess(carte.octets, 2 * 128 * 128)           # pas toute l'image


class TestMoteur(unittest.TestCase):
    """Le vrai moteur, puis la vraie page Simulateur, avec le profil d'exemple."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_etats_du_moteur(self):
        from pepit.logic.engine import Engine
        from tests.test_page_simulateur import Concentrateur
        cockpit = config.load(PROFIL)
        cid = cockpit.instruments["ecran"].card
        cockpit.cards[cid].tcp_port = 0
        with mock.patch("pepit.sim.xplane.XPlane._send", lambda *_a, **_k: None):
            moteur = Engine(cockpit, hub=Concentrateur())
            self.addCleanup(moteur.close)
            moteur._serve_ecran(cid, cockpit.cards[cid])
            self.assertIn("en attente de la carte", moteur.status[cid])
            ecran = moteur.web_page(cid)
            self.assertEqual((ecran.taille, ecran.rond), ((128, 128), True))
            carte = FausseCarte(ecran._serveur.getsockname()[1], 128, 128)
            self.addCleanup(carte.sock.close)
            self.assertTrue(attendre(ecran.clients))
            moteur._serve_ecran(cid, cockpit.cards[cid])
            self.assertEqual(moteur.status[cid],
                             "connectée (carte 127.0.0.1, écran 128 × 128)")
            self.assertIs(moteur.web_page(cid), ecran)

    def test_page_simulateur(self):
        import tempfile
        from PySide6.QtCore import QSettings
        from pepit.panel.app import PanelWindow
        from pepit.panel.planche import PlancheWidget
        from tests.test_largeurs import sans_materiel
        from tests.test_page_simulateur import Concentrateur
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, dossier.name)
        with sans_materiel():
            w = PanelWindow(str(PROFIL), hub=Concentrateur())
            for t in (w.watch, w.retry, w.tick):
                t.stop()
            w.balise.close()
            try:
                vues = w.findChildren(PlancheWidget)
                self.assertEqual([v.carte for v in vues], [{"definition": (128, 128), "rond": True}])
                vues[0]._envoyer()                  # serveur refusé ici : rien ne casse
            finally:
                w.close()
                w.deleteLater()


if __name__ == "__main__":
    unittest.main()
