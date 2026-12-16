"""Page Cartes : le profil où l'assistant écrit est affiché en tête de page ; les trames
vers la carte partent par la file d'envoi, sans figer l'interface."""

import os
import queue
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QSettings, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pepit.hw import mastercard  # noqa: E402
from pepit.hw.cards import MASTERCARD  # noqa: E402
from pepit.hw.hidraw import HidInfo  # noqa: E402
from pepit.hw.manager import Detected  # noqa: E402

APP = QApplication.instance() or QApplication([])
_REGLAGES = None


def setUpModule():
    """Réglages Qt dans un dossier jetable : la page Cartes retient la carte choisie."""
    global _REGLAGES
    _REGLAGES = tempfile.TemporaryDirectory()
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, _REGLAGES.name)


def tearDownModule():
    _REGLAGES.cleanup()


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


class ConcentrateurAvecCarte(FauxConcentrateur):
    """Une IO32 branchée (fausse) ; `pilotes` : qui l'utilise (« cockpit »)."""

    def __init__(self, carte, detected, pilotes=()):
        super().__init__(carte)
        self.detected, self.pilotes = detected, set(pilotes)
        self.present = [detected]

    def refresh(self):
        return [self.detected]

    def drivers(self, _carte):
        return self.pilotes


def io32():
    info = HidInfo("/dev/hidraw99", "EFDE USB32I04AD", "USB32I04AD", "EFDE", "1-1", "0000:0000")
    return Detected(info, MASTERCARD)


class TestVueCarte(unittest.TestCase):
    """En-tête, cases d'entrée et repère sur la vue d'une carte (0.9)."""

    def page(self, pilotes=()):
        from pepit.gui.carte import CardView
        page = CardView(io32(), ConcentrateurAvecCarte(FausseCarte(), io32(), pilotes))
        page.start()
        self.addCleanup(page.stop)
        return page

    def test_entete(self):
        page = self.page()
        e = page.entete
        self.assertEqual(e.titre.text(), MASTERCARD.label.split(" (")[0])
        self.assertEqual((e.pastille.etat, e.mot.text()), ("ok", "connectée"))
        self.assertTrue(e.encadre.isHidden())
        self.assertIn("/dev/hidraw99, port 1-1", e.details.text())
        page.nommer("Overhead")
        self.assertEqual(e.titre.text(), "Overhead")

    def test_pilotee_par_le_cockpit(self):
        page = self.page(pilotes={"cockpit"})
        page._show_drivers()
        e = page.entete
        self.assertEqual(e.pastille.etat, "pilote" if MASTERCARD.send_init else "lu")
        self.assertIn("le cockpit", e.precision.text())

    def test_probleme_dans_l_encadre(self):
        page = self.page()
        page._set_problem("carte perdue : [Errno 19]", "Rebranchez la carte.")
        e = page.entete
        self.assertFalse(e.encadre.isHidden())
        self.assertEqual(e.probleme.text(), "Carte perdue : [Errno 19]")
        self.assertEqual(e.probleme_detail.text(), "Rebranchez la carte.")
        self.assertEqual(e.pastille.etat, "erreur")
        page._set_problem(None)
        self.assertTrue(e.encadre.isHidden())

    def test_cases_d_entree(self):
        from pepit.gui.briques import CaseEntree
        page = self.page()
        self.assertTrue(all(isinstance(c, CaseEntree) for c in page.cells))
        self.assertEqual(page.cells[13].objectName(), "entree_13")
        page.state, page.rest = [0] * 72, [0] * 72
        page.state[5] = 1
        page._paint(5)
        self.assertEqual(page.cells[5].etat, "active")
        page.changed_at[5] = 1.0
        page._paint(5)
        self.assertEqual(page.cells[5].etat, "change")
        self.assertEqual(page.cells[6].etat, "repos")

    def test_surligner(self):
        page = self.page()
        self.assertTrue(page.surligner([13], duree=None))
        self.assertEqual(page.cells[13].property("cible"), "true")
        page.effacer_surlignage()
        self.assertEqual(page.cells[13].property("cible"), "false")
        page.surligner([13], duree=10)
        attendre(60)
        self.assertEqual(page.cells[13].property("cible"), "false")

    def test_sortie_allumee(self):
        page = self.page()
        c = page.out_cells[0]
        self.assertEqual(c.property("allumee"), "false")
        c.on = True
        c.refresh()
        self.assertEqual(c.property("allumee"), "true")


class TestListeDesCartes(unittest.TestCase):
    def setUp(self):
        from pepit.gui.app import MainWindow
        self.w = MainWindow(ConcentrateurAvecCarte(FausseCarte(), io32()),
                            Contexte(("c172", ("C172",), "")))
        self.addCleanup(self.w.close)

    def test_titre_et_ligne(self):
        from pepit.gui.briques import ROLE_DETAIL, ROLE_ETAT, DelegueLigneInstrument
        lst = self.w.list
        self.assertIsInstance(lst.itemDelegate(), DelegueLigneInstrument)
        titre, ligne = lst.item(0), lst.item(1)
        self.assertTrue(DelegueLigneInstrument.est_groupe(lst.indexFromItem(titre)))
        self.assertEqual((titre.text(), titre.data(ROLE_DETAIL)), ("CARTES BRANCHÉES", "1"))
        self.assertEqual(ligne.data(ROLE_DETAIL), "port 1-1")
        self.assertEqual(ligne.data(ROLE_ETAT), "ok")
        self.assertEqual(lst.currentRow(), 1)

    def test_surligner_une_entree(self):
        vue = self.w.stack.currentWidget()
        self.assertTrue(self.w.surligner("entree_7"))
        self.assertEqual(vue.cells[7].property("cible"), "true")
        self.assertTrue(self.w.surligner(self.w.list.item(1).data(0x0100) + ".entree_8"))
        self.assertEqual(vue.cells[7].property("cible"), "false")     # un repère à la fois
        self.assertFalse(self.w.surligner("inconnue.entree_1"))
        self.assertFalse(self.w.surligner("entree_x"))
        self.w.effacer_surlignage()
        self.assertEqual(vue.cells[8].property("cible"), "false")

    def test_dans_la_coque(self):
        self.assertFalse(self.w.legende.isHidden())
        self.w.dans_la_coque()
        self.w.maj_profil()                                 # le profil reste caché
        self.assertTrue(self.w.profil.isHidden())
        self.assertTrue(self.w.legende.isHidden())
        self.assertEqual(self.w.assigner.property("role"), "principal")
        self.assertIs(self.w.assigner.parent(), self.w.barre_page)


if __name__ == "__main__":
    unittest.main()
