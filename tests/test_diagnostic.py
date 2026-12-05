"""Rapport de diagnostic : contenu, rien de personnel."""

import unittest
from pathlib import Path

from pepit import diagnostic


class TestRapport(unittest.TestCase):
    def test_contenu(self):
        maison = str(Path.home())
        d = diagnostic.Donnees(
            profil="config/avions/ma-radio", erreur_profil=f"{maison}/Pepit/x.yaml, ligne 3",
            etat_cartes={"nano": "connectée (/dev/ttyUSB0, port 1-14)"}, sim_connecte=True,
            avion="C172",
            detectees=[("Wemos D1 mini (programme générique Pepit)", "1-14", "/dev/ttyUSB0",
                        {"version": "2", "ecran": "st7920", "entrees": [0, 2, 12, 13, 14]})],
            usb=[("USB2.0-Ser!", "1a86:7523", "1-14", "ok", "ttyUSB0 ok")],
            journal=["12:00:02  b", "12:00:01  a"])
        texte = diagnostic.rapport(d, env=[("Pepit", "0.1.0")])
        self.assertIn("- Pepit : 0.1.0", texte)
        self.assertIn("ERREUR de configuration : ~/Pepit/x.yaml", texte)
        self.assertNotIn(maison, texte)
        self.assertIn("X-Plane : connecté, avion C172", texte)
        self.assertIn("programme v2, écran st7920, entrées 0,2,12-14", texte)
        self.assertIn("USB2.0-Ser! (1a86:7523) [prise 1-14] accès ok", texte)
        self.assertLess(texte.index("12:00:01  a"), texte.index("12:00:02  b"))   # dans l'ordre

    def test_vide(self):
        texte = diagnostic.rapport(diagnostic.Donnees(), env=[])
        self.assertIn("aucun profil chargé", texte)
        self.assertIn("- aucune", texte)

    def test_environnement(self):
        env = dict(diagnostic.environnement())
        self.assertIn("clone git", env["Pepit"])
        self.assertNotIn(str(Path.home()), " ".join(env.values()))


if __name__ == "__main__":
    unittest.main()
