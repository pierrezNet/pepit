"""Page Périphériques (0.9) : barre de page (USB / Wi-Fi, colonnes), tableau, journal
commun dans la coque ; l'historique garde le français et l'affichage le retraduit. Sans
matériel : un faux veilleur et de faux périphériques ; aucun port série ouvert."""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject, QSettings, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pepit import langues  # noqa: E402
from pepit.hw import usb  # noqa: E402
from pepit.hw.names import Names  # noqa: E402

APP = QApplication.instance() or QApplication([])

HUB = usb.UsbDevice("1-4", "1a40", "0101", "", "USB 2.0 Hub [MTT]", "", "480", 100, "09")
SERIE = usb.UsbDevice("1-10", "1a86", "7523", "", "USB2.0-Serial", "", "12", 96, "ff",
                      (usb.Node("/dev/ttyUSB0", "serie", True),))


class Veilleur(QObject):
    updated = Signal(list)
    live = True

    def __init__(self, dossier):
        super().__init__()
        self.history = usb.History(os.path.join(dossier, "peripheriques.yaml"))
        self.names = Names(os.path.join(dossier, "noms.yaml"))
        self.devices, self.net_devices, self.iocp_ports = [], [], []

    def brancher(self, *devices):
        self.devices = list(devices)
        self.updated.emit(self.history.update(self.devices, "usb"))

    def refresh(self):
        pass


class Vide:
    def trouves(self):
        return []


class Base(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.dossier.name)
        for p in (mock.patch("pepit.hw.nano.sondeur", lambda: Vide()),
                  mock.patch("pepit.gui.peripheriques.remember", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        from pepit.gui.peripheriques import PeripheriquesPage
        self.veilleur = Veilleur(self.dossier.name)
        self.veilleur.brancher(HUB, SERIE)
        self.page = PeripheriquesPage(self.veilleur)

    def tearDown(self):
        self.page.close()
        self.page.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        langues.choisir("fr")
        self.dossier.cleanup()

    def colonne(self, cle, table=None):
        from pepit.gui.peripheriques import COLUMNS
        return [c for c, _t in COLUMNS].index(cle)


class TestPage(Base):
    def test_programmer_une_carte_debranchee_dit_pourquoi(self):
        """Une carte de l'historique n'a pas « Programmer… » : la ligne grisée l'explique."""
        self.veilleur.brancher(HUB)
        vus = [{x.text(): x.isEnabled() for x in self.page._menu(cle).actions()}
               for cle in (SERIE.key, HUB.key)]
        self.assertIs(vus[0]["Programmer en carte Pepit… (débranchée)"], False)
        self.assertFalse([t for t in vus[1] if "Programmer" in t])
        self.veilleur.brancher(HUB, SERIE)
        self.assertIn("Programmer en carte Pepit…",
                      [x.text() for x in self.page._menu(SERIE.key).actions()])

    def test_onglets_et_resume(self):
        p = self.page
        self.assertEqual(p.onglets.button(0).text(), "USB (2)")
        self.assertIn("2 branchés", p.summary.text())
        p.onglets.button(1).setChecked(True)
        self.assertEqual(p.stack.currentIndex(), 1)
        self.assertIn("0 connectée", p.summary.text())

    def test_colonnes_masquees_puis_montrees(self):
        p = self.page
        vitesse = self.colonne("vitesse")
        self.assertTrue(p.table.isColumnHidden(vitesse))
        self.assertEqual(p.colonnes.text(), "Colonnes : 8 / 11")
        p.colonnes.menu().aboutToShow.emit()
        action = next(a for a in p.colonnes.menu().actions() if a.text() == "Vitesse")
        action.setChecked(True)
        self.assertFalse(p.table.isColumnHidden(vitesse))
        self.assertEqual(p.colonnes.text(), "Colonnes : 9 / 11")
        self.assertNotIn("Périphérique", [a.text() for a in p.colonnes.menu().actions()])

    def test_debranche_en_retrait(self):
        self.veilleur.brancher(SERIE)                       # le concentrateur débranché
        p = self.page
        ligne = next(r for r in range(p.table.rowCount())
                     if p.table.item(r, 1).text() == "USB 2.0 Hub [MTT]")
        from pepit.gui import theme
        self.assertEqual(p.table.item(ligne, 1).foreground().color(),
                         theme.couleur("texte_discret"))
        self.assertEqual(p.table.item(ligne, self.colonne("pepit")).text(), "concentrateur USB")

    def test_journal_commun_dans_la_coque(self):
        recus = []
        self.page.dans_la_coque(recus.append)
        self.veilleur.brancher(HUB)                         # le port série débranché
        self.assertTrue(any("débranché" in t and "USB2.0-Serial" in t for t in recus), recus)
        self.assertEqual(self.page.journal.count(), 0)
        self.assertTrue(self.page.bas.isHidden())


class TestHistoriqueEnFrancais(Base):
    def test_garde_le_francais_et_retraduit(self):
        langues.choisir("en")
        self.veilleur.brancher(SERIE)                       # le concentrateur débranché
        seen = next(s for s in self.veilleur.history.seen.values() if s.vid_pid == "1a40:0101")
        self.assertEqual(seen.pepit, "concentrateur USB")
        self.assertEqual(usb.affichable(seen.pepit), "USB hub")

    def test_retraduire_les_modeles(self):
        langues.choisir("en")
        self.assertEqual(usb.affichable("carte IOCP, variables 201 à 203, 210 à 215"),
                         "IOCP card, variables 201 to 203, 210 to 215")
        self.assertEqual(usb.affichable("Saitek (non pris en charge)"), "Saitek (not supported)")
        self.assertEqual(usb.affichable("rien de connu"), "rien de connu")
        with langues.en_francais():
            self.assertEqual(langues.tr("concentrateur USB"), "concentrateur USB")
        self.assertEqual(langues.tr("concentrateur USB"), "USB hub")


if __name__ == "__main__":
    unittest.main()
