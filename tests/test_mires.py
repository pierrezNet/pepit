"""Mires d'essai : tout écran et toute jauge en a une, que la page Simulateur envoie au
matériel même sans X-Plane (Control.ESSAI, Control.essai). Un type d'écran ou de jauge
ajouté sans sa mire fait échouer TestRegle."""

import unittest

from pepit.hw import fdbus
from pepit.logic import cdu_essai, config, controls, sommaire
from pepit.logic.dme_indicator import DmeIndicator
from pepit.logic.gauges import Gauge, chiffres_cadran
from pepit.logic.iocp_lookup import IocpLookup
from pepit.logic.iocp_outputs import IocpOutputs
from pepit.logic.lcd_text import LcdText
from pepit.logic.ufmc_screen import UfmcScreen
from pepit.logic.weather_radar import WeatherRadar

# écrans et afficheurs du sommaire, plus l'écran LCD des Nano (rangé avec ses encodeurs)
AVEC_MIRE = sommaire.TYPES[sommaire.ECRANS] | sommaire.TYPES[sommaire.AFFICHEURS] | {"lcd_text"}

VS = fdbus.Calibration({-5000: 0, -1000: 93, 0: 133, 1000: 169, 5000: 255}, 2,
                       "Vitesse verticale", "ft/min")


class TestRegle(unittest.TestCase):
    def test_tout_ecran_et_toute_jauge_a_sa_mire(self):
        types = controls.types()
        for t in sorted(AVEC_MIRE):
            self.assertIn(t, types, f"type {t} inconnu des commandes")
            self.assertTrue(types[t].ESSAI, f"{t} : pas de mire (ESSAI, essai)")

    def test_les_autres_n_en_ont_pas(self):
        for t, cls in controls.types().items():
            if t not in AVEC_MIRE:
                self.assertIsNone(cls.ESSAI, t)

    def test_profil_du_146_toutes_les_mires_possibles(self):
        cockpit = config.load("config/avions/bae146-jf")
        for inst in cockpit.instruments.values():
            for nom, c in inst.controls.items():
                if c.type in AVEC_MIRE:
                    self.assertIsNone(c.sans_essai, f"{inst.id}.{nom}")


class TestMires(unittest.TestCase):
    def test_radar_sans_x_plane(self):
        r = WeatherRadar("image", portee=40)
        r.take_serial()
        self.assertIsNone(r.poll(5.0))                      # sans X-Plane : rien
        r.essai = True
        self.assertIsNotNone(r.poll(6.0))
        trames = r.take_serial()
        self.assertEqual([t[2] for t in trames[:2]], [ord("E"), ord("P")])
        self.assertEqual(trames[1][4:6], b"\xff\xff")       # portée « TEST »
        self.assertGreater(len(trames), 40)                  # les lignes de la mire
        self.assertFalse(r.wants_radar)
        r.essai = False
        self.assertEqual([t[2] for t in r.take_serial()], [ord("E"), ord("P")])

    def test_radar_mire_visible_bouton_sur_off(self):
        r = WeatherRadar("image", bouton_mode="mode", modes={0: "arret", 2: "wx"})
        r.on_sim("mode", 0, 0)
        r.essai = True
        self.assertEqual(r.take_serial()[-1][6], 2)          # mode WX dans la trame P

    def test_jauge_balaye_les_reperes_sans_module(self):
        g = Gauge("vs", "Vitesse verticale")
        g.resolve({(251, 1): VS})
        self.assertEqual(g.position_voulue, 133)             # repos : 0 ft/min
        g.essai = True
        vues = []
        for k in range(10):
            g.poll(100.0 + 1.5 * k)
            vues.append(g.position_voulue)
        self.assertEqual(vues[:9], [0, 93, 133, 169, 255, 169, 133, 93, 0])
        g.essai = False
        self.assertEqual(g.position_voulue, 133)

    def test_jauge_cadran(self):
        g = Gauge("vs", "Vitesse verticale", course=300)
        g.resolve({(251, 1): VS})
        cadran = g.cadran()
        echelle = cadran.echelles["jauge"]
        self.assertEqual([a for _v, a in echelle["points"]][0], -150)
        self.assertEqual([a for _v, a in echelle["points"]][-1], 150)
        self.assertEqual([t for _a, t in echelle["chiffres"]], ["−5", "−1", "0", "1", "5"])
        e = g.etat_cadran(cadran)
        self.assertAlmostEqual(e["aiguilles"][0][0], -150 + 133 / 255 * 300)
        self.assertEqual(chiffres_cadran([0, 18, 33]), ({0: "0", 18: "18", 33: "33"}, ""))
        with self.assertRaises(ValueError):
            Gauge("vs", "x", course=0)

    def test_jauge_tournee(self):
        g = Gauge("vs", "Vitesse verticale", rotation=-90)      # IVSI : zéro à 9 heures
        g.resolve({(251, 1): VS})
        cadran = g.cadran()
        zero = dict(cadran.echelles["jauge"]["points"])[0]
        self.assertAlmostEqual(zero, -135 + 133 / 255 * 270 - 90)
        self.assertAlmostEqual(g.etat_cadran(cadran)["aiguilles"][0][0], zero)

    def test_dme(self):
        d = DmeIndicator("dme")
        d.essai = True
        self.assertEqual(d.fields()[:2], (188.8, "8888"))

    def test_iocp_valeurs_d_essai(self):
        o = IocpOutputs("cap", {230: "cap", 231: "roulis"}, echelle=10, essai={230: 45})
        o.on_sim("cap", 90, 0)
        o.take_values()
        o.essai = True
        self.assertEqual(o.take_values(), {230: 450})
        o.on_sim("cap", 91, 1)                               # la mire garde la carte
        self.assertEqual(o.take_values(), {})
        o.essai = False
        self.assertEqual(o.take_values(), {230: 910})
        self.assertIsNotNone(IocpOutputs("x", {1: "a"}).sans_essai)
        with self.assertRaises(ValueError):
            IocpOutputs("x", {1: "a"}, essai={2: 5})

    def test_iocp_premiere_page_du_livret(self):
        livret = IocpLookup("livret", "masse", {"page": 210, "vr": 211},
                            {30000: {"vr": 111}, 27000: {"vr": 104}})
        livret.essai = True
        self.assertEqual(livret.take_values(), {210: 27000, 211: 104})
        livret.on_sim("masse", 29000, 0)
        self.assertEqual(livret.take_values(), {})
        livret.essai = False
        self.assertEqual(livret.take_values(), {210: 30000, 211: 111})

    def test_lcd(self):
        lcd = LcdText("ecran", ["{a:7.3f}"], valeurs={"a": "x"})
        lcd.essai = True
        lcd.poll(0)
        self.assertEqual(lcd.texte[0].strip(), "8888888")

    def test_ufmc_page_d_essai(self):
        u = UfmcScreen("ecran")
        u.essai = True
        self.assertEqual(u.lines(), cdu_essai.page(u.columns, u.rows))
        self.assertIsNotNone(u.poll(0))


class TestMoteur(unittest.TestCase):
    def test_carte_absente_trames_pas_entassees(self):
        from pepit.logic.engine import Engine
        cockpit = config.parse({
            "cards": {"radar": {"product": "SERIE", "usb": "2341:0042"}},
            "instruments": {"radar": {"card": "radar",
                                      "controls": {"image": {"type": "weather_radar"}}}},
        })
        e = Engine(cockpit)
        try:
            r = cockpit.instruments["radar"].controls["image"]
            r.essai = True
            r.poll(1.0)
            e.push_serial()
            self.assertEqual(r._trames, [])
        finally:
            e.close()


if __name__ == "__main__":
    unittest.main()
