"""Avant / après d'un texte (logic/diff.py), sans Qt."""

import unittest

from pepit.logic import diff
from pepit.logic.diff import AJOUT, PAREIL, RETRAIT


class TestDiff(unittest.TestCase):
    def test_ajout_d_un_fichier(self):
        self.assertEqual(diff.ajout("a: 1\nb: 2\n"), [(AJOUT, "a: 1"), (AJOUT, "b: 2")])
        self.assertEqual(diff.lignes(None, "x"), [(AJOUT, "x")])

    def test_modification(self):
        avant = "manettes:\n  ralenti: 0.7\n  off: 0.8\n"
        apres = "manettes:\n  ralenti: 0.68\n  off: 0.8\n  plein: 0.03\n"
        self.assertEqual(diff.lignes(avant, apres), [
            (PAREIL, "manettes:"), (RETRAIT, "  ralenti: 0.7"), (AJOUT, "  ralenti: 0.68"),
            (PAREIL, "  off: 0.8"), (AJOUT, "  plein: 0.03")])

    def test_retrait_et_rien(self):
        self.assertEqual(diff.lignes("a\nb\n", "a\n"), [(PAREIL, "a"), (RETRAIT, "b")])
        self.assertEqual(diff.lignes("a\n", "a\n"), [(PAREIL, "a")])
        self.assertEqual(diff.lignes("", ""), [])

    def test_contexte(self):
        avant = "\n".join(f"l{i}" for i in range(10))
        apres = avant.replace("l5", "L5")
        self.assertEqual(diff.lignes(avant, apres, contexte=1), [
            (PAREIL, "…"), (PAREIL, "l4"), (RETRAIT, "l5"), (AJOUT, "L5"), (PAREIL, "l6"),
            (PAREIL, "…")])
        self.assertEqual(diff.lignes(avant, avant, contexte=2), [])     # rien ne change


if __name__ == "__main__":
    unittest.main()
