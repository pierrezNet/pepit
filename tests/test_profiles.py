"""Profils d'avion choisis selon l'avion chargé, et lancement d'X-Plane (sans X-Plane)."""

import os
import tempfile
import unittest

from pepit.logic import config, profiles
from pepit.sim import launcher


class TestCodes(unittest.TestCase):
    def test_formes_acceptees(self):
        self.assertEqual(config.aircraft_codes("b738"), ("B738",))
        self.assertEqual(config.aircraft_codes(["B461", "B462"]), ("B461", "B462"))
        self.assertEqual(config.aircraft_codes(None), ())

    def test_refus(self):
        for bad in (["B4 62"], "B46200", 146, [None]):
            with self.assertRaises(config.ConfigError):
                config.aircraft_codes(bad)

    def test_tous_les_profils_se_chargent(self):
        """Chaque profil du dépôt (exemples compris) se charge sans erreur : un exemple cassé
        par une évolution de Pepit se voit ici, pas chez l'utilisateur."""
        for p in profiles.list_profiles():
            with self.subTest(profil=p.name):
                config.load(os.path.join(profiles.ROOT, p.path))

    def test_profils_du_depot(self):
        found = {p.name: p.aircraft for p in profiles.list_profiles()}
        self.assertIn("B462", found["bae146-jf"])
        self.assertEqual(found["b738-laminar"], ("B738",))
        self.assertEqual(found["rj85-simule"], ())                 # sans simulateur
        self.assertEqual(config.load("config/avions/bae146-jf").sim["aircraft"],
                         ("B461", "B462", "B463"))


class TestChoix(unittest.TestCase):
    def setUp(self):
        self.list = [profiles.Profile("config/avions/bae146-jf", "bae146-jf", ("B461", "B462")),
                     profiles.Profile("config/avions/b738-laminar", "b738-laminar", ("B738",))]

    def test_avion_connu(self):
        self.assertEqual(profiles.profile_for("B462", self.list).name, "bae146-jf")
        self.assertEqual(profiles.profile_for("b738", self.list).name, "b738-laminar")

    def test_avion_sans_profil(self):
        self.assertIsNone(profiles.profile_for("C172", self.list))
        self.assertIsNone(profiles.profile_for("", self.list))

    def test_meme_dossier(self):
        self.assertTrue(profiles.same("config/avions/bae146-jf/", "config/avions/bae146-jf"))
        self.assertFalse(profiles.same("config/avions/bae146-jf", "config/avions/b738-laminar"))


class TestLanceur(unittest.TestCase):
    def test_processus_trouve_par_son_nom(self):
        with tempfile.TemporaryDirectory() as proc:
            for pid, comm in (("12", "bash"), ("345", "X-Plane-x86_64"), ("self", "x")):
                os.makedirs(os.path.join(proc, pid))
                with open(os.path.join(proc, pid, "comm"), "w") as f:
                    f.write(comm + "\n")
            self.assertTrue(launcher.running("/home/x/X-Plane 12/X-Plane-x86_64", proc))
            self.assertFalse(launcher.running("/opt/autre/Simulateur", proc))
            self.assertFalse(launcher.running("", proc))

    def test_executable_absent(self):
        with self.assertRaises(OSError):
            launcher.launch("/nulle/part/X-Plane-x86_64")
        self.assertFalse(launcher.usable(""))


class TestCreer(unittest.TestCase):
    def test_profil_d_un_avion(self):
        import os
        import tempfile
        from pepit.logic import config
        with tempfile.TemporaryDirectory() as r:
            os.makedirs(os.path.join(r, "config", "avions", "exemple-nano"))
            open(os.path.join(r, "config", "avions", "exemple-nano", "sim.yaml"), "w").write("{}\n")
            open(os.path.join(r, "config", "materiel.yaml"), "w").write("cartes: {}\n")
            chemin = profiles.creer("c172", root=r)
            self.assertEqual(chemin, os.path.join("config", "avions", "c172"))
            self.assertEqual(config.load(os.path.join(r, chemin)).sim["aircraft"], ("C172",))
            liste = profiles.list_profiles(root=r)
            self.assertEqual([(p.name, profiles.exemple(p)) for p in liste],
                             [("c172", False), ("exemple-nano", True)])
            self.assertEqual(profiles.profile_for("C172", liste).name, "c172")
            with self.assertRaisesRegex(ValueError, "existe déjà"):
                profiles.creer("C172", root=r)
            with self.assertRaisesRegex(ValueError, "OACI"):
                profiles.creer("Cessna 172", root=r)


if __name__ == "__main__":
    unittest.main()
