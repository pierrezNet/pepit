"""Page Cartes : le profil où l'assistant écrit est affiché en tête de page."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
