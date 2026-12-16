"""File d'envoi des pages de banc : trames espacées sans figer l'interface."""

import time
import unittest

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from pepit.gui.envoi import FileEnvoi

APP = QApplication.instance() or QApplication([])


def attendre(ms):
    boucle = QEventLoop()
    QTimer.singleShot(ms, boucle.quit)
    boucle.exec()


class TestFileEnvoi(unittest.TestCase):
    def setUp(self):
        self.ecrits, self.erreurs = [], []
        self.f = FileEnvoi(lambda t: self.ecrits.append((t, time.monotonic())),
                           self.erreurs.append, ecart=0.05)

    def test_premiere_tout_de_suite_puis_espacees(self):
        debut = time.monotonic()
        self.f.envoyer(b"a", b"b", b"c")
        self.assertEqual([t for t, _ in self.ecrits], [b"a"])   # rien ne bloque l'appelant
        self.assertLess(time.monotonic() - debut, 0.02)
        attendre(200)
        self.assertEqual([t for t, _ in self.ecrits], [b"a", b"b", b"c"])
        instants = [i for _, i in self.ecrits]
        self.assertTrue(all(b - a >= 0.045 for a, b in zip(instants, instants[1:])))

    def test_ordre_garde_entre_deux_envois(self):
        self.f.envoyer(b"1", b"2")
        self.f.envoyer(b"3")
        attendre(200)
        self.assertEqual([t for t, _ in self.ecrits], [b"1", b"2", b"3"])

    def test_ensuite_apres_l_ecart(self):
        appels = []
        self.f.envoyer(b"adresse", ecart=0.1, ensuite=lambda: appels.append(time.monotonic()))
        self.assertEqual(appels, [])
        attendre(250)
        self.assertEqual(len(appels), 1)
        self.assertGreaterEqual(appels[0] - self.ecrits[0][1], 0.095)

    def test_erreur_signalee_une_fois_et_file_videe(self):
        def casse(_t):
            raise OSError("carte débranchée")
        f = FileEnvoi(casse, self.erreurs.append, ecart=0.01)
        suite = []
        f.envoyer(b"a", b"b", ensuite=lambda: suite.append(1))
        attendre(80)
        self.assertEqual(self.erreurs, ["écriture impossible : carte débranchée"])
        self.assertEqual(suite, [])
        self.assertEqual(f.en_attente, 0)


if __name__ == "__main__":
    unittest.main()
