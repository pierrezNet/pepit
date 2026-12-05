"""Messages d'erreur de la configuration : dire quel fichier et quoi corriger."""

import os
import tempfile
import unittest

from pepit.logic import config


class TestCarteNonDeclaree(unittest.TestCase):
    def test_message(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "materiel.yaml"), "w") as f:
                f.write("cards:\n  nano: {product: PEPIT-GENERIQUE}\n")
            with open(os.path.join(d, "radio.yaml"), "w") as f:
                f.write("instruments:\n  radio:\n    card: d1\n    controls: {}\n")
            with self.assertRaises(config.ConfigError) as e:
                config.load(d)
        texte = str(e.exception)
        self.assertTrue(texte.startswith("radio.yaml, instrument radio : carte 'd1'"))
        self.assertIn("Cartes déclarées : nano", texte)
        self.assertIn("materiel.yaml", texte)


if __name__ == "__main__":
    unittest.main()
