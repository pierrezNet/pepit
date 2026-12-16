"""La fenêtre « Assigner une commande » de bout en bout, avec une fausse carte et un
faux X-Plane : un poussoir reconnu, la commande choisie, essayée, puis enregistrée."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import yaml
from PySide6.QtCore import QEventLoop, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from pepit.hw.cards import MASTERCARD
from pepit.hw.hidraw import HidInfo
from pepit.hw.manager import Detected
from pepit.logic import config

APP = QApplication.instance() or QApplication([])
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def attendre(condition, ms=2000):
    boucle, fin = QEventLoop(), QTimer()
    fin.setSingleShot(True)
    fin.timeout.connect(boucle.quit)
    fin.start(ms)
    while not condition() and fin.isActive():
        boucle.processEvents(QEventLoop.AllEvents, 20)
    return condition()


class FausseVue(QObject):
    input_seen = Signal(int, int, float)

    def __init__(self):
        super().__init__()
        info = HidInfo("/dev/hidraw99", "EFDE USB32I04AD", "USB32I04AD", "EFDE", "1-1",
                       "0000:0000")
        self.detected = Detected(info, MASTERCARD)
        self.state = [0] * 72


class FauxSim:
    connected = True

    def __init__(self):
        self.envois = []

    def command(self, c):
        self.envois.append(("cmd", c))

    def write(self, ref, v):
        self.envois.append(("dref", ref, v))


class Contexte:
    def __init__(self, dossier):
        self.dossier, self.simu, self.relu = dossier, FauxSim(), 0

    def cockpit(self):
        return config.load(self.dossier)

    def profile_path(self):
        return self.dossier

    def materiel_path(self):
        return os.path.join(self.dossier, "materiel.yaml")

    def sim(self):
        return self.simu

    def web_address(self):
        return ("127.0.0.1", 8086)

    def aircraft(self):
        return "C172"

    def reload(self):
        self.relu += 1


class TestFenetre(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dossier)
        with open(os.path.join(self.dossier, "sim.yaml"), "w") as f:
            yaml.safe_dump({"sim": {"type": "xplane", "host": "127.0.0.1", "port": 49000}}, f)
        with open(os.path.join(self.dossier, "materiel.yaml"), "w") as f:
            yaml.safe_dump({"cards": {"io32": {"product": "USB32I04AD"}}}, f)
        liste = ([{"name": "sim/lights/beacon_lights_toggle",
                   "description": "Beacon lights toggle."}], [])
        patch = mock.patch("pepit.sim.xplane_catalog.lister", return_value=liste)
        patch.start()
        self.addCleanup(patch.stop)

    def test_poussoir_de_bout_en_bout(self):
        from pepit.gui.assistant import AssignDialog
        ctx, vue = Contexte(self.dossier), FausseVue()
        d = AssignDialog(vue, ctx)
        self.addCleanup(d.close)
        self.assertTrue(attendre(lambda: d.catalogue is not None))
        # 1. un appui bref sur l'entrée 5
        vue.input_seen.emit(5, 1, 1.0)
        vue.input_seen.emit(5, 0, 1.2)
        self.assertEqual(d.detection.kind, "poussoir")
        self.assertTrue(d.suivant.isEnabled())
        # 2. la cible : la commande du phare anticollision
        d.suivant.click()
        d.recherche.setText("beacon")
        d._chercher()
        self.assertTrue(attendre(lambda: d.resultats.count() > 0))
        noms = [d.resultats.item(i).text() for i in range(d.resultats.count())]
        ligne = next(i for i, t in enumerate(noms) if "beacon_lights_toggle" in t)
        d.resultats.setCurrentRow(ligne)
        self.assertEqual(d.cible.name, "sim/lights/beacon_lights_toggle")
        # 3. essayer, puis enregistrer
        d.suivant.click()
        self.assertEqual(d.pages.currentIndex(), 2)
        d._essai_appui()
        d._essai_relache()
        self.assertEqual(ctx.simu.envois, [("cmd", "sim/lights/beacon_lights_toggle")])
        d._enregistrer()
        self.assertEqual(ctx.relu, 1)
        with open(os.path.join(self.dossier, "assignations.yaml")) as f:
            texte = f.read()
        self.assertIn("sim/lights/beacon_lights_toggle", texte)
        self.assertIn("5:", texte)


if __name__ == "__main__":
    unittest.main()
