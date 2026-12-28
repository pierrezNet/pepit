"""Page Simulateur : X-Plane sur une autre machine (balise, réglage d'adresse)."""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])

from pepit.sim.balise import Annonce  # noqa: E402


class Concentrateur:
    """Aucune carte branchée : le test ne touche jamais au vrai matériel."""
    present, cards = [], {}

    def refresh(self):
        return []

    def release(self, card, owner):
        pass


class TestAdresseXPlane(unittest.TestCase):
    def setUp(self):
        # réglages dans un dossier jetable, géométrie des fenêtres non retenue
        self.dossier = tempfile.TemporaryDirectory()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.dossier.name)
        patch = mock.patch("pepit.panel.app.remember")
        patch.start()
        self.addCleanup(patch.stop)
        from pepit.panel.app import PanelWindow
        self.w = PanelWindow("config/avions/b738-laminar", hub=Concentrateur())
        self.w.watch.stop()
        self.w.retry.stop()
        self.w.tick.stop()
        self.w.balise.close()
        self.annonces = []
        self.w.balise.poll = lambda now=None: list(self.annonces)

    def tearDown(self):
        self.w.close()
        self.dossier.cleanup()

    def test_ancien_profil_converti_a_l_ouverture(self):
        avion = os.path.join(self.dossier.name, "avion")
        os.mkdir(avion)
        with open(os.path.join(avion, "materiel.yaml"), "w") as f:
            f.write("cards:\n  io32: {product: USB32I04AD}\n")
        with open(os.path.join(avion, "a.yaml"), "w") as f:
            f.write("instruments:\n  a:\n    card: io32\n    controls:\n"
                    "      x: {type: switch, input: 2}\n")
        self.w.path = avion
        self.w.load()
        self.assertIsNone(self.w.erreur)
        self.assertEqual(self.w.engine.cockpit.instruments["a"].controls["x"].type, "switch")
        self.assertTrue(os.path.isfile(os.path.join(avion, "sauvegardes/avant-format-1/a.yaml")))

    def test_x_plane_trouve_sur_le_reseau(self):
        self.annonces = [Annonce("203.0.113.20", 49000, 121400, 1, "PC-JEU")]
        self.w._watch_xplane()
        self.assertEqual((self.w.engine.cockpit.sim["host"], self.w.engine.sim.addr),
                         ("203.0.113.20", ("203.0.113.20", 49000)))
        self.assertFalse(self.w.xplane_btn.isEnabled())
        self.assertEqual(self.w.xplane_btn.text(), "X-Plane sur PC-JEU (203.0.113.20)")
        self.assertIn("en attente de X-Plane sur PC-JEU (203.0.113.20)", self.w.cards_label.text())

    def test_reglage_cette_machine(self):
        self.annonces = [Annonce("203.0.113.20", 49000, 121400, 1, "PC-JEU")]
        self.w.settings.setValue("xplane/adresse", "local")
        self.w._watch_xplane()
        self.assertEqual(self.w.engine.sim.addr, ("127.0.0.1", 49000))
        self.assertNotIn("sur PC-JEU", self.w.cards_label.text())

    def test_profil_relu_garde_l_adresse(self):
        self.w.settings.setValue("xplane/adresse", "10.0.0.2:49001")
        self.w.load()
        self.assertEqual(self.w.engine.sim.addr, ("10.0.0.2", 49001))

    def test_sans_balise_cette_machine(self):
        self.w._watch_xplane()
        self.assertEqual(self.w.engine.sim.addr, ("127.0.0.1", 49000))
        self.assertIn("ici ou sur un PC du réseau", self.w.cards_label.text())


class TestDialogue(unittest.TestCase):
    def test_reglages(self):
        from pepit.panel.liaison import LiaisonDialog
        vues = [Annonce("203.0.113.20", 49001, 121400, 1, "PC-JEU")]
        d = LiaisonDialog(None, "", lambda: vues)
        self.assertTrue(d.auto.isChecked())
        self.assertEqual(d.reglage(), "auto")
        self.assertEqual(d.liste.item(0).text(), "X-Plane 12 sur « PC-JEU » (203.0.113.20)")
        d.liste.setCurrentRow(0)
        d._prendre(None)                                   # double-clic sur l'X-Plane entendu
        self.assertEqual(d.reglage(), "203.0.113.20:49001")
        d.champ.setText("pc jeu")
        d.accept()
        self.assertFalse(d.erreur.isHidden())              # refusé, la fenêtre reste
        self.assertEqual(d.result(), 0)
        d.local.setChecked(True)
        self.assertEqual(d.reglage(), "local")
        d2 = LiaisonDialog(None, "10.0.0.2", lambda: [])
        self.assertTrue(d2.autre.isChecked())
        self.assertIn("aucun", d2.liste.item(0).text())


    def test_aucun_texte_coupe(self):
        from PySide6.QtWidgets import QLabel
        from pepit.panel.liaison import LiaisonDialog
        d = LiaisonDialog(None, "", lambda: [])
        d.timer.stop()
        d.layout().activate()                      # mise en page, sans afficher la fenêtre
        vus = 0
        for label in d.findChildren(QLabel):
            if label.isVisibleTo(d) and label.wordWrap() and label.text():
                self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()),
                                        label.text())
                vus += 1
        self.assertGreaterEqual(vus, 4)


class TestVueInstrument(unittest.TestCase):
    """En-tête, lignes d'éléments et repère de l'assistant (MCP du 737, aucune carte)."""

    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.dossier.name)
        patch = mock.patch("pepit.panel.app.remember")
        patch.start()
        self.addCleanup(patch.stop)
        from pepit.panel.app import PanelWindow
        self.w = PanelWindow("config/avions/b738-laminar", hub=Concentrateur())
        for minuterie in (self.w.watch, self.w.retry, self.w.tick):
            minuterie.stop()
        self.w.balise.close()

    def tearDown(self):
        self.w.close()
        self.dossier.cleanup()

    def test_entete_carte_non_trouvee(self):
        self.w._show_status()
        entete, _ = self.w._entetes["mcp"]
        self.assertEqual(entete.titre.text(), "MCP 737 (X-Plane)")
        self.assertFalse(entete.encadre.isHidden())
        self.assertEqual(entete.probleme.text(), "Carte non trouvée")
        self.assertIn("Branchez la carte « mcp »", entete.probleme_detail.text())
        self.assertFalse(entete.repli.ouverte())           # détails techniques repliés

    def test_entete_sans_probleme_cache_l_encadre(self):
        from pepit.logic.sommaire import OK, Entete
        entete, _ = self.w._entetes["mcp"]
        entete.regler(Entete("MCP", OK, "connectée", "carte « mcp »", "détails"))
        self.assertTrue(entete.encadre.isHidden())
        self.assertEqual(entete.mot.text(), "connectée")

    def test_un_element_par_ligne(self):
        from pepit.gui.briques import FenetreAfficheur
        from pepit.panel.outils import LigneElement
        crs = self.w.widgets[("mcp", "crs1")]
        self.assertIsInstance(crs, LigneElement)
        self.assertEqual(crs.property("role"), "element")
        self.assertTrue(crs.findChildren(FenetreAfficheur))
        fd = self.w.widgets[("mcp", "fd_gauche")]
        self.assertEqual(fd.ind.property("voyant"), "off")  # un voyant ON / OFF, éteint
        fd.show_value(1)
        self.assertEqual(fd.ind.property("voyant"), "on")

    def test_surligner_puis_effacer(self):
        self.assertTrue(self.w.surligner("mcp.fd_gauche"))
        fd = self.w.widgets[("mcp", "fd_gauche")]
        self.assertEqual(self.w.sommaire.choix(), "mcp")
        self.assertIs(self.w.stack.currentWidget(), self.w.pages["mcp"])
        self.assertEqual(fd.property("cible"), "true")
        self.assertTrue(self.w.surligner("mcp.crs1"))      # un seul repère à la fois
        self.assertEqual(fd.property("cible"), "false")
        self.w.effacer_surlignage()
        self.assertEqual(self.w.widgets[("mcp", "crs1")].property("cible"), "false")

    def test_surligner_un_nom_inconnu(self):
        self.assertFalse(self.w.surligner("inconnu"))
        self.assertFalse(self.w.surligner("mcp.inconnu"))
        self.assertTrue(self.w.surligner("mcp"))


if __name__ == "__main__":
    unittest.main()
