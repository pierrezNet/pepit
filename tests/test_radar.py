"""Radar météo : paquets RADR d'X-Plane, image du secteur, trames de l'écran, liaison série
(face à un faux Arduino sur un pseudo-terminal)."""

import os
import struct
import threading
import time
import unittest

from pepit.hw import radar_card
from pepit.hw.serial_link import ACK, SerialLink
from pepit.logic.weather_radar import (CAP, LAT, LON, WeatherRadar, image, interpoler,
                                       vu_par_le_faisceau)
from pepit.sim.xplane_radar import cle, demande, lire_paquet

SEUILS = (0.2, 0.5, 0.8, 0.97)


class TestXPlane(unittest.TestCase):
    def test_demande(self):
        self.assertEqual(demande(400), b"RADR\x00400" + b"\x00" * 7)
        self.assertEqual(demande(0)[:6], b"RADR\x000")

    def test_paquet_de_points(self):
        # relevé le 2026-12-01 : « RADR », un octet, puis des points de 6 flottants
        data = b"RADR5" + struct.pack("<6f", 10.4077, 47.5332, 15000, -1000, 0, 0) \
            + struct.pack("<6f", 13.0, 47.8, 1750, 2250, 1.0, 0.9)
        self.assertEqual([tuple(round(v, 3) for v in p) for p in lire_paquet(data)],
                         [(10.408, 47.533, 0.0, 15000.0, -1000.0), (13.0, 47.8, 0.9, 1750.0, 2250.0)])
        self.assertEqual(lire_paquet(b"DATA0"), [])

    def test_zero_point_rien_n_est_envoye(self):
        import socket
        from pepit.sim.xplane_radar import XPlaneRadar
        ecoute = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        ecoute.bind(("127.0.0.1", 0)); ecoute.settimeout(0.3)
        r = XPlaneRadar("127.0.0.1", ecoute.getsockname()[1], points=0).start()
        r.poll(100.0)
        r.close()
        with self.assertRaises(socket.timeout):              # ni demande, ni arrêt
            ecoute.recvfrom(100)
        ecoute.close()

    def test_flux_arrete_quand_inutile(self):
        import socket
        from pepit.sim.xplane_radar import XPlaneRadar
        ecoute = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        ecoute.bind(("127.0.0.1", 0)); ecoute.settimeout(0.5)
        r = XPlaneRadar("127.0.0.1", ecoute.getsockname()[1], points=400).start()
        r.poll(100.0)
        self.assertEqual(ecoute.recvfrom(100)[0][:8], b"RADR\x00400")     # demande
        r.active = False                                      # radar en STBY ou TEST
        r.poll(101.0)
        self.assertEqual(ecoute.recvfrom(100)[0][:6], b"RADR\x000")       # arrêt
        r.poll(200.0)
        with self.assertRaises(socket.timeout):              # plus rien ensuite
            ecoute.recvfrom(100)
        r.close(); ecoute.close()

    def test_maille_d_un_mille(self):
        self.assertEqual(cle(47.8, 13.0), cle(47.8 + 0.004, 13.0 + 0.006))   # même maille
        self.assertNotEqual(cle(47.8, 13.0), cle(47.8 + 1 / 60, 13.0))       # 1 NM au nord


def pluie_au(lat0, lon0, rayon_nm):
    """Précipitations : un disque de pluie forte centré en (lat0, lon0)."""
    def precip(lat, lon):
        dn = (lat - lat0) * 60
        de = (lon - lon0) * 60 * 0.67
        return 1.0 if dn * dn + de * de < rayon_nm ** 2 else 0.0
    return precip


def centre_des_echos(img):
    pts = [(r, c) for r, l in enumerate(img) for c, v in enumerate(l) if v]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)), len(pts)


class TestImage(unittest.TestCase):
    def test_orage_droit_devant(self):
        # orage à 20 NM au nord, avion cap au nord : échos au centre, à mi-portée (40 NM)
        img = image(pluie_au(48.0 + 20 / 60, 13.0, 5), 48.0, 13.0, 0, 40, SEUILS)
        (row, col), n = centre_des_echos(img)
        self.assertGreater(n, 50)
        self.assertAlmostEqual(col, 60, delta=2)
        y_attendu = (radar_card.ANTENNE[1] - radar_card.RAYON / 2) / radar_card.CELLULE
        self.assertAlmostEqual(row, y_attendu, delta=3)

    def test_virage_a_l_est_l_orage_passe_a_gauche(self):
        img = image(pluie_au(48.0 + 20 / 60, 13.0, 5), 48.0, 13.0, 45, 40, SEUILS)
        (_, col), _ = centre_des_echos(img)
        self.assertLess(col, 50)                     # le nord est maintenant à gauche

    def test_hors_secteur_rien(self):
        img = image(pluie_au(48.0 - 20 / 60, 13.0, 5), 48.0, 13.0, 0, 40, SEUILS)   # derrière
        self.assertEqual(sum(v for l in img for v in l), 0)


class TestTrames(unittest.TestCase):
    def test_ligne(self):
        f = radar_card.ligne(7, [1, 2] + [0] * 117 + [4])
        self.assertEqual(f[:4], b"\xa5\x5aL\x3d")             # 61 octets de données
        self.assertEqual(f[4:7], bytes([7, 0x12, 0]))
        self.assertEqual(f[-2], 0x04)
        somme = 0
        for b in f[4:-1]:
            somme ^= b
        self.assertEqual(f[-1], somme)
        with self.assertRaises(ValueError):
            radar_card.ligne(0, [0] * 10)

    def test_parametres(self):
        self.assertEqual(radar_card.parametres(160)[:9], b"\xa5\x5aP\x05\x00\xa0\x02\x7f\xff")
        self.assertEqual(radar_card.parametres(50, "veille", -4.5)[4:9], b"\x00\x32\x01\xff\xd3")


class FakeRadar:
    def __init__(self, precip):
        self.precipitations = precip
        self.grille = {"x": 1}


class TestCommande(unittest.TestCase):
    def test_seules_les_lignes_changees_partent(self):
        r = WeatherRadar("image", portee=40)
        r.attach_radar(FakeRadar(pluie_au(48.0 + 20 / 60, 13.0, 5)))
        for ref, v in ((LAT, 48.0), (LON, 13.0), (CAP, 0)):
            r.on_sim(ref, v, 0)
        self.assertIsNotNone(r.poll(10.0))
        premiere = r.take_serial()
        self.assertEqual([f[2] for f in premiere[:2]], [ord("E"), ord("P")])
        lignes_d_echos = sum(1 for l in r._image if any(l))
        self.assertEqual(len(premiere), 2 + lignes_d_echos)       # l'écran effacé : les échos seuls
        r.poll(11.0)
        self.assertEqual(r.take_serial(), [])                       # rien n'a changé
        r.on_sim(CAP, 30, 12)
        r.poll(12.0)
        self.assertTrue(0 < len(r.take_serial()) < radar_card.LIGNES)
        r.reset_display()                                            # écran redémarré
        self.assertEqual([f[2] for f in r.take_serial()], [ord("E"), ord("P")])

    def radar(self, **kw):
        r = WeatherRadar("image", bouton_mode="mode", modes={0: "arret", 1: "veille", 2: "wx", 3: "cyc"},
                         bouton_portee="portee", portees=[10, 25, 50, 100], bouton_tilt="tilt",
                         tilt={0: -15, 56: 15}, **kw)
        r.attach_radar(FakeRadar(pluie_au(48.0 + 20 / 60, 13.0, 5)))
        for ref, v in ((LAT, 48.0), (LON, 13.0), (CAP, 0), ("mode", 2), ("portee", 2)):
            r.on_sim(ref, v, 0)
        r.take_serial()
        return r

    def test_boutons_mode_et_portee(self):
        r = self.radar()
        self.assertEqual(r.portee, 50)
        r.poll(1.0)
        self.assertIn("WX, portée 50 NM", r.value)
        r.take_serial()
        r.on_sim("mode", 1, 2)                                     # STBY : plus d'échos
        r.poll(2.0)
        trames = r.take_serial()
        self.assertEqual([f[2] for f in trames], [ord("E"), ord("P")])
        self.assertEqual(trames[1][6], radar_card.MODES["veille"])
        self.assertIn("STBY", r.value)
        r.on_sim("portee", 3, 3)                                   # 100 NM
        self.assertEqual(r.portee, 100)

    def test_position_test_mire_sans_flux(self):
        r = WeatherRadar("image", bouton_portee="portee", portees=[10, 25, 50, "test"],
                         bouton_mode="mode", modes={2: "wx"})
        r.attach_radar(FakeRadar(pluie_au(48.0, 13.0, 1)))
        for ref, v in ((LAT, 48.0), (LON, 13.0), (CAP, 0), ("mode", 2), ("portee", 3)):
            r.on_sim(ref, v, 0)
        self.assertTrue(r.test)
        self.assertFalse(r.wants_radar)                         # pas besoin du flux d'X-Plane
        r.poll(1.0)
        trames = r.take_serial()
        p = next(f for f in trames if f[2] == ord("P"))
        self.assertEqual(p[4:6], b"\xff\xff")                  # portée : mire de TEST
        niveaux = {v for l in r._image for v in l}
        self.assertEqual(niveaux, {0, 1, 2, 3, 4})               # les quatre bandes
        self.assertIn("TEST", r.value)
        r.on_sim("portee", 1, 2)                                 # retour à 25 NM
        self.assertTrue(r.wants_radar and not r.test and r.portee == 25)

    def test_cyc_le_rouge_clignote(self):
        r = self.radar()
        r.on_sim("mode", 3, 1)
        r.poll(1.0)
        allume = r.take_serial()
        r.poll(1.6)                                                # demi-période suivante
        eteint = r.take_serial()
        self.assertTrue(allume and eteint)
        self.assertTrue(all(v < 3 for l in r._envoyees for v in l))

    def test_tilt(self):
        self.assertEqual(interpoler({0: -15, 56: 15}, 45), 15 * 17 / 28)
        self.assertEqual(interpoler({0: -15, 56: 15}, 99), 15)
        nuage = (1.0, 1500.0, 3000.0)                              # base, sommet (m)
        f = {"tilt": 0, "alt": 2000.0, "sol": 400.0, "ouverture": 4}
        self.assertEqual(vu_par_le_faisceau(nuage, 20000, f), 1.0)          # dans le nuage
        self.assertEqual(vu_par_le_faisceau(nuage, 20000, dict(f, tilt=15)), 0.0)   # au-dessus
        self.assertEqual(vu_par_le_faisceau((0.0, 15000.0, -1000.0), 60000, dict(f, tilt=-10)),
                         0.6)                                                 # le sol
        au_sol = {"tilt": 2, "alt": 430.0, "sol": 430.0, "ouverture": 4}
        self.assertEqual(vu_par_le_faisceau((0.0, 15000.0, -1000.0), 40000, au_sol), 0.0)
        # au sol, tilt +2° : le bord bas frôle le sol, mais pas d'écho (radar d'X-Plane)
        self.assertEqual(vu_par_le_faisceau(0.7, 20000, None), 0.7)          # sans antenne

    def test_niveaux_croissants(self):
        with self.assertRaises(ValueError):
            WeatherRadar("image", niveaux=[0.5, 0.2, 0.8, 0.9])


class TestLiaison(unittest.TestCase):
    """Faux Arduino : se présente, puis acquitte chaque trame complète."""

    def test_presentation_puis_trames_acquittees(self):
        maitre, esclave = os.openpty()
        recu = []

        def arduino():
            time.sleep(0.3)                  # un Arduino redémarre à l'ouverture du port
            os.write(maitre, b"PEPIT RADAR test\r\n")
            tampon = b""
            fin = time.monotonic() + 5
            while time.monotonic() < fin and len(recu) < 3:
                try:
                    tampon += os.read(maitre, 256)
                except OSError:
                    return
                while len(tampon) >= 5 and tampon[:2] == b"\xa5\x5a":
                    n = 4 + tampon[3] + 1
                    if len(tampon) < n:
                        break
                    recu.append(tampon[:n])
                    tampon = tampon[n:]
                    os.write(maitre, bytes([ACK]))

        t = threading.Thread(target=arduino, daemon=True)
        t.start()
        link = SerialLink(os.ttyname(esclave), 115200).start()
        try:
            fin = time.monotonic() + 3
            while not link.ready and time.monotonic() < fin:
                time.sleep(0.02)
            self.assertTrue(link.ready)
            self.assertEqual(link.banner, "PEPIT RADAR test")
            for f in (radar_card.effacer(), radar_card.parametres(40),
                      radar_card.ligne(0, [1] * 120)):
                link.send(f)
            fin = time.monotonic() + 3
            while link.envoyees < 3 and time.monotonic() < fin:
                time.sleep(0.02)
            self.assertEqual((link.envoyees, link.perdues), (3, 0))
            self.assertEqual(recu[0], radar_card.effacer())
        finally:
            link.stop()
            os.close(esclave)
            os.close(maitre)


if __name__ == "__main__":
    unittest.main()
