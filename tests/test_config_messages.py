"""Messages d'erreur de la configuration : dire quel fichier et quoi corriger."""

import os
import tempfile
import unittest

from pepit.logic import config


class TestCarteNonDeclaree(unittest.TestCase):
    def test_message(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "materiel.yaml"), "w") as f:
                f.write("cartes:\n  nano: {produit: PEPIT-GENERIQUE}\n")
            with open(os.path.join(d, "radio.yaml"), "w") as f:
                f.write("instruments:\n  radio:\n    carte: d1\n    commandes: {}\n")
            with self.assertRaises(config.ConfigError) as e:
                config.load(d)
        texte = str(e.exception)
        self.assertTrue(texte.startswith("radio.yaml, instrument radio : carte 'd1'"))
        self.assertIn("Cartes déclarées : nano", texte)
        self.assertIn("materiel.yaml", texte)


class TestFichierEnCause(unittest.TestCase):
    """L'erreur porte le fichier en cause et sa ligne : la fenêtre propose de l'ouvrir."""

    def charger(self, fichiers):
        with tempfile.TemporaryDirectory() as d:
            for nom, texte in fichiers.items():
                with open(os.path.join(d, nom), "w") as f:
                    f.write(texte)
            with self.assertRaises(config.ConfigError) as e:
                config.load(d)
            err = e.exception
            return (os.path.relpath(err.fichier, d) if err.fichier else None), err.ligne

    MATERIEL = "cartes:\n  nano: {produit: PEPIT-GENERIQUE}\n"

    def test_commande_mal_ecrite(self):
        manettes = ("instruments:\n"
                    "  manettes:\n"
                    "    carte: nano\n"
                    "    commandes:\n"
                    "      gaz: {type: interrupteur, entree: 2, commande_on: a/b}\n"
                    "      melange:\n"
                    "        type: manette_gaz2\n")
        self.assertEqual(self.charger({"materiel.yaml": self.MATERIEL, "manettes.yaml": manettes,
                                       "radio.yaml": "instruments: {}\n"}),
                         ("manettes.yaml", 7))

    def test_yaml_invalide(self):
        self.assertEqual(self.charger({"materiel.yaml": self.MATERIEL,
                                       "radio.yaml": "instruments:\n  radio: [\n"}),
                         ("radio.yaml", 3))

    def test_carte_inconnue(self):
        self.assertEqual(self.charger({"materiel.yaml": "cartes:\n  x: {produit: ZZZ}\n",
                                       "radio.yaml": "instruments:\n  r: {carte: x}\n"}),
                         ("materiel.yaml", 2))

    def test_section_inconnue(self):
        self.assertEqual(self.charger({"materiel.yaml": self.MATERIEL,
                                       "radio.yaml": "instrument: {}\n"}),
                         ("radio.yaml", 1))


if __name__ == "__main__":
    unittest.main()
