"""Thème de l'interface : comme le système, clair ou sombre."""

import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pepit.gui import theme  # noqa: E402

APP = QApplication.instance() or QApplication([])


def fond():
    return APP.palette().color(QPalette.Window).name()


class TestTheme(unittest.TestCase):
    def setUp(self):
        self.style, self.fond = APP.style().name(), fond()

    def tearDown(self):
        theme.appliquer(APP, theme.SYSTEME)       # les autres tests gardent le système

    def test_sombre_puis_clair_puis_systeme(self):
        theme.appliquer(APP, theme.SOMBRE)
        self.assertEqual(APP.style().name().lower(), "fusion")
        self.assertEqual(fond(), "#2b2b2b")
        theme.appliquer(APP, theme.CLAIR)          # clair même si le bureau est sombre
        self.assertEqual(fond(), "#efefef")
        theme.appliquer(APP, theme.SYSTEME)        # retour sans relancer
        self.assertEqual(APP.style().name(), self.style)
        self.assertEqual(fond(), self.fond)

    def test_texte_grise_lisible(self):
        """Un bouton désactivé reste distinct du texte normal, dans les deux thèmes."""
        for nom in (theme.CLAIR, theme.SOMBRE):
            p = theme.palette(nom)
            self.assertNotEqual(p.color(QPalette.Disabled, QPalette.Text),
                                p.color(QPalette.Active, QPalette.Text), nom)
            self.assertNotEqual(p.color(QPalette.Base), p.color(QPalette.Text), nom)

    def test_reglage_lu(self):
        with tempfile.NamedTemporaryFile(suffix=".conf", delete=False) as f:
            fichier = f.name
        self.addCleanup(os.unlink, fichier)
        reglages = QSettings(fichier, QSettings.IniFormat)
        self.assertEqual(theme.lire(reglages), theme.SYSTEME)     # rien d'enregistré
        reglages.setValue(theme.CLE, theme.SOMBRE)
        self.assertEqual(theme.lire(reglages), theme.SOMBRE)
        reglages.setValue(theme.CLE, "violet")                    # valeur inconnue
        self.assertEqual(theme.lire(reglages), theme.SYSTEME)


if __name__ == "__main__":
    unittest.main()
