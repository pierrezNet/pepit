"""Coque de la fenêtre (gui/coque.py) : rail, barre du haut, pied, panneau de l'assistant
(ouvert, replié, retiré) ; et ce que la page Simulateur lui confie."""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from pepit.gui import coque, jetons, theme  # noqa: E402

APP = QApplication.instance() or QApplication([])
ESP = jetons.ESPACES


def detruire(fenetre):
    """Ferme et détruit la fenêtre tout de suite : laissée en vie, PySide la détruirait
    après l'application, en quittant Python (erreur de bus)."""
    fenetre.close()
    fenetre.deleteLater()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)


class Base(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": dossier.name})
        env.start()
        self.addCleanup(env.stop)
        self.reglages = QSettings(os.path.join(dossier.name, "pepit.conf"), QSettings.IniFormat)
        theme.appliquer(APP, jetons.SOMBRE)
        self.addCleanup(theme.appliquer, APP, theme.SYSTEME)

    def coque(self):
        c = coque.Coque(self.reglages)
        for nom in c.PAGES:
            c.pages.addWidget(QLabel(nom))
        c.resize(1280, 800)
        c.show()
        APP.processEvents()
        self.addCleanup(detruire, c)
        return c


class TestRail(Base):
    def test_pages_et_choix(self):
        rail = coque.Rail(coque.Coque.PAGES)
        self.assertEqual(rail.width(), ESP["rail"])
        vus = []
        rail.choisi.connect(vus.append)
        rail.boutons["cartes"].click()
        self.assertEqual(vus, ["cartes"])
        self.assertEqual(rail.coche(), "cartes")
        rail.cocher("peripheriques")                 # la page changée ailleurs (Ctrl+3)
        self.assertEqual(rail.coche(), "peripheriques")
        self.assertEqual(vus, ["cartes"])            # pas de signal en retour

    def test_icones_deux_etats(self):
        rail = coque.Rail(coque.Coque.PAGES)
        icone = rail.boutons["simulateur"].icon()
        repos = icone.pixmap(22, 22, QIcon.Normal, QIcon.Off).toImage()
        actif = icone.pixmap(22, 22, QIcon.Normal, QIcon.On).toImage()
        self.assertFalse(repos.isNull())
        self.assertNotEqual(repos, actif)            # accent quand la page est affichée


class TestBarresEtPied(Base):
    def test_profil(self):
        barre = coque.BarreHaute()
        barre.regler_profil("bae146-jf  (B461)")
        self.assertEqual(barre.profil.text(), "Profil  bae146-jf  (B461)")
        self.assertEqual(barre.height(), ESP["barre_haute"])

    def test_journal(self):
        pied = coque.Pied()
        vus = []
        pied.journal_bascule.connect(vus.append)
        pied.regler_journal(False, 8)
        self.assertEqual(pied.journal.text(), "Journal (8)")
        self.assertEqual(pied.journal.arrowType(), Qt.RightArrow)
        pied.regler_journal(True, 0)                 # ouvert ailleurs : pas de signal
        self.assertEqual((pied.journal.text(), vus), ("Journal", []))
        pied.journal.click()
        self.assertEqual(vus, [False])


class TestAssistant(Base):
    def test_replie_par_defaut(self):
        c = self.coque()
        self.assertTrue(c.assistant.isVisible())
        self.assertIs(c.assistant.currentWidget(), c.onglet)
        self.assertEqual(c.assistant.width(), ESP["assistant_replie"])
        # pas de vide à côté de l'onglet : les pages prennent tout le reste
        self.assertEqual(c.pages.width() + c.split.handleWidth() + c.assistant.width(),
                         c.split.width())

    def test_ouvrir_retenir_replier(self):
        c = self.coque()
        c.onglet.clique.emit()
        APP.processEvents()
        self.assertIs(c.assistant.currentWidget(), c.panneau)
        self.assertEqual(c.assistant.width(), ESP["assistant"])
        self.assertTrue(self.reglages.value(coque.CLE_OUVERT, type=bool))
        c.split.setSizes([800, 420])                 # tiré à la souris
        c._largeur_retenue()
        self.assertEqual(self.reglages.value(coque.CLE_LARGEUR, type=int), 420)
        c.panneau.bouton_replier.click()
        APP.processEvents()
        self.assertEqual(c.assistant.width(), ESP["assistant_replie"])
        c.ouvrir_assistant(True)                     # rouvert : la largeur retenue
        APP.processEvents()
        self.assertEqual(c.assistant.width(), 420)

    def test_retire(self):
        c = self.coque()
        c.activer_assistant(False)
        APP.processEvents()
        self.assertFalse(c.assistant.isVisible())
        self.assertEqual(c.pages.width(), c.split.width())     # sans trou
        nouvelle = coque.Coque(self.reglages)                  # retenu au lancement suivant
        self.assertFalse(nouvelle.assistant_actif())
        detruire(nouvelle)

    def test_onglet_au_clavier(self):
        onglet = coque.OngletVertical("Assistant")
        vus = []
        onglet.clique.connect(lambda: vus.append(1))
        from PySide6.QtGui import QKeyEvent
        onglet.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
        self.assertEqual(vus, [1])
        self.assertFalse(onglet.grab().isNull())

    def test_rien_n_est_envoye(self):
        """0.9 : la place seulement, pas encore d'assistant derrière."""
        c = self.coque()
        self.assertTrue(c.panneau.bas.isHidden())             # rien à qui poser une question


class TestPageSimulateurDansLaCoque(Base):
    def setUp(self):
        super().setUp()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope,
                          os.path.dirname(self.reglages.fileName()))
        patch = mock.patch("pepit.panel.app.remember")
        patch.start()
        self.addCleanup(patch.stop)
        from pepit.panel.app import PanelWindow
        from tests.test_page_simulateur import Concentrateur
        self.w = PanelWindow("config/avions/b738-laminar", hub=Concentrateur())
        for t in (self.w.watch, self.w.retry, self.w.tick):
            t.stop()
        self.w.balise.close()
        self.w.balise.poll = lambda now=None: []
        self.addCleanup(self.w.close)

    def test_la_page_cache_ses_doublons(self):
        journal = self.w.dans_la_coque()
        self.assertIs(journal, self.w.log)
        for w in (self.w.barre_profil, self.w.legende_label, self.w.log_btn):
            self.assertTrue(w.isHidden())
        self.assertFalse(self.w.barre_page.isHidden())          # Réaligner, Réglages X-Plane
        self.assertIs(self.w.realigner_btn.parent(), self.w.barre_page)

    def test_etat_barre(self):
        vus = []
        self.w.barre_changee.connect(lambda: vus.append(1))
        self.w._watch_xplane()
        self.assertTrue(vus)
        etat = self.w.etat_barre()
        self.assertEqual(etat["xplane"][:2], ("attente", "en attente"))
        self.assertIn("lancez X-Plane", etat["xplane"][2])
        self.assertRegex(etat["cartes"][1], r"^\d+ / \d+$")

    def test_avion_qui_n_est_pas_celui_du_profil(self):
        moteur = self.w.engine
        avions = moteur.cockpit.sim["aircraft"]
        self.addCleanup(setattr, moteur, "sim_connected", moteur.sim_connected)
        moteur.sim_connected = True
        for charge, etat in ((avions[0], "ok"), ("", "ok"), ("ZZZZ", "attente")):
            with mock.patch.object(type(moteur), "aircraft", charge):
                self.w._show_status()
            self.assertEqual(self.w.etat_barre()["xplane"][0], etat, charge)
        _etat, court, infobulle = self.w.etat_barre()["xplane"]
        self.assertEqual(court, "ZZZZ, pas l'avion du profil")
        self.assertIn(avions[0], infobulle)

    def test_profils_et_journal(self):
        lignes = self.w.liste_profils()
        choisis = [chemin for _t, chemin, choisi in lignes if choisi]
        self.assertEqual(len(choisis), 1)
        self.assertTrue(any(chemin is None for _t, chemin, _c in lignes))   # rubriques
        vus = []
        self.w.journal_change.connect(lambda: vus.append(self.w.journal_etat()))
        self.w.log_btn.setChecked(False)
        self.w._log("essai")
        self.assertEqual(self.w.journal_etat(), (False, vus[-1][1]))
        self.assertGreaterEqual(vus[-1][1], 1)


if __name__ == "__main__":
    unittest.main()
