"""Copie de l'écran du radar (hw/radar_miroir.py) : mêmes constantes et même police que le
programme de la carte, dessin des trames, rejeu de l'écran actuel."""

import re
import unittest
from pathlib import Path

from pepit.hw import radar_card as carte
from pepit.hw import radar_miroir as m
from pepit.logic.page_gns430 import Gns430Page
from pepit.logic.weather_radar import WeatherRadar

ARDUINO = Path(__file__).resolve().parent.parent / "arduino" / "radar_bae146"


def couleur_du_programme(nom):
    ino = (ARDUINO / "radar_bae146.ino").read_text()
    r, g, b = re.search(rf"\b{nom} = rgb\((\d+), (\d+), (\d+)\)", ino).groups()
    return carte.rgb(int(r), int(g), int(b))


def pixels(ecran, couleur):
    return sum(1 for p in ecran.pixels if p == couleur)


class TestCommeLaCarte(unittest.TestCase):
    def test_police_identique(self):
        h = (ARDUINO / "police.h").read_text()
        lignes = re.findall(r"\{((?:0x[0-9A-F]{2},? ?){7})\}", h)
        police = tuple(tuple(int(x, 16) for x in l.replace(" ", "").split(",") if x)
                       for l in lignes)
        self.assertEqual(police, m.POLICE)
        caracteres = re.search(r'CARACTERES\[\] = "([^"]*)"', h).group(1)
        self.assertEqual(caracteres, carte.CARACTERES)

    def test_couleurs_identiques(self):
        for nom in ("ARC", "TEXTE_ARC", "VERT", "JAUNE", "ROUGE", "MAGENTA", "BLANC", "CYAN",
                    "GRIS"):
            self.assertEqual(getattr(m, nom), couleur_du_programme(nom), nom)

    def test_geometrie_identique(self):
        ino = (ARDUINO / "radar_bae146.ino").read_text()
        self.assertIn(f"CX = {m.CX}, CY = {m.CY}, RAYON = {m.RAYON}", ino)


class TestDessin(unittest.TestCase):
    def test_au_demarrage_pepit_absent(self):
        e = m.EcranRadar()
        self.assertEqual(e.pixel(m.CX, m.CY - 10), m.BLANC)            # l'avion
        self.assertGreater(pixels(e, m.ARC), 500)                       # arcs et bords
        self.assertGreater(pixels(e, m.GRIS), 50)                       # « PEPIT ? »

    def test_parametres_puis_echos_puis_effacer(self):
        e = m.EcranRadar()
        e.recevoir(carte.parametres(50, "wx", 2.0))
        self.assertEqual(pixels(e, m.GRIS), 0)                          # légende remplacée
        self.assertGreater(pixels(e, m.CYAN), 50)                       # portée, tilt
        niveaux = [0] * carte.COLONNES
        niveaux[60] = 3                                                 # droit devant
        e.recevoir(carte.ligne(30, niveaux))
        self.assertEqual(e.pixel(60 * 4 + 1, 30 * 4 + 1), m.ROUGE)
        self.assertEqual(e.niveaux[30][60], 3)
        e.recevoir(carte.effacer())
        self.assertEqual(e.pixel(60 * 4 + 1, 30 * 4 + 1), m.NOIR)

    def test_somme_fausse_ignoree(self):
        e = m.EcranRadar()
        t = bytearray(carte.parametres(50, "wx"))
        t[-1] ^= 0xFF
        avant = e.version
        e.recevoir(bytes(t))
        self.assertEqual(e.version, avant)

    def test_mode_off_ecran_noir(self):
        e = m.EcranRadar()
        e.recevoir(carte.parametres(50, "arret"))
        self.assertEqual(pixels(e, m.NOIR), m.LARGEUR * m.HAUTEUR)

    def test_page_puis_retour_au_radar(self):
        e = m.EcranRadar()
        e.recevoir(carte.effacer_page(0x1010))
        e.recevoir(carte.rectangle(10, 10, 20, 5, m.VERT))
        e.recevoir(carte.texte(100, 100, "COM 1", 2, m.BLANC, 0x1010))
        self.assertTrue(e.page)
        self.assertEqual(e.pixel(15, 12), m.VERT)
        self.assertGreater(pixels(e, m.BLANC), 30)
        e.recevoir(carte.parametres(50, "wx"))                          # le radar reprend
        self.assertFalse(e.page)
        self.assertEqual(pixels(e, 0x1010), 0)


class TestRejeu(unittest.TestCase):
    def test_copie_demandee_tard_comme_suivie_depuis_le_debut(self):
        a = WeatherRadar("image", portee=40)
        suivie = a.miroir()
        a.essai = True
        a.poll(10.0)
        b = WeatherRadar("image", portee=40)
        b.essai = True
        b.poll(10.0)
        self.assertEqual(b.miroir().octets(), suivie.octets())
        self.assertGreater(pixels(suivie, m.MAGENTA), 100)              # la mire

    def test_page_gns430(self):
        g = Gns430Page("page")
        copie = g.miroir()                                  # suivie depuis le début
        g.essai = True
        g.poll(0.0)
        tardive = Gns430Page("page")
        tardive.essai = True
        tardive.poll(0.0)
        self.assertTrue(copie.page)
        self.assertEqual(copie.octets(), tardive.miroir().octets())


if __name__ == "__main__":
    unittest.main()
