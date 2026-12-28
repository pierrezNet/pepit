"""L'éditeur de profils : fautes et noms proposés (logic/edition), fichiers (logic/fichiers),
page Profil (gui/page_profil)."""

import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pepit.logic import edition, fichiers
from pepit.logic.catalogue import Catalogue
from pepit.logic.dictionary import Dictionary, load_base

APP = QApplication.instance() or QApplication([])
RACINE = Path(__file__).resolve().parent.parent
TETE = "format: 1\ninstruments:\n  a:\n    carte: io32\n    commandes:\n"
XPLANE = [{"name": "sim/autopilot/heading_up", "description": "Heading up"}]
REFS = [{"name": "sim/cockpit2/gauges/x", "value_type": "float", "is_writable": True}]


class TestProblemes(unittest.TestCase):
    def test_toutes_les_fautes_a_leur_place(self):
        t = (TETE + "      x:\n        type: interupteur\n"
             "      y: {type: encodeur, entres: [1, 2]}\n"
             "      z:\n        type: interrupteur\n        entree: 3\n        entree: 4\n")
        lignes = t.splitlines()
        p = edition.problemes(t)
        self.assertEqual([lignes[x.ligne][x.colonne:x.colonne + x.longueur] for x in p],
                         ["interupteur", "entres", "entree"])
        self.assertIn("vouliez-vous dire « interrupteur »", p[0].message)
        self.assertIn("deux fois", p[2].message)

    def test_yaml_invalide_et_tabulation(self):
        self.assertEqual(edition.problemes("a: 1\nb: [\n")[0].ligne, 1)
        self.assertEqual(edition.problemes("a:\n\tb: 1\n")[0].ligne, 1)
        self.assertEqual(edition.problemes(""), [])
        self.assertEqual(len(edition.problemes("- 1\n")), 1)

    def test_le_profil_entier_avec_le_texte_pas_encore_enregistre(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "materiel.yaml").write_text("format: 1\ncartes:\n  io32: {produit: "
                                                "USB32I04AD}\n")
            f = Path(d, "a.yaml")
            bon = TETE + "      x: {type: interrupteur, entree: 2}\n"
            f.write_text(bon)
            self.assertEqual(edition.problemes(bon, f, d), [])
            faux = bon + "      y: {type: interrupteur, entree: 2}\n"
            (p,) = edition.problemes(faux, f, d)
            self.assertEqual(p.ligne, 6)                      # l'entrée 2 prise deux fois
            autre = bon.replace("io32", "io33")
            self.assertIn("io33", edition.problemes(autre, f, d)[0].message)
            self.assertEqual(f.read_text(), bon)              # rien n'est écrit

    def test_profils_fournis_sans_faute(self):
        for dossier in sorted((RACINE / "config/avions").glob("*/")):
            for f in sorted(dossier.glob("*.yaml")):
                with self.subTest(fichier=f.name, profil=dossier.name):
                    self.assertEqual(edition.problemes(f.read_text(encoding="utf-8"), f, dossier),
                                     [])


class TestRenommages(unittest.TestCase):
    AVANT = TETE.replace("a:", "p:") + "      tableau:\n        type: panneau_annonces\n"

    def test_renommee(self):
        apres = self.AVANT.replace("tableau:", "alarmes:")
        (p,) = edition.renommages(self.AVANT, apres, {"tableau"})
        self.assertFalse(p.grave)
        self.assertEqual((p.ligne, p.colonne, p.longueur), (5, 6, 7))
        self.assertIn("tableau", p.message)
        self.assertIn("alarmes", p.message)

    def test_rien_a_dire(self):
        autre = self.AVANT.replace("tableau:", "alarmes:")
        for avant, apres, regles in ((self.AVANT, autre, set()),             # rien de réglé
                                     (self.AVANT, self.AVANT, {"tableau"}),
                                     (self.AVANT, TETE, {"tableau"}),        # supprimée
                                     (self.AVANT, "a: [\n", {"tableau"}),
                                     (self.AVANT, self.AVANT + autre[len(TETE):], {"tableau"})):
            self.assertEqual(edition.renommages(avant, apres, regles), [])

    def test_reglages_a_garder(self):
        from pepit.hw import screens as s
        self.assertEqual(s.regles({
            "rien": s.ScreenSetup(), "tablette": s.ScreenSetup(s.TABLETTE),
            "cadree": s.ScreenSetup(s.TABLETTE, [0, 5, 0, 0]), "pc": s.ScreenSetup("DP-3"),
            "tournee": s.ScreenSetup(s.TABLETTE, rotation=90)}), {"cadree", "pc", "tournee"})


class TestCompleter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = edition.Contexte(
            ("io32", "mcp"),
            Catalogue.construire(Dictionary(load_base("xplane")), XPLANE, REFS),
            ("bae146.horizon",))

    def noms(self, texte):
        """Les noms proposés au « | » du texte."""
        i = texte.index("|")
        t = texte.replace("|", "")
        ligne = t[:i].count("\n")
        _debut, choix = edition.completer(t, ligne, i - (t.rfind("\n", 0, i) + 1), self.ctx)
        return [c.texte for c in choix]

    def test_cles(self):
        self.assertEqual(self.noms("instr|"), ["instruments"])
        self.assertIn("port_usb", self.noms("cartes:\n  a:\n    |"))
        self.assertEqual(self.noms(TETE + "      x:\n        |"), ["type"])
        dedans = self.noms(TETE + "      x:\n        type: interrupteur\n        |\n"
                                  "        entree: 2\n")
        self.assertIn("commande_on", dedans)
        self.assertNotIn("entree", dedans)                    # déjà là
        self.assertNotIn("commande_plus", dedans)             # pas à un interrupteur

    def test_une_seule_ligne(self):
        self.assertEqual(self.noms(TETE + "      x: {type: encodeur, bouc|}"), ["boucle"])
        self.assertEqual(self.noms(TETE + "      x: {type: interr|}"), ["interrupteur"])

    def test_valeurs(self):
        self.assertEqual(self.noms("instruments:\n  a:\n    carte: |"), ["io32", "mcp"])
        self.assertIn("IOCard-MCP", self.noms("cartes:\n  a:\n    produit: |"))
        self.assertEqual(self.noms(TETE + "      x:\n        type: encodeur\n        boucle: t|"),
                         ["true"])
        self.assertEqual(self.noms(TETE + "      x:\n        type: planche\n        cadrans:\n"
                                          "          h: {cadran: |}"), ["bae146.horizon"])

    def test_commandes_et_datarefs(self):
        enc = TETE + "      x:\n        type: encodeur\n        "
        self.assertEqual(self.noms(enc + "commande_plus: heading u|")[-1],
                         "sim/autopilot/heading_up")          # cherché par mots
        self.assertEqual(self.noms(enc + "commande_plus: sim/auto|"), ["sim/autopilot/heading_up"])
        self.assertEqual(self.noms(enc + "dataref: sim/|"), ["sim/cockpit2/gauges/x"])
        boitier = TETE + "      x:\n        type: boitier\n        modes:\n          com:\n"
        tourner = self.noms(boitier + "            e1: {tourner: radio.com1|}")
        self.assertIn("radio.com1.mhz", tourner)
        self.assertNotIn("radio.com1.echange", tourner)       # un bouton, pas une molette
        self.assertIn("radio.com1.echange", self.noms(boitier + "            e1: {pousser: "
                                                                "radio.com1|}"))
        self.assertIn("radio.com1.echange", self.noms(
            TETE + "      x:\n        type: poussoir\n        entrees:\n          4: radio.com1|"))

    def test_rien_dans_un_commentaire(self):
        self.assertEqual(self.noms("# instr|"), [])


class TestFichiers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_fins_de_ligne_et_droits_gardes(self):
        f = self.d / "a.yaml"
        f.write_bytes(b"a: 1\r\nb: 2\r\n")
        f.chmod(0o600)
        o = fichiers.Fichier(f)
        self.assertEqual(o.base, "a: 1\nb: 2\n")
        o.enregistrer("a: 1\nb: 3\n")
        self.assertEqual(f.read_bytes(), b"a: 1\r\nb: 3\r\n")
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.assertFalse(o.change_ailleurs())

    def test_nouveau(self):
        self.assertEqual(fichiers.nouveau(self.d, "radio.yaml"), str(self.d / "radio.yaml"))
        (self.d / "radio.yaml").write_text("")
        for nom in ("radio", "../x", "", "a b"):
            with self.assertRaises(ValueError):
                fichiers.nouveau(self.d, nom)


class TestPage(unittest.TestCase):
    def setUp(self):
        from pepit.gui.page_profil import PageProfil
        from tests.test_largeurs import ContexteProfil, sans_materiel
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, tmp.name)
        self.addCleanup(sans_materiel().close)
        self.avion = Path(tmp.name) / "avion"
        shutil.copytree(RACINE / "config/avions/exemple-nano", self.avion)
        self.radio = self.avion / "radio.yaml"
        self.page = PageProfil(ContexteProfil(self.avion))
        self.addCleanup(self.page.close)
        self.page.montrer(str(self.radio))

    def ecrire(self, texte):
        self.page.champ.moveCursor(self.page.champ.textCursor().MoveOperation.End)
        self.page.champ.insertPlainText(texte)
        self.page.verifier()

    def repondre(self, bouton):
        """Répond à la prochaine question par le bouton qui porte ce texte."""
        from PySide6.QtWidgets import QMessageBox
        patch = mock.patch.object(QMessageBox, "exec", lambda _b: 0)
        clique = mock.patch.object(QMessageBox, "clickedButton", lambda b: next(
            (x for x in b.buttons() if x.text() == bouton), None))
        for p in (patch, clique):
            p.start()
            self.addCleanup(p.stop)

    def test_enregistrer(self):
        self.assertFalse(self.page.enregistrer_btn.isEnabled())
        self.ecrire("# fin\n")
        self.assertTrue(self.page.enregistrer_btn.isEnabled())
        self.assertIn("radio.yaml •", [i.text() for i in self.page._items()])
        self.assertTrue(self.page.enregistrer())
        self.assertTrue(self.radio.read_text(encoding="utf-8").endswith("# fin\n"))
        self.assertEqual(self.page.non_enregistres(), [])

    def test_faute_demandee_avant_d_enregistrer(self):
        avant = self.radio.read_text(encoding="utf-8")
        self.ecrire("instrumentz: {}\n")
        self.assertEqual(len(self.page.champ.problemes()), 1)
        self.assertEqual(self.page.fautes.count(), 1)
        self.repondre("Annuler")
        self.assertFalse(self.page.enregistrer())
        self.assertEqual(self.radio.read_text(encoding="utf-8"), avant)

    def test_avertissement_n_empeche_pas_d_enregistrer(self):
        from pepit.hw import screens
        self.radio.write_text(TestRenommages.AVANT, encoding="utf-8")
        self.page._surveiller()
        c = self.page.champ
        with mock.patch("pepit.hw.screens.load_screens",
                        return_value={"tableau": screens.ScreenSetup("DP-3")}), \
                mock.patch("pepit.logic.edition.problemes", return_value=[]):
            c.selectAll()
            c.insertPlainText(TestRenommages.AVANT.replace("tableau:", "alarmes:"))
            self.page.verifier()
            self.assertEqual(self.page.fautes.count(), 1)
            self.assertTrue(self.page.enregistrer())             # sans question
        self.assertIn("alarmes:", self.radio.read_text(encoding="utf-8"))

    def test_modifie_ailleurs(self):
        self.radio.write_text("format: 1\n# ailleurs\n")
        self.page._surveiller()                          # rien d'écrit ici : repris tout seul
        self.assertIn("# ailleurs", self.page.champ.toPlainText())
        self.ecrire("# ici\n")
        self.radio.write_text("format: 1\n# encore\n")
        self.page._surveiller()
        self.assertFalse(self.page.conflit.isHidden())   # à l'utilisateur de choisir
        self.assertIn("# ici", self.page.champ.toPlainText())
        self.page._garder_mienne()
        self.assertTrue(self.page.conflit.isHidden())
        self.assertTrue(self.page.enregistrer())
        self.assertIn("# ici", self.radio.read_text())

    def test_autre_profil_garde_le_texte(self):
        self.ecrire("# pas enregistré\n")
        self.page.ctx.dossier = str(RACINE / "config/avions/c172")
        self.page.regler_profil()
        self.assertNotEqual(self.page.actuel.fichier.chemin, str(self.radio))
        self.assertEqual(len(self.page.non_enregistres()), 1)
        self.page.ctx.dossier = str(self.avion)
        self.page.regler_profil()
        self.page.montrer(str(self.radio))
        self.assertIn("# pas enregistré", self.page.champ.toPlainText())

    def test_quitter(self):
        self.assertTrue(self.page.quitter())
        self.ecrire("# x\n")
        self.repondre("Enregistrer et quitter")
        self.assertTrue(self.page.quitter())
        self.assertTrue(self.radio.read_text(encoding="utf-8").endswith("# x\n"))

    def test_nouveau_fichier(self):
        self.page.creer("eclairage")
        self.assertFalse((self.avion / "eclairage.yaml").exists())       # pas avant Ctrl+S
        self.assertEqual(self.page.champ.problemes(), [])
        self.assertTrue(self.page.enregistrer())
        self.assertTrue((self.avion / "eclairage.yaml").exists())

    def test_ouvrir_sur_la_faute(self):
        self.radio.write_text("format: 1\n\ninstrumentz: {}\n")
        self.assertTrue(self.page.ouvrir(str(self.radio)))
        self.assertEqual(self.page.champ.textCursor().blockNumber(), 2)
        self.assertFalse(self.page.ouvrir("/etc/hostname"))

    def test_clavier(self):
        c = self.page.champ
        self.page.creer("essai")
        c.setFocus()
        c.selectAll()
        QTest.keyClicks(c, "sim:")
        QTest.keyClick(c, Qt.Key_Return)
        QTest.keyClicks(c, "port")
        self.assertEqual(c.toPlainText(), "sim:\n  port")
        c._demande.stop()
        c.liste.popup().hide()
        QTest.keyClick(c, Qt.Key_Slash, Qt.ControlModifier)
        self.assertEqual(c.toPlainText(), "sim:\n  # port")
        QTest.keyClick(c, Qt.Key_Slash, Qt.ControlModifier)
        QTest.keyClick(c, Qt.Key_Backtab)
        self.assertEqual(c.toPlainText(), "sim:\nport")

    def test_nom_choisi_ecrit_avec_ses_deux_points(self):
        c = self.page.champ
        self.page.creer("essai")
        c.selectAll()
        c.insertPlainText("instr")
        c.proposer()
        self.assertEqual(c._modele.item(0).text(), "instruments")
        c._ecrire_choix("instruments")
        self.assertEqual(c.toPlainText(), "instruments: ")


if __name__ == "__main__":
    unittest.main()
