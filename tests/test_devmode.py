"""Mode développement : un YAML modifié est signalé (pour recharger le profil) sans
relancer Pepit ; les réglages d'écran, écrits par Pepit en continu, sont ignorés."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pepit import devmode


class TestYamlWatch(unittest.TestCase):
    def test_changements(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "config" / "avions" / "x").mkdir(parents=True)
            profil = root / "config" / "avions" / "x" / "assignations.yaml"
            ecrans = root / "config" / "ecrans.yaml"
            profil.write_text("a: 1\n")
            ecrans.write_text("b: 1\n")
            with mock.patch.object(devmode, "ROOT", root):
                w = devmode.YamlWatch()
                self.assertEqual(w.changes(), [])
                time.sleep(0.01)
                profil.write_text("a: 2\n")
                ecrans.write_text("b: 2\n")
                os.utime(profil)
                changes = w.changes()
                self.assertEqual([f for f, _t in changes],
                                 ["config/avions/x/assignations.yaml"])
                self.assertEqual(changes[0][1], profil.stat().st_mtime_ns)
                self.assertEqual(w.changes(), [])                       # déjà signalé


if __name__ == "__main__":
    unittest.main()
