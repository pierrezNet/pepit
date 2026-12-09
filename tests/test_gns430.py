"""Page du GNS 430 sur l'écran du radar : trames de dessin, valeurs, envois limités."""

import re
import unittest

from pepit.hw import radar_card
from pepit.logic import config
from pepit.logic.controls import make
from pepit.logic import page_gns430 as p430
from tests.ecran_simule import Ecran, police

R = "sim/cockpit2/radios/actuators/"
G2 = "sim/cockpit/radios/gps2_"
VOL = {R + "com2_frequency_hz_833": 124910, R + "com2_standby_frequency_hz_833": 120910,
       R + "nav2_frequency_hz": 11710, R + "nav2_standby_frequency_hz": 11170,
       G2 + "dme_dist_m": 12.4, G2 + "obs_degm": 69, G2 + "dir_degt": 3,
       G2 + "dme_time_secs": 7.1, G2 + "hdef_dot": -1.3, G2 + "fromto": 1,
       G2 + "hdef_nm_per_dot": 0.4, G2 + "cdi_sensitivity": 1,
       "sim/flightmodel/position/mag_psi": 66, "sim/flightmodel/position/groundspeed": 54,
       "sim/cockpit2/gauges/indicators/ground_track_mag_pilot": 68.6,
       "sim/cockpit2/switches/avionics_power_on": 1, R + "transponder_code": 7000}


def page(valeurs=VOL, **spec):
    pg = make("gns430", {"type": "gns430", **spec})
    pg.sim_connected = True
    for ref, v in valeurs.items():
        pg.on_sim(ref, v, 0)
    return pg


def textes(trames):
    """Les textes dessinés (sans les espaces de remplissage)."""
    out = []
    for t in trames:
        if t[2] == ord("T"):
            out.append(t[4 + 9:-1].decode().strip())
    return out


class TestTrames(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(radar_card.effacer_page(0x001F), b"\xa5\x5aK\x02\x00\x1f\x1f")
        r = radar_card.rectangle(4, 250, 472, 26, 0xFFFF)
        self.assertEqual(r[:4], b"\xa5\x5aR\x0a")
        self.assertEqual(r[4:14], bytes([0, 4, 0, 250, 1, 0xD8, 0, 26, 0xFF, 0xFF]))
        t = radar_card.texte(10, 20, "vloc 2", 3, 0xFFFF, 0)
        self.assertEqual(t[4:13], bytes([0, 10, 0, 20, 3, 0xFF, 0xFF, 0, 0]))
        self.assertEqual(t[13:-1], b"VLOC 2")                 # majuscules : police de la carte

    def test_caractere_inconnu_et_longueur(self):
        self.assertEqual(radar_card.texte(0, 0, "a°b")[13:-1], b"A?B")
        with self.assertRaises(ValueError):
            radar_card.texte(0, 0, "X" * (radar_card.TEXTE_MAX + 1))
        self.assertLessEqual(len(radar_card.texte(0, 0, "X" * radar_card.TEXTE_MAX)) - 5, 64)

    def test_meme_police_que_la_carte(self):
        self.assertEqual("".join(police()), radar_card.CARACTERES)
        with open("arduino/radar_bae146/radar_bae146.ino") as f:
            inconnu = int(re.search(r"INCONNU = (\d+);", f.read()).group(1))
        self.assertEqual(radar_card.CARACTERES[inconnu], "?")


class TestValeurs(unittest.TestCase):
    def test_textes(self):
        self.assertEqual(p430.frequence_com(124910), "124.910")
        self.assertEqual(p430.frequence_com(None), "---.---")
        self.assertEqual(p430.frequence_nav(11710), "117.10")
        self.assertEqual(p430.distance(12.44), "12.4")
        self.assertEqual(p430.distance(123.6), "124")
        self.assertEqual(p430.angle(359.6), "000^")
        self.assertEqual(p430.angle(68.6), "069^")
        self.assertEqual(p430.vitesse(0), "0.0")
        self.assertEqual(p430.vitesse(104.96), "105")
        self.assertEqual(p430.duree(7.1), "07:06")             # minutes:secondes
        self.assertEqual(p430.duree(75), "01:15")              # heures:minutes
        self.assertEqual(p430.duree(None), "--:--")
        self.assertEqual(p430.pleine_echelle(0.8), "2.0")      # ENR (lu dans X-Plane)
        self.assertEqual(p430.pleine_echelle(0.4), "1.0")      # TERM
        self.assertEqual(p430.pleine_echelle(0.12), "0.3")     # APR
        self.assertEqual(p430.transpondeur(1200), "1200")
        self.assertEqual(p430.transpondeur(7), "0007")

    def test_page_en_vol(self):
        pg = page()
        pg.poll(1.0)
        vus = textes(pg.take_serial())
        for attendu in ("COM 2", "124.910", "120.910", "VLOC 2", "117.10", "111.70", "ENR",
                        "TO", "12.4", "069^", "105", "07:06", "GPS", "XPDR 7000",
                        "DIS", "DTK", "BRG", "GS", "TRK", "ETE"):
            self.assertIn(attendu, vus)
        self.assertEqual(pg.value, "COM2 124.910/120.910, VLOC2 117.10/111.70")

    def test_sans_point_actif_des_tirets(self):
        pg = page({**VOL, G2 + "fromto": 0})
        pg.poll(1.0)
        vus = textes(pg.take_serial())
        self.assertIn("--.-", vus)                             # DIS
        self.assertIn("--:--", vus)                            # ETE
        self.assertIn("069^", vus)                             # TRK reste
        self.assertNotIn("TO", vus)

    def test_premier_430(self):
        pg = page({R + "com1_frequency_hz_833": 118000, R + "com2_frequency_hz_833": 124910},
                  gps=1)
        self.assertIn("sim/cockpit/radios/gps_dme_dist_m", pg.sim_datarefs())
        self.assertIn(R + "HSI_source_select_pilot", pg.sim_datarefs())
        pg.poll(1.0)
        vus = textes(pg.take_serial())
        self.assertIn("COM 1", vus)
        self.assertIn("118.000", vus)
        self.assertTrue(any(t.startswith("COM2 124.910") for t in vus))   # le bandeau

    def test_sans_bandeau(self):
        pg = page(bandeau=False)
        self.assertNotIn(R + "transponder_code", pg.sim_datarefs())

    def test_gps_invalide(self):
        with self.assertRaises(ValueError):
            make("gns430", {"type": "gns430", "gps": 3})


class TestEnvois(unittest.TestCase):
    def test_seul_ce_qui_change_repart(self):
        pg = page()
        pg.poll(1.0)
        premier = pg.take_serial()
        self.assertEqual(premier[0][:3], b"\xa5\x5aK")          # page effacée d'abord
        pg.poll(1.05)                                          # trop tôt : rien
        self.assertEqual(pg.take_serial(), [])
        pg.poll(1.2)                                           # rien n'a changé
        self.assertEqual(pg.take_serial(), [])
        pg.on_sim("sim/flightmodel/position/groundspeed", 55, 1.2)
        pg.poll(1.4)
        self.assertEqual(textes(pg.take_serial()), ["107"])

    def test_aiguille_en_butee(self):
        pg = page({**VOL, G2 + "hdef_dot": 9.0})               # au-delà du bord : en butée
        pg.poll(1.0)
        e = Ecran()
        e.recevoir(b"".join(pg.take_serial()))
        bord = p430.CENTRE_CDI + p430.POINTS_CDI * p430.PAS_CDI
        self.assertEqual(e.pixels[30][bord], p430.VERT)

    def test_surbrillance_suit_le_bouton(self):
        pg = page()
        pg.poll(1.0)
        pg.take_serial()
        pg.on_sim("sim/cockpit/g430/g430_nav_com_sel[1]", 1, 1.0)   # bouton sur NAV
        pg.poll(1.2)
        self.assertEqual(sorted(textes(pg.take_serial())), ["111.70", "120.910"])

    def test_avionique_coupee_puis_remise(self):
        pg = page()
        pg.poll(1.0)
        pg.take_serial()
        pg.on_sim("sim/cockpit2/switches/avionics_power_on", 0, 1.0)
        pg.poll(1.2)
        self.assertEqual(pg.take_serial(), [radar_card.effacer_page(0)])
        pg.on_sim("sim/cockpit2/switches/avionics_power_on", 1, 1.2)
        pg.poll(1.4)
        self.assertIn("124.910", textes(pg.take_serial()))     # tout est redessiné

    def test_ecran_redemarre(self):
        pg = page()
        pg.poll(1.0)
        n = len(pg.take_serial())
        pg.reset_display()                                     # carte rouverte par le moteur
        pg.poll(1.01)
        self.assertEqual(len(pg.take_serial()), n)

    def test_x_plane_absent(self):
        pg = page()
        pg.sim_connected = False
        pg.poll(1.0)
        self.assertIn("X-PLANE ?", textes(pg.take_serial()))


class TestAiguille(unittest.TestCase):
    def test_seule_l_aiguille_est_repeinte(self):
        pg = page({**VOL, G2 + "hdef_dot": 0.0})               # au centre, sur le repère
        pg.poll(1.0)
        e = Ecran()
        e.recevoir(b"".join(pg.take_serial()))
        self.assertEqual(e.pixels[20][p430.CENTRE_CDI], p430.VERT)
        pg.on_sim(G2 + "hdef_dot", 1.0, 1.0)                   # 1 sur 2,5 : 2 points sur 5
        pg.poll(1.2)
        trames = pg.take_serial()
        self.assertEqual(len(trames), 3)                       # effacer, repère, aiguille
        e.recevoir(b"".join(trames))
        self.assertEqual(e.pixels[20][p430.CENTRE_CDI], p430.BLANC)      # repère revenu
        self.assertEqual(e.pixels[20][p430.CENTRE_CDI + 2], p430.NOIR)
        self.assertEqual(e.pixels[20][p430.CENTRE_CDI + 2 * p430.PAS_CDI], p430.VERT)
        pg.on_sim(G2 + "fromto", 0, 1.2)                       # plus de point actif
        pg.poll(1.4)
        e.recevoir(b"".join(pg.take_serial()))
        self.assertEqual(e.pixels[30][p430.CENTRE_CDI + 2 * p430.PAS_CDI], p430.NOIR)
        self.assertEqual(e.pixels[21][p430.CENTRE_CDI + 2 * p430.PAS_CDI], p430.CYAN)  # point


class TestEcranSimule(unittest.TestCase):
    def test_page_dessinee(self):
        pg = page()
        pg.poll(1.0)
        e = Ecran()
        e.recevoir(b"".join(pg.take_serial()))                 # format et sommes vérifiés
        self.assertTrue(e.page)
        self.assertEqual(e.pixels[2][2], p430.FOND)
        self.assertEqual(e.pixels[160][8], p430.FOND)          # pas de surbrillance sur NAV
        self.assertEqual(e.pixels[64][100], p430.CYAN)         # surbrillance sur COM
        chiffres = {e.pixels[y][x] for y in range(66, 87) for x in range(10, 136)}
        self.assertEqual(chiffres, {p430.CYAN, p430.NOIR})     # en noir sur cyan : lisible
        e.recevoir(radar_card.parametres(50))                  # une trame du radar : retour
        self.assertFalse(e.page)


class TestProfil(unittest.TestCase):
    def test_c172(self):
        c = config.load("config/avions/c172")
        self.assertEqual(c.cards["radar"].product, "SERIE")
        self.assertEqual(c.instruments["gns430"].card, "radar")
        self.assertEqual(c.instruments["gns430"].controls["page"].type, "gns430")


if __name__ == "__main__":
    unittest.main()
