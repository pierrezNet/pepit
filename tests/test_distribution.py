"""Distribution : réglages hors du programme, programmation des cartes, nouvelles versions."""

import errno
import hashlib
import io
import os
import tarfile
import tempfile
import unittest
from pathlib import Path

from pepit import chemins, maj
from pepit.hw import programmer
from pepit.hw.hub import DeviceHub


class TestChemins(unittest.TestCase):
    def test_premier_lancement(self):
        with tempfile.TemporaryDirectory() as d:
            prog, regl = Path(d, "prog"), Path(d, "Pepit")
            (prog / "config" / "avions" / "exemple" ).mkdir(parents=True)
            (prog / "config" / "avions" / "exemple" / "sim.yaml").write_text("sim: {}\n")
            (prog / "config" / "materiel.yaml").write_text("cartes: {}\n")
            (prog / "config" / "fdbus.yaml").write_text("x: 1\n")      # propre au poste
            copies = chemins.preparer(prog, regl)
            self.assertTrue((regl / "config" / "avions" / "exemple" / "sim.yaml").is_file())
            self.assertTrue((regl / "config" / "materiel.yaml").is_file())
            self.assertFalse((regl / "config" / "fdbus.yaml").exists())
            self.assertEqual(len(copies), 2)
            (regl / "config" / "materiel.yaml").write_text("à moi\n")
            (prog / "config" / "avions" / "nouveau").mkdir()
            (prog / "config" / "avions" / "nouveau" / "a.yaml").write_text("{}\n")
            copies = chemins.preparer(prog, regl)                     # nouvelle version
            self.assertEqual([p.name for p in copies], ["nouveau"])
            self.assertEqual((regl / "config" / "materiel.yaml").read_text(), "à moi\n")
            self.assertEqual(chemins.preparer(prog, prog), [])        # clone : rien

    def test_clone(self):
        self.assertTrue(chemins.DEPOT)
        self.assertEqual(chemins.REGLAGES, chemins.PROGRAMME)


class TestProgrammer(unittest.TestCase):
    def test_version(self):
        self.assertIsNotNone(programmer.version_fournie())
        with tempfile.TemporaryDirectory() as d:
            Path(d, "pepit_nano.ino").write_text('const char VERSION[] = "7";  // x\n')
            self.assertEqual(programmer.version_fournie(d), "7")
        self.assertTrue(programmer.plus_ancienne("1", "2"))
        self.assertFalse(programmer.plus_ancienne("2", "2"))
        self.assertTrue(programmer.plus_ancienne(None, "2"))

    def test_fichier(self):
        with tempfile.TemporaryDirectory() as d:
            source, compiles = Path(d, "src"), Path(d, "firmware")
            source.mkdir()
            ino = source / "pepit_nano.ino"
            ino.write_text("x")
            self.assertIsNone(programmer.fichier("nano", compiles, source))
            build = source / ".pio" / "build" / "nano" / "firmware.hex"
            build.parent.mkdir(parents=True)
            build.write_text(":00000001FF\n")
            os.utime(ino, (1, 1))
            self.assertEqual(programmer.fichier("nano", compiles, source), build)
            os.utime(ino, None)
            os.utime(build, (1, 1))                    # source modifiée depuis : à recompiler
            self.assertIsNone(programmer.fichier("nano", compiles, source))
            compiles.mkdir()
            publie = compiles / "pepit_nano-d1_mini.bin"
            publie.write_bytes(b"\xe9")
            self.assertEqual(programmer.fichier("d1mini", compiles, source), publie)

    def test_nano_r4(self):
        from pepit.hw import nano
        self.assertIn("2341:0074", nano.PUCES)                 # reconnue par le sondeur
        self.assertIn("IDE Arduino", programmer.non_programmable("2341:0074"))
        self.assertIsNone(programmer.non_programmable("1a86:7523"))

    def test_commandes(self):
        c = programmer.commande("nano_ancien", "/dev/ttyUSB0", "/x/p.hex")
        self.assertEqual(c[0], "avrdude")
        self.assertIn("57600", c)
        self.assertIn("flash:w:/x/p.hex:i", c)
        c = programmer.commande("d1mini", "/dev/ttyUSB0", "/x/p.bin")
        self.assertEqual(c[1:4], ["-m", "esptool", "--port"])
        self.assertEqual(c[-3:], ["write-flash", "0x0", "/x/p.bin"])
        self.assertTrue(programmer.ancien_chargeur("avrdude: stk500_recv(): programmer is not"
                                                   " responding"))
        self.assertFalse(programmer.ancien_chargeur("avrdude done.  Thank you."))


class TestIdentifier(unittest.TestCase):
    """Avant d'effacer une carte : ce qu'elle contient (le radar pris pour la D1 mini)."""

    def _avec(self, texte):
        import threading
        from tests.test_nano import FauxNano
        n = FauxNano()
        try:
            if texte:
                threading.Timer(0.2, n.ecrire, [texte]).start()
            return programmer.identifier(n.chemin, attente=0.8)
        finally:
            n.fermer()

    def test_autre_programme(self):
        sorte, lignes = self._avec("PEPIT RADAR 1.0\r\n")
        self.assertEqual((sorte, lignes), (programmer.AUTRE, ["PEPIT RADAR 1.0"]))

    def test_programme_generique(self):
        sorte, accueil = self._avec("PEPIT NANO 3 entrees=2-12 ecran=aucun carte=d1mini\n")
        self.assertEqual((sorte, accueil["carte"], accueil["version"]),
                         (programmer.GENERIQUE, "d1mini", "3"))

    def test_carte_muette(self):
        self.assertEqual(self._avec(""), (programmer.MUET, []))

    def test_mega(self):
        self.assertIn("n'existe pas", programmer.non_programmable("2341:0042"))


class TestIconeBureau(unittest.TestCase):
    def test_pepit_desktop(self):
        """Une seule entrée « Pepit » au menu : la dernière page, les trois pages au clic
        droit ; les anciennes entrées (une par page) sont retirées."""
        from pepit.app import bureau
        with tempfile.TemporaryDirectory() as d:
            Path(d, "pepit-cartes.desktop").write_text("[Desktop Entry]\n")
            Path(d, "autre.desktop").write_text("[Desktop Entry]\n")
            self.assertTrue(bureau.installer(d))
            texte = Path(d, "pepit.desktop").read_text()
            self.assertIn("StartupWMClass=Pepit", texte)
            self.assertNotIn("NoDisplay", texte)
            self.assertIn("favicon.svg", texte)
            self.assertIn("/bin/pepit-app\n", texte)
            self.assertIn("Actions=simulateur;cartes;peripheriques;", texte)
            self.assertIn("[Desktop Action cartes]\nName=Cartes\nName[en]=Cards\n", texte)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()),
                             ["autre.desktop", "pepit.desktop"])
            self.assertFalse(bureau.installer(d))               # déjà à jour : rien
        installe = bureau.contenu(Path("/x/.local/share/pepit/versions/0.3.0"), "/x/.local/bin")
        self.assertIn("/x/.local/share/pepit/courante/docs/assets/favicon.svg", installe)
        self.assertIn("Exec=/x/.local/bin/pepit-simulateur\n", installe)


class FausseCarte:
    def __init__(self, info):
        self.info, self.alive, self.stopped = info, True, False

    def start(self):
        return self

    def stop(self):
        self.stopped = True


class TestReservation(unittest.TestCase):
    def test_port_reserve(self):
        from pepit.hw.cards import PEPIT_NANO
        from pepit.hw.hidraw import HidInfo
        from pepit.hw.manager import Detected
        d = Detected(HidInfo("/dev/ttyUSB0", "Pepit Nano", "PEPIT-GENERIQUE", "Pepit", "1-3",
                             "1a86:7523"), PEPIT_NANO)
        hub = DeviceHub(scan=lambda: [d], make_card=lambda det: FausseCarte(det.info))
        carte = hub.open(d)
        hub.reserver("/dev/ttyUSB0")
        self.assertTrue(carte.stopped)                 # refermée pour le téléversement
        with self.assertRaises(OSError) as e:
            hub.open(d)
        self.assertEqual(e.exception.errno, errno.EBUSY)
        hub.liberer("/dev/ttyUSB0")
        self.assertIsNot(hub.open(d), carte)


def archive(dossier, fichiers):
    """Archive .tar.gz en mémoire : {chemin: contenu}."""
    tampon = io.BytesIO()
    with tarfile.open(fileobj=tampon, mode="w:gz") as tar:
        for nom, contenu in fichiers.items():
            info = tarfile.TarInfo(nom)
            info.size = len(contenu)
            tar.addfile(info, io.BytesIO(contenu))
    Path(dossier).write_bytes(tampon.getvalue())
    return Path(dossier)


class TestMaj(unittest.TestCase):
    def test_nouveautes(self):
        with tempfile.TemporaryDirectory() as d:
            journal = Path(d, "CHANGELOG.md")
            journal.write_text("# Nouveautés\n\n## 0.4.0\n\n- quatre\n\n## 0.3.1\n\n- trois un\n\n"
                               "## 0.3.0\n\n- trois\n")
            texte = maj.nouveautes("0.3.0", "0.4.0", journal)
            self.assertIn("- quatre", texte)
            self.assertIn("- trois un", texte)
            self.assertNotIn("- trois\n", texte)                 # déjà vue
            self.assertLess(texte.index("0.4.0"), texte.index("0.3.1"))
            self.assertEqual(maj.nouveautes("0.4.0", "0.4.0", journal), "")
        self.assertIn("## 0.4.0", maj.nouveautes("0.3.1", "0.4.0"))    # le vrai journal

    def test_versions(self):
        self.assertTrue(maj.plus_recente("v0.10.0", "0.9.3"))
        self.assertFalse(maj.plus_recente("0.1.0", "0.1.0"))
        self.assertEqual(maj.cle("v1.2.3"), (1, 2, 3))

    def test_publication(self):
        donnees = {"tag_name": "v0.2.0", "body": "Nouveautés", "html_url": "https://x/r",
                   "assets": [{"name": "installer-pepit.sh", "browser_download_url": "a"},
                              {"name": "pepit-0.2.0.tar.gz", "browser_download_url": "https://x/t",
                               "digest": "sha256:abcd"}]}
        p = maj.lire_publication(donnees)
        self.assertEqual((p.version, p.archive, p.empreinte), ("0.2.0", "https://x/t", "abcd"))
        self.assertIsNone(maj.lire_publication({"tag_name": "v0.2.0", "assets": []}))

    def test_installation(self):
        with tempfile.TemporaryDirectory() as d:
            racine = Path(d)
            (racine / "venv").mkdir()
            prog = racine / "versions" / "0.1.0"
            prog.mkdir(parents=True)
            self.assertEqual(maj.installation(prog), racine.resolve())
        self.assertIsNone(maj.installation())          # ce clone

    def test_telecharger(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d, "src.bin")
            src.write_bytes(b"pepit")
            bonne = hashlib.sha256(b"pepit").hexdigest()
            dest = maj.telecharger(src.as_uri(), Path(d, "a"), bonne, ecrire=lambda t: None)
            self.assertEqual(Path(dest).read_bytes(), b"pepit")
            with self.assertRaises(OSError):
                maj.telecharger(src.as_uri(), Path(d, "b"), "00" * 32, ecrire=lambda t: None)
            self.assertFalse(Path(d, "b").exists())

    def test_extraire(self):
        with tempfile.TemporaryDirectory() as d:
            a = archive(Path(d, "a.tar.gz"), {"pepit-0.2.0/pepit/__init__.py": b"",
                                              "pepit-0.2.0/requirements.txt": b""})
            cible = maj.extraire(a, Path(d, "versions"), "0.2.0")
            self.assertTrue((cible / "pepit" / "__init__.py").is_file())
            self.assertEqual(sorted(p.name for p in Path(d, "versions").iterdir()), ["0.2.0"])
            mauvaise = archive(Path(d, "m.tar.gz"), {"../evasion.txt": b"x"})
            with self.assertRaises(Exception):
                maj.extraire(mauvaise, Path(d, "versions"), "0.3.0")
            self.assertFalse(Path(d, "evasion.txt").exists())

    def test_finir(self):
        with tempfile.TemporaryDirectory() as d:
            racine = Path(d, "pepit")
            for v in ("0.1.0", "0.2.0", "0.3.0"):
                (racine / "versions" / v).mkdir(parents=True)
            (racine / "venv").mkdir()
            bin_dir, menu = Path(d, "bin"), Path(d, "apps")
            maj.finir(racine / "versions" / "0.3.0", racine, bin_dir, menu, pip=False,
                      ecrire=lambda t: None)
            self.assertEqual(os.readlink(racine / "courante"), "versions/0.3.0")
            lanceur = (bin_dir / "pepit-cartes").read_text()
            self.assertIn(f'PYTHONPATH="{racine / "courante"}"', lanceur)
            self.assertIn("--page cartes", lanceur)
            self.assertTrue(os.access(bin_dir / "pepit", os.X_OK))
            self.assertTrue(os.access(bin_dir / "pepit-app", os.X_OK))
            self.assertEqual([p.name for p in menu.iterdir()], ["pepit.desktop"])
            self.assertIn(f"Exec={bin_dir / 'pepit-app'}", (menu / "pepit.desktop").read_text())
            self.assertEqual(sorted(p.name for p in (racine / "versions").iterdir()),
                             ["0.2.0", "0.3.0"])          # la précédente est gardée



class TestAccordMisesAJour(unittest.TestCase):
    """« Non » au premier lancement n'est pas définitif : la case du menu le change."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QSettings
        with tempfile.NamedTemporaryFile(suffix=".conf", delete=False) as f:
            self.fichier = f.name
        self.settings = QSettings(self.fichier, QSettings.IniFormat)

    def tearDown(self):
        os.unlink(self.fichier)

    def test_changer_d_avis(self):
        from pepit.gui.maj_dialog import JOUR, Verifieur
        v = Verifieur(self.settings)
        self.assertIsNone(v.accord())                         # question pas encore posée
        self.settings.setValue("maj/accord", False)           # « Non » une version plus tôt
        self.settings.setValue("maj/derniere", 1000.0)
        self.assertFalse(v.peut_verifier(maintenant=1000.0 + 2 * JOUR))
        v.changer_accord(True)                                # coché dans le menu
        self.assertIs(v.accord(), True)
        self.assertTrue(v.peut_verifier())                     # tout de suite, sans délai
        v.changer_accord(False)
        self.assertIs(v.accord(), False)
        self.assertFalse(v.peut_verifier())

if __name__ == "__main__":
    unittest.main()
