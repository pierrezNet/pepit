"""Mires dans la page Simulateur (profil du 146) : chaque écran et chaque jauge a sa case
« mire », qui règle la logique ; l'aperçu du radar et le cadran des jauges se dessinent."""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QCheckBox  # noqa: E402

from pepit.hw import radar_miroir  # noqa: E402

APP = QApplication.instance() or QApplication([])


class Concentrateur:
    present, cards = [], {}

    def refresh(self):
        return []

    def release(self, card, owner):
        pass


class TestPageDu146(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dossier = tempfile.TemporaryDirectory()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, cls.dossier.name)
        cls.patches = [mock.patch("pepit.panel.app.remember"),
                       mock.patch("pepit.hw.screens.save_screens")]   # config/ecrans.yaml intact
        for p in cls.patches:
            p.start()
        from pepit.panel.app import PanelWindow
        cls.w = PanelWindow("config/avions/bae146-jf", hub=Concentrateur())
        for minuterie in (cls.w.watch, cls.w.retry, cls.w.tick):
            minuterie.stop()
        cls.w.balise.close()

    @classmethod
    def tearDownClass(cls):
        cls.w.close()
        cls.w.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        for p in cls.patches:
            p.stop()
        cls.dossier.cleanup()

    def test_une_case_par_ecran_et_par_jauge(self):
        from tests.test_mires import AVEC_MIRE
        for (inst, nom), w in self.w.widgets.items():
            ctrl = getattr(w, "ctrl", None)
            if ctrl is None or ctrl.type not in AVEC_MIRE:
                continue
            cases = [c for c in w.findChildren(QCheckBox) if c.objectName() == "essai"]
            self.assertEqual(len(cases), 1, f"{inst}.{nom}")
            cases[0].setChecked(True)
            self.assertTrue(ctrl.essai, f"{inst}.{nom}")
            cases[0].setChecked(False)
            self.assertFalse(ctrl.essai, f"{inst}.{nom}")

    def test_radar_apercu_de_la_mire(self):
        vue = self.w.widgets[("radar", "image")]
        vue.essai.setChecked(True)
        try:
            vue.ctrl.poll(1.0)
            img = vue.apercu.image()
            self.assertEqual((img.width(), img.height()), (480, 320))
            self.assertGreater(sum(1 for p in vue.ctrl.miroir().pixels
                                   if p == radar_miroir.MAGENTA), 100)
            vue.apercu.grab()                                   # dessin sans erreur
        finally:
            vue.essai.setChecked(False)

    def test_jauge_cadran(self):
        vue = self.w.widgets[("jauges", "vitesse_verticale")]
        self.assertEqual(len(vue.cadran.modele.echelles["jauge"]["chiffres"]), 11)
        vue.cadran.grab()
        self.assertTrue(vue.afficheur.valeur.text())             # 0 ft/min, sans module


if __name__ == "__main__":
    unittest.main()
