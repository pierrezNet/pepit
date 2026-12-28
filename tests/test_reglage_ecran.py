"""Régler une carte écran au câble USB (hw/reglage_ecran.py) et la programmer depuis Pepit :
une fausse carte au bout d'un pseudo-terminal, jamais de vrai port."""

import fcntl
import os
import select
import tempfile
import termios
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pepit.hw import programmer, reglage_ecran as rg
from pepit.hw.reglage_ecran import Reglages
from pepit.hw.serial_link import ouvrir_port
from tests.test_nano import FauxNano


class FausseCarteUsb(FauxNano):
    """Fait ce que fait lireSerie() du programme ; `wifis` : états annoncés l'un après
    l'autre une fois réglée (le dernier reste)."""

    def __init__(self, wifis=("essai", "ok"), ssid="", accepte=True):
        super().__init__()
        self.wifis, self.ssid, self.accepte = list(wifis), ssid, accepte
        self.recues, self.reglee, self._fin = [], False, False
        self.fil = threading.Thread(target=self._tourner, daemon=True)
        self.fil.start()

    def _tourner(self):
        tampon = b""
        while not self._fin:
            if not select.select([self.fd], [], [], 0.05)[0]:
                continue
            try:
                tampon += os.read(self.fd, 1024)
            except OSError:
                return
            while b"\n" in tampon:
                ligne, tampon = tampon.split(b"\n", 1)
                self._ligne(ligne.decode().strip())

    def _ligne(self, ligne):
        if ligne == "?":
            wifi = "sans"
            if self.reglee:
                wifi = self.wifis.pop(0) if len(self.wifis) > 1 else self.wifis[0]
            ip = "192.168.1.39" if wifi == "ok" else "0.0.0.0"
            self.ecrire("PEPIT-ECRAN version=1 ecran=st7687s largeur=128 hauteur=128 rond=1"
                        f" programme=1 wifi={wifi} ip={ip} pepit=0 port=8094"
                        f" nom={b'pepit-ecran'.hex()} ssid={self.ssid.encode().hex()} hote=\n")
        elif ligne.startswith("R "):
            self.recues.append(ligne)
            self.reglee = self.accepte
            self.ecrire("REGLE\n" if self.accepte else "ERREUR\n")

    def rouvrir(self, chemin, vitesse):
        """Un vrai port perd son exclusivité en se fermant ; ici, l'autre bout reste ouvert."""
        fcntl.ioctl(self._esclave, termios.TIOCNXCL)
        return ouvrir_port(chemin, vitesse)

    def fermer(self):
        self._fin = True
        self.fil.join(2)
        super().fermer()


class TestReglages(unittest.TestCase):
    def test_trame(self):
        t = Reglages("Chez moi é", "mot de passe", "salon", 8095, "192.168.1.20").trame().decode()
        champs = dict(m.split("=") for m in t.split()[1:])
        self.assertTrue(t.startswith("R ") and t.endswith("\n"))
        self.assertEqual(bytes.fromhex(champs["ssid"]).decode(), "Chez moi é")
        self.assertEqual(bytes.fromhex(champs["cle"]).decode(), "mot de passe")
        self.assertEqual(champs["port"], "8095")

    def test_mot_de_passe_garde_ou_vide(self):
        self.assertNotIn("cle=", Reglages("x").trame().decode())
        self.assertIn(" cle= ", Reglages("x", "").trame().decode())

    def test_mot_de_passe_jamais_montre(self):
        self.assertNotIn("secret-wifi", repr(Reglages("x", "secret-wifi")))

    def test_erreurs(self):
        self.assertIsNone(Reglages("x", "12345678").erreur())
        self.assertIsNone(Reglages("x").erreur())
        for mauvais in (Reglages(""), Reglages("é" * 17), Reglages("x", "court"),
                        Reglages("x", nom="mon écran"), Reglages("x", nom="-a"),
                        Reglages("x", port=80), Reglages("x", hote="pas une adresse")):
            self.assertIsNotNone(mauvais.erreur(), mauvais)

    def test_ligne_la_plus_longue_tient_dans_la_carte(self):
        ino = (programmer.ARDUINO / "pepit_ecran" / "pepit_ecran.ino").read_text()
        r = Reglages("s" * 32, "c" * 64, "n" * 32, 65535, "h" * 63)
        self.assertLess(len(r.trame()), 700)
        self.assertIn("ligne.length() < 700", ino)
        self.assertIn("setRxBufferSize(1024)", ino)


class TestRegler(unittest.TestCase):
    def carte(self, **k):
        c = FausseCarteUsb(**k)
        self.addCleanup(c.fermer)
        return c

    def test_reussi(self):
        carte, etapes = self.carte(), []
        ok, texte = rg.regler(carte.chemin, Reglages("maison", "12345678"), etapes.append)
        self.assertTrue(ok, texte)
        self.assertIn("192.168.1.39", texte)
        self.assertEqual(len(carte.recues), 1)
        self.assertEqual(len(etapes), 3)

    def test_wifi_refuse_ou_absent(self):
        with mock.patch.object(rg, "WIFI", 1.5):
            for etat, mot in (("refuse", "mot de passe"), ("absent", "2,4 GHz")):
                ok, texte = rg.regler(self.carte(wifis=[etat]).chemin, Reglages("m", "12345678"))
                self.assertFalse(ok)
                self.assertIn(mot, texte)

    def test_refus_passager(self):
        carte = self.carte(wifis=["refuse", "essai", "ok"])
        self.assertTrue(rg.regler(carte.chemin, Reglages("m", "12345678"))[0])

    def test_reglages_faux_rien_envoye(self):
        carte = self.carte()
        self.assertFalse(rg.regler(carte.chemin, Reglages(""))[0])
        self.assertEqual(carte.recues, [])

    def test_carte_muette(self):
        n = FauxNano()
        self.addCleanup(n.fermer)
        with mock.patch.object(rg, "PRESENCE", 0.4):
            ok, texte = rg.regler(n.chemin, Reglages("m", "12345678"))
        self.assertFalse(ok)
        self.assertIn("ne répond pas", texte)

    def test_carte_refuse_les_reglages(self):
        self.assertFalse(rg.regler(self.carte(accepte=False).chemin, Reglages("m"))[0])

    def test_abandon(self):
        t0 = time.monotonic()
        ok, _ = rg.regler(self.carte(wifis=["essai"]).chemin, Reglages("m"),
                          annule=lambda: time.monotonic() - t0 > 0.5)
        self.assertFalse(ok)
        self.assertLess(time.monotonic() - t0, 2)


class TestProgrammerEcran(unittest.TestCase):
    def test_identifier(self):
        c = FausseCarteUsb(ssid="maison")
        self.addCleanup(c.fermer)
        sorte, detail = programmer.identifier(c.chemin, attente=0.6)
        self.assertEqual((sorte, detail["ecran"], detail["ssid"]),
                         (programmer.CARTE_ECRAN, "st7687s", "maison"))

    def test_messages_du_chargeur_ne_sont_pas_un_programme(self):
        for lignes, attendu in ((["rst:0x1 (POWERON_RESET),boot:0x13", "load:0x3fff0030,len:1184"],
                                 programmer.MUET),
                                (["rst:0x1 (POWERON_RESET)", "wifi : echec"], programmer.AUTRE)):
            n = FauxNano()
            threading.Timer(0.1, n.ecrire, ["\r\n".join(lignes) + "\r\n"]).start()
            sorte, _ = programmer.identifier(n.chemin, attente=0.4)
            n.fermer()
            self.assertEqual(sorte, attendu)

    def test_puces(self):
        from pepit.hw import nano
        self.assertIn("10c4:ea60", programmer.PUCES)
        self.assertNotIn("10c4:ea60", nano.PUCES)       # jamais sondée d'office

    def test_commande_garde_les_reglages(self):
        """Fichiers d'une version publiée ; rien ne s'écrit dans la zone des réglages (NVS)."""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "pepit_ecran-st7687s.bin")
            p.write_bytes(b"\xe9" * 100)
            self.assertIsNone(programmer.fichier("ecran_st7687s", d, d))     # incomplet
            for n in ("bootloader", "partitions", "boot_app0"):
                Path(d, f"pepit_ecran-st7687s-{n}.bin").write_bytes(b"x" * 0x1000)
            self.assertEqual(programmer.fichier("ecran_st7687s", d, d), p)
            c = programmer.commande("ecran_st7687s", "/dev/ttyUSB0", p)
            self.assertEqual(c[c.index("write-flash") + 1::2], ["0x1000", "0x8000", "0xe000", "0x10000"])
            for adresse, f in programmer.morceaux(p):
                debut, fin = int(adresse, 16), int(adresse, 16) + f.stat().st_size
                self.assertFalse(debut < 0xE000 and fin > 0x9000, adresse)

    def test_publication_donne_les_memes_noms(self):
        yml = (programmer.ARDUINO.parent / ".github/workflows/publier.yml").read_text()
        for _adresse, f in programmer.morceaux("pepit_ecran-st7687s.bin"):
            self.assertIn('"$F' + f.name.removeprefix("pepit_ecran-st7687s") + '"', yml)
        self.assertIn('firmware/pepit_ecran-st7687s"', yml)


class TestFenetre(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def fenetre(self, carte):
        from pepit.gui.programmer_dialog import ProgrammerDialog
        self.addCleanup(carte.fermer)
        # la fausse carte vit dans ce processus : son port y est forcément ouvert
        for p in (mock.patch("pepit.gui.programmer_dialog.nano.sondeur"),
                  mock.patch("pepit.gui.programmer_dialog._ouvert_par_pepit", return_value=False),
                  mock.patch.object(rg, "ouvrir_port", carte.rouvrir)):
            p.start()
            self.addCleanup(p.stop)
        hub = mock.Mock(cards={})
        d = ProgrammerDialog(carte.chemin, hub, vid_pid="10c4:ea60")
        self.addCleanup(d.deleteLater)
        self.attendre(lambda: d._contenu is not None)
        return d, hub

    def attendre(self, condition, delai=8):
        fin = time.monotonic() + delai
        while not condition():
            self.assertLess(time.monotonic(), fin, "trop long")
            self.app.processEvents()
            time.sleep(0.01)

    def test_reglages_seuls(self):
        carte = FausseCarteUsb(ssid="maison")
        d, hub = self.fenetre(carte)
        finis = []
        d.termine.connect(finis.append)
        self.assertEqual(d._cle(), "ecran_st7687s")          # reconnue toute seule
        self.assertFalse(d.regler_seul.isHidden())
        self.assertEqual(d.reglages.ssid.text(), "maison")
        self.assertIsNone(d.reglages.reglages().cle)         # mot de passe gardé
        d.reglages.ssid.setText("autre")
        self.assertEqual(d.reglages.reglages().cle, "")
        d.reglages.cle.setText("court")
        self.assertFalse(d.regler_seul.isEnabled())
        d.reglages.cle.setText("secret-wifi")
        self.assertTrue(d.regler_seul.isEnabled())
        d.regler_seul.click()
        hub.reserver.assert_called_with(carte.chemin)
        self.attendre(lambda: d._reglage is None)
        hub.liberer.assert_called_with(carte.chemin)
        self.assertIn("192.168.1.39", d.etat.text())
        self.assertNotIn("secret-wifi", d.journal.toPlainText())
        self.assertEqual((d.reglages.cle.text(), finis), ("", []))

    def test_televerser_puis_regler(self):
        carte = FausseCarteUsb()
        d, _hub = self.fenetre(carte)
        finis = []
        d.termine.connect(finis.append)
        d.reglages.ssid.setText("maison")
        d.reglages.cle.setText("secret-wifi")
        with mock.patch.object(programmer, "fichier", return_value=Path("/x.bin")), \
                mock.patch.object(programmer, "commande", return_value=["true"]):
            d._verifier()
            d.go.click()
            self.attendre(lambda: finis)
        self.assertEqual((finis, len(carte.recues)), ([True], 1))
        self.assertIn("exemple-ecran-esp32", d.etat.text())
        self.assertNotIn("secret-wifi", d.journal.toPlainText())

    def test_fermee_pendant_le_reglage(self):
        carte = FausseCarteUsb(wifis=["essai"])
        d, hub = self.fenetre(carte)
        d.reglages.ssid.setText("maison")
        d.regler_seul.click()
        self.attendre(lambda: carte.recues)
        d.close()
        hub.liberer.assert_called_with(carte.chemin)
        self.app.processEvents()

    def test_nano_sans_reglages_de_carte_ecran(self):
        carte = FausseCarteUsb()
        d, _hub = self.fenetre(carte)
        d.modele.setCurrentIndex(d.modele.findData("nano"))
        self.assertTrue(d.reglages.isHidden() and d.regler_seul.isHidden())


if __name__ == "__main__":
    unittest.main()
