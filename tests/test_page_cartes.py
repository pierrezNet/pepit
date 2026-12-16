"""Page Cartes : le profil où l'assistant écrit est affiché en tête de page ; les trames
vers la carte partent par la file d'envoi, sans figer l'interface."""

import os
import queue
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pepit.hw import mastercard  # noqa: E402
from pepit.hw.cards import MASTERCARD  # noqa: E402
from pepit.hw.hidraw import HidInfo  # noqa: E402
from pepit.hw.manager import Detected  # noqa: E402

APP = QApplication.instance() or QApplication([])


class Concentrateur:
    present, cards = [], {}

    def refresh(self):
        return []


class Contexte:
    def __init__(self, profil):
        self._profil, self.changements = profil, 0

    def profil(self):
        return self._profil

    def changer_profil(self):
        self.changements += 1

    def relais(self):
        return []


class TestProfilAffiche(unittest.TestCase):
    def test_profil_et_lien(self):
        from pepit.gui.app import MainWindow
        ctx = Contexte(("c172", ("C172",), ""))
        w = MainWindow(Concentrateur(), ctx)
        self.assertTrue(w.profil.isVisibleTo(w))
        self.assertIn("Profil : <b>c172</b> (C172)", w.profil.text())
        w.profil.linkActivated.emit("changer")             # → page Simulateur
        self.assertEqual(ctx.changements, 1)
        ctx._profil = ("c172", (), "melange : type inconnu")
        w.maj_profil()
        self.assertIn("invalide", w.profil.text())

    def test_sans_application(self):
        from pepit.gui.app import MainWindow
        w = MainWindow(Concentrateur(), None)              # page ouverte seule : pas de profil
        self.assertFalse(w.profil.isVisibleTo(w))



def attendre(ms):
    boucle = QEventLoop()
    QTimer.singleShot(ms, boucle.quit)
    boucle.exec()


class FausseCarte:
    name = "IO32 d'essai"
    t0 = 0.0
    type = MASTERCARD

    def __init__(self, casse=False):
        self.ecrits, self.casse = [], casse

    def write(self, trame):
        if self.casse:
            raise OSError("carte débranchée")
        self.ecrits.append((trame, time.monotonic()))

    def listen(self):
        return queue.Queue()

    def unlisten(self, _q):
        pass


class FauxConcentrateur:
    def __init__(self, carte):
        self.carte = carte

    def open(self, _detected):
        return self.carte

    def drivers(self, _carte):
        return set()


class TestPageCartes(unittest.TestCase):
    def page(self, carte):
        from pepit.gui.carte import CardView
        info = HidInfo("/dev/hidraw99", "USB32I04AD", "USB32I04AD", "EFDE", "1-1", "0000:0000")
        page = CardView(Detected(info, MASTERCARD), FauxConcentrateur(carte))
        page.start()
        self.addCleanup(page.stop)
        return page

    def test_toutes_les_sorties_sans_bloquer(self):
        carte = FausseCarte()
        page = self.page(carte)
        debut = time.monotonic()
        page._set_all(True)
        self.assertLess(time.monotonic() - debut, 0.03)      # plus de time.sleep
        attendre(400)
        attendu = [r for _s, r in mastercard.MasqueSorties().tout(
            [c.number for c in page.out_cells], True)]
        self.assertEqual([t for t, _ in carte.ecrits], attendu)
        instants = [i for _, i in carte.ecrits]
        self.assertTrue(all(b - a >= 0.055 for a, b in zip(instants, instants[1:])))

    def test_carte_debranchee_une_erreur(self):
        page = self.page(FausseCarte(casse=True))
        page._set_all(True)
        attendre(100)
        erreurs = [page.log.item(i).text() for i in range(page.log.count())
                   if "ERREUR" in page.log.item(i).text()]
        self.assertEqual(erreurs, ["ERREUR écriture impossible : carte débranchée"])


if __name__ == "__main__":
    unittest.main()
