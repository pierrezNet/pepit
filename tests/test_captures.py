"""Le script de captures (tests/captures.py) : une langue, un thème, tout ce qu'il sait
capturer, dans un dossier jetable ; les images ont la taille attendue."""

import os
import shutil
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QSettings  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])


class TestCaptures(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dossier, True)
        self.reglages = os.path.join(self.dossier, "reglages")
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.reglages)

    def tearDown(self):
        from pepit.gui import theme
        # le script règle ses propres réglages jetables : les suivants retrouvent les nôtres
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.reglages)
        theme.appliquer(APP, theme.SYSTEME)
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_une_langue_un_theme(self):
        from pepit import langues
        from tests import captures
        sortie = os.path.join(self.dossier, "images")
        faites = captures.capturer(sortie, langues=("en",), themes=("clair",))
        noms = sorted(os.path.basename(f) for f in faites)
        self.assertEqual(noms, sorted(os.listdir(sortie)))
        self.assertEqual(len(noms), 3 * 2 + 4)          # 3 pages × 2, 4 étapes
        self.assertIn("fenetre-en-clair-cartes-assistant.png", noms)
        self.assertIn("assistant-en-clair-2-choisir.png", noms)
        tailles = {n.split("-")[0]: QImage(os.path.join(sortie, n)).size() for n in noms}
        self.assertEqual((tailles["fenetre"].width(), tailles["fenetre"].height()), (1280, 800))
        self.assertEqual((tailles["assistant"].width(), tailles["assistant"].height()),
                         (1000, 720))
        self.assertEqual(langues.langue(), "fr")          # la langue d'avant, rendue

    def test_images_de_la_doc(self):
        from tests import captures
        sortie = os.path.join(self.dossier, "doc")
        faites = captures.capturer(sortie, doc=True)
        self.assertEqual(sorted(os.path.basename(f) for f in faites),
                         sorted(f"{n}.png" for n in captures.DOC))
        racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pages = "".join(open(os.path.join(d, f), encoding="utf-8").read()
                        for d, _s, fs in os.walk(os.path.join(racine, "docs")) for f in fs
                        if f.endswith(".md"))
        for n in captures.DOC:                         # chacune sert dans une page
            self.assertIn(f"assets/images/{n}.png", pages)

    def test_choix_inconnu_refuse(self):
        from tests import captures
        with self.assertRaises(SystemExit), mock_stderr():
            captures.main(["--langues", "de"])


def mock_stderr():
    import io
    from contextlib import redirect_stderr
    return redirect_stderr(io.StringIO())


if __name__ == "__main__":
    unittest.main()
