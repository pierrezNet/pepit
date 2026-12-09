"""Le journal de Pepit et les erreurs : rien ne se perd (0.5).

- le journal (pepit/journal.py) écrit les messages et les erreurs imprévues, du fil
  principal comme des autres fils, et les annonce à la fenêtre ;
- un fil de lecture de carte qui tombe sur une erreur imprévue rend « error » ;
- le bandeau rouge de la fenêtre (gui/erreurs.signaler) les montre, depuis n'importe quel fil ;
- les boutons standard de Qt sont en français.
"""

import logging
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pepit import journal, diagnostic


class JournalTemporaire(unittest.TestCase):
    """Le journal installé dans un dossier temporaire, puis tout remis comme avant."""

    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.fichier = Path(self.dossier.name, "pepit.log")
        self._hooks = (sys.excepthook, threading.excepthook)
        self._etat = (journal._installe, list(journal._avertis), list(journal.log.handlers))
        journal._installe = None
        journal._avertis.clear()
        self.annonces = []
        journal.avertir(lambda *a: self.annonces.append(a))
        self.assertEqual(journal.installer(self.fichier, console=False), self.fichier)

    def tearDown(self):
        for h in journal.log.handlers[:]:
            if h not in self._etat[2]:
                journal.log.removeHandler(h)
                h.close()
        sys.excepthook, threading.excepthook = self._hooks
        journal._installe = self._etat[0]
        journal._avertis[:] = self._etat[1]
        self.dossier.cleanup()

    def texte(self):
        for h in journal.log.handlers:
            h.flush()
        return self.fichier.read_text(encoding="utf-8")


class TestJournal(JournalTemporaire):
    def test_messages_des_modules(self):
        logging.getLogger("pepit.hw.essai").warning("carte %s muette", "nano")
        logging.getLogger("pepit.hw.essai").debug("trop bavard")          # sous INFO : rien
        texte = self.texte()
        self.assertIn("WARNING", texte)
        self.assertIn("pepit.hw.essai : carte nano muette", texte)
        self.assertNotIn("trop bavard", texte)
        self.assertIn("carte nano muette", journal.fin(5, self.fichier))
        self.assertEqual(journal.fin(5, Path(self.dossier.name, "absent.log")), "")

    def test_deuxieme_installation_sans_effet(self):
        n = len(journal.log.handlers)
        journal.installer(Path(self.dossier.name, "autre.log"), console=False)
        self.assertEqual(len(journal.log.handlers), n)
        self.assertEqual(journal.chemin(), self.fichier)

    def test_erreur_dans_un_fil(self):
        def lire():
            raise ValueError("trame illisible")
        fil = threading.Thread(target=lire, name="lecture-nano")
        fil.start()
        fil.join()
        texte = self.texte()
        self.assertIn("erreur imprévue dans le fil « lecture-nano »", texte)
        self.assertIn("ValueError: trame illisible", texte)               # la pile
        self.assertIn("in lire", texte)
        titre, message, details = self.annonces[-1]
        self.assertEqual((titre, message), ("Erreur imprévue", "ValueError : trame illisible"))
        self.assertIn("Traceback", details)

    def test_erreur_du_fil_principal(self):
        try:
            {}["absente"]
        except KeyError:
            sys.excepthook(*sys.exc_info())
        self.assertIn("erreur imprévue dans le fil principal", self.texte())
        self.assertEqual(self.annonces[-1][1], "KeyError : 'absente'")

    def test_ctrl_c_pas_une_erreur(self):
        vu = []
        ancien, sys.__excepthook__ = sys.__excepthook__, lambda *a: vu.append(a)
        try:
            sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
        finally:
            sys.__excepthook__ = ancien
        self.assertEqual(len(vu), 1)
        self.assertEqual(self.annonces, [])

    def test_un_affichage_en_panne_ne_boucle_pas(self):
        journal.avertir(lambda *a: 1 / 0)
        sys.excepthook(RuntimeError, RuntimeError("x"), None)
        self.assertIn("affichage d'une erreur impossible", self.texte())


class TestFilDeLecture(JournalTemporaire):
    def test_erreur_imprevue_rend_error(self):
        from pepit.hw.device import Card

        class Carte:
            name = "nano"
            evenements = []

            def _emit(self, kind, **kw):
                self.evenements.append((kind, kw))

        carte = Carte()

        def run():
            raise IndexError("trame trop courte")
        Card._garde(carte, run)()
        self.assertEqual(carte.evenements[0][0], "error")
        self.assertIn("IndexError : trame trop courte", carte.evenements[0][1]["value"])
        self.assertIn("nano : lecture arrêtée", self.texte())


class TestRapport(unittest.TestCase):
    def test_journal_dans_le_rapport(self):
        d = diagnostic.Donnees(pepit_log=f"12:00 ERROR erreur dans {Path.home()}/Pepit")
        texte = diagnostic.rapport(d, env={})
        self.assertIn("Journal de Pepit, pepit.log (les 1 dernières lignes)", texte)
        self.assertIn("erreur dans ~/Pepit", texte)                 # anonymisé


class TestFenetre(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_bandeau_rouge(self):
        from pepit.app.main import PepitWindow
        from pepit.gui import erreurs
        w = PepitWindow()
        erreurs.hub().signalee.connect(w.montrer_erreur)
        erreurs.hub().effacee.connect(w.oublier_erreurs)
        try:
            erreurs.signaler("écriture impossible", titre="MCP", journal=False)
            erreurs.signaler("écriture impossible", titre="MCP", journal=False)
            self.assertTrue(w.erreur.isVisibleTo(w))
            self.assertEqual(w.erreur_texte.text(), "MCP : écriture impossible (×2)")

            fil = threading.Thread(target=erreurs.signaler,
                                   args=("c172 : ligne 3", "", "Profil invalide", False))
            fil.start()
            fil.join()
            self.app.processEvents()                      # repasse dans le fil de l'interface
            self.assertEqual(w.erreur_texte.text(),
                             "Profil invalide : c172 : ligne 3 — et 1 autre")

            self.assertFalse(w.erreur_fichier.isVisibleTo(w))     # pas de fichier en cause
            erreurs.signaler("melange : type inconnu", titre="Profil invalide", journal=False,
                             fichier="/tmp/c172/manettes.yaml")
            self.assertTrue(w.erreur_fichier.isVisibleTo(w))
            self.assertEqual(w.erreur_fichier.text(), "Ouvrir manettes.yaml")

            erreurs.effacer("Profil invalide")            # profil corrigé
            self.assertEqual(w.erreur_texte.text(), "MCP : écriture impossible (×2)")
            w.fermer_erreurs()
            self.assertFalse(w.erreur.isVisibleTo(w))
            self.assertEqual(w.erreurs, [])
        finally:
            erreurs.hub().signalee.disconnect(w.montrer_erreur)
            erreurs.hub().effacee.disconnect(w.oublier_erreurs)

    def test_boutons_de_qt_en_francais(self):
        from PySide6.QtWidgets import QDialogButtonBox
        from pepit.app.main import traduire_qt
        t = traduire_qt(self.app)
        if t is None:
            self.skipTest("traductions de Qt absentes de cette installation")
        try:
            b = QDialogButtonBox(QDialogButtonBox.Yes | QDialogButtonBox.No |
                                 QDialogButtonBox.Cancel)
            self.assertEqual(sorted(x.text().replace("&", "") for x in b.buttons()),
                             ["Annuler", "Non", "Oui"])
        finally:
            self.app.removeTranslator(t)


if __name__ == "__main__":
    unittest.main()
