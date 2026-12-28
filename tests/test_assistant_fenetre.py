"""La fenêtre « Assigner une commande » de bout en bout, avec une fausse carte et un
faux X-Plane : un poussoir reconnu, la commande choisie, essayée, puis enregistrée."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import yaml
from PySide6.QtCore import QEvent, QEventLoop, QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication

from pepit.hw.cards import MASTERCARD
from pepit.hw.hidraw import HidInfo
from pepit.hw.manager import Detected
from pepit.logic import config

APP = QApplication.instance() or QApplication([])
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REGLAGES = tempfile.mkdtemp()


def setUpModule():
    # les réglages (filtres, assistant ouvert) dans un dossier jetable, pas ceux de l'utilisateur
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, _REGLAGES)


def tearDownModule():
    shutil.rmtree(_REGLAGES, ignore_errors=True)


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
            yaml.safe_dump({"sim": {"type": "xplane", "adresse": "127.0.0.1", "port": 49000}}, f)
        with open(os.path.join(self.dossier, "materiel.yaml"), "w") as f:
            yaml.safe_dump({"cartes": {"io32": {"produit": "USB32I04AD"}}}, f)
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



class TestDire(unittest.TestCase):
    def test_texte_echappe_lu_comme_du_html(self):
        """« s'enchaîne » échappé (html.escape) ne s'affiche pas « s&#x27;enchaîne »."""
        import html
        from PySide6.QtGui import QTextDocument
        from PySide6.QtWidgets import QLabel
        from pepit.gui.assistant.vues import dire
        label = QLabel()
        dire(label, html.escape("elle ne s'enchaîne pas"), "attention")
        doc = QTextDocument()
        doc.setHtml(label.text())
        self.assertEqual(label.textFormat(), Qt.RichText)
        self.assertEqual(doc.toPlainText(), "elle ne s'enchaîne pas")


class TestMiseEnPage(unittest.TestCase):
    """La fenêtre d'après la maquette (direction A) : étapes, pied, encadrés, aperçu."""

    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dossier)
        with open(os.path.join(self.dossier, "sim.yaml"), "w") as f:
            yaml.safe_dump({"sim": {"type": "xplane", "adresse": "127.0.0.1", "port": 49000}}, f)
        with open(os.path.join(self.dossier, "materiel.yaml"), "w") as f:
            yaml.safe_dump({"cartes": {"io32": {"produit": "USB32I04AD"}}}, f)
        liste = ([{"name": "sim/lights/beacon_lights_toggle",
                   "description": "Beacon lights toggle."}], [])
        patch = mock.patch("pepit.sim.xplane_catalog.lister", return_value=liste)
        patch.start()
        self.addCleanup(patch.stop)
        QSettings("pepit", "app").remove("assistant")

    def ouvrir(self):
        from pepit.gui.assistant import AssignDialog
        self.ctx, self.vue = Contexte(self.dossier), FausseVue()
        d = AssignDialog(self.vue, self.ctx)
        self.addCleanup(self.detruire, d)
        self.assertTrue(attendre(lambda: d.catalogue is not None))
        return d

    @staticmethod
    def detruire(d):
        d.close()
        d.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def jusqu_a_l_etape_3(self, d):
        self.vue.input_seen.emit(5, 1, 1.0)
        self.vue.input_seen.emit(5, 0, 1.2)
        d.suivant.click()
        d.recherche.setText("beacon")
        d._chercher()
        ligne = next(i for i in range(d.resultats.count())
                     if "beacon_lights_toggle" in d.resultats.item(i).text())
        d.resultats.setCurrentRow(ligne)
        d.suivant.click()
        self.assertEqual(d.pages.currentIndex(), 2)

    def test_etapes_et_pied(self):
        d = self.ouvrir()
        self.assertEqual(d.etapes.noms(), ["Actionner", "Choisir", "Vérifier"])
        actifs = lambda: [c.property("actif") for c, _n, _t in d.etapes.etapes]
        self.assertEqual(actifs(), ["true", "false", "false"])
        # « Suivant » est le bouton principal dès qu'il peut servir
        self.assertFalse(d.suivant.isEnabled())
        self.assertIsNone(d.suivant.property("role"))
        self.vue.input_seen.emit(5, 1, 1.0)
        self.vue.input_seen.emit(5, 0, 1.2)
        self.assertEqual(d.suivant.property("role"), "principal")
        self.assertTrue(d.enregistrer_btn.isHidden())
        self.jusqu_a_l_etape_3(d)
        self.assertEqual(actifs(), ["false", "false", "true"])
        # à l'étape 3 : « Enregistrer » à la place de « Suivant », dans le pied
        self.assertTrue(d.suivant.isHidden())
        self.assertFalse(d.enregistrer_btn.isHidden())
        self.assertEqual(d.enregistrer_btn.property("role"), "principal")
        self.assertIs(d.enregistrer_btn.parent(), d.fermer.parent())
        d.precedent.click()
        self.assertEqual(actifs(), ["false", "true", "false"])
        self.assertTrue(d.enregistrer_btn.isHidden())

    def test_profil_sans_avion_dans_un_encadre(self):
        d = self.ouvrir()
        self.assertIn("<b>" + os.path.basename(self.dossier) + "</b>", d.profil_info.text())
        self.assertFalse(d.profil_alerte.isHidden())
        self.assertIn("C172", d.profil_alerte.text())
        self.assertNotIn("<span", d.profil_alerte.text())      # la couleur vient du thème

    def test_lignes_de_resultat(self):
        from pepit.gui.assistant.vues import ROLE_ORIGINE
        d = self.ouvrir()
        self.vue.input_seen.emit(5, 1, 1.0)
        self.vue.input_seen.emit(5, 0, 1.2)
        d.suivant.click()
        d.recherche.setText("beacon")
        d._chercher()
        item = next(d.resultats.item(i) for i in range(d.resultats.count())
                    if "beacon_lights_toggle" in d.resultats.item(i).text())
        self.assertEqual(item.data(ROLE_ORIGINE), "X-Plane · commande")
        self.assertEqual(d.resultats.itemDelegate().sizeHint(None, d.resultats.indexFromItem(
            item)).height(), 35)

    def test_ce_qui_sera_ecrit(self):
        from pepit.logic import assign, diff
        d = self.ouvrir()
        self.jusqu_a_l_etape_3(d)
        lignes = d.vue_diff.lignes()
        self.assertTrue(lignes)
        self.assertTrue(all(s == diff.AJOUT for s, _t in lignes))      # nouveau fichier
        self.assertTrue(any("beacon_lights_toggle" in t for _s, t in lignes))
        self.assertIn("Ajout dans", d.vue_diff.titre.text())
        self.assertIn(assign.FICHIER, d.vue_diff.titre.text())
        # le nom change : l'aperçu suit
        d.nom.setText("phare_anticollision")
        self.assertTrue(any("phare_anticollision" in t for _s, t in d.vue_diff.lignes()))
        # enregistrée, puis une autre commande sur la même entrée : elle la remplacera
        d._enregistrer()
        d._aller(0)
        self.jusqu_a_l_etape_3(d)
        self.assertIn("Modification de", d.vue_diff.titre.text())
        retirees = [t for s, t in d.vue_diff.lignes() if s == diff.RETRAIT]
        self.assertTrue(any("phare_anticollision" in t for t in retirees))

    def test_volet_de_l_assistant(self):
        from pepit.gui import jetons
        reglages = QSettings("pepit", "app")
        d = self.ouvrir()
        self.assertIs(d.volet.currentWidget(), d.volet.onglet)          # replié par défaut
        self.assertEqual(d.volet.width(), jetons.ESPACES["assistant_replie"])
        d.volet.onglet.clique.emit()
        self.assertIs(d.volet.currentWidget(), d.volet.panneau)
        self.assertEqual(d.volet.width(), jetons.ESPACES["assistant_dialogue"])
        self.assertTrue(reglages.value("assistant/ouvert", False, bool))  # comme la coque
        reglages.setValue("assistant/actif", False)
        d2 = self.ouvrir()
        self.assertTrue(d2.volet.isHidden())

    def test_pas_de_couleur_ecrite_en_dur(self):
        dossier = os.path.join(RACINE, "pepit", "gui", "assistant")
        for nom in sorted(os.listdir(dossier)):
            if nom.endswith(".py"):
                with open(os.path.join(dossier, nom), encoding="utf-8") as f:
                    texte = f.read()
                for motif in ("setStyleSheet", "color:#", "QFont(\"monospace\")"):
                    self.assertNotIn(motif, texte, nom)


if __name__ == "__main__":
    unittest.main()
