"""Sentinelle des lenteurs : un blocage du fil de l'interface est noté, avec où il bloquait."""

import tempfile
import threading
import time
import unittest
from pathlib import Path

from pepit.app.lenteurs import Sentinelle, dernieres


def calcul_trop_long():
    time.sleep(0.6)


class TestSentinelle(unittest.TestCase):
    def test_blocage_note(self):
        with tempfile.TemporaryDirectory() as d:
            journal = Path(d, "lenteurs.log")
            s = Sentinelle(journal, seuil=0.2)
            s.battre()
            threading.Thread(target=s._veiller, daemon=True).start()
            calcul_trop_long()                     # le fil principal ne bat plus
            s.battre()
            time.sleep(0.3)
            s.arreter()
            texte = journal.read_text()
            self.assertIn("interface bloquée", texte)
            self.assertIn("calcul_trop_long", texte)       # où il était coincé
            self.assertEqual(len(dernieres(fichier=journal)), 1)

    def test_rien_sans_blocage(self):
        with tempfile.TemporaryDirectory() as d:
            journal = Path(d, "lenteurs.log")
            s = Sentinelle(journal, seuil=0.2)
            threading.Thread(target=s._veiller, daemon=True).start()
            for _ in range(5):
                s.battre()
                time.sleep(0.05)
            s.arreter()
            self.assertFalse(journal.exists())


class TestDebut(unittest.TestCase):
    def test_resume_des_petits_blocages(self):
        with tempfile.TemporaryDirectory() as d:
            journal = Path(d, "lenteurs.log")
            Sentinelle(journal).noter_debut([(0.2, "pile A\n"), (0.4, "pile B\n"),
                                             (0.3, "pile C\n")])
            texte = journal.read_text()
            self.assertIn("3 petit(s) blocage(s)", texte)
            self.assertLess(texte.index("pile B"), texte.index("pile C"))   # le plus long d'abord


class TestChrono(unittest.TestCase):
    def test_demarrage_lent_note(self):
        from pepit.app.lenteurs import Chrono
        with tempfile.TemporaryDirectory() as d:
            journal = Path(d, "lenteurs.log")
            c = Chrono(debut=time.monotonic() - 3.0, fichier=journal)
            c.etape("page Simulateur")
            time.sleep(0.01)
            c.etape("page Cartes")
            self.assertTrue(c.fin())
            texte = journal.read_text()
            self.assertIn("démarrage en 3.0 s", texte)
            self.assertIn("la plus longue : page Simulateur", texte)
            rapide = Chrono(fichier=Path(d, "autre.log"))
            rapide.etape("tout")
            self.assertFalse(rapide.fin())


if __name__ == "__main__":
    unittest.main()
