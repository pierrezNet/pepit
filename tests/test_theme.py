"""Thème de l'interface (0.9) : jetons, palette, feuille de style, galerie."""

import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pepit.gui import jetons, qss, theme  # noqa: E402

APP = QApplication.instance() or QApplication([])
THEMES = (jetons.SOMBRE, jetons.CLAIR)


def fond():
    return APP.palette().color(QPalette.Window).name()


def style_de_base():
    """Le style sous la feuille de style (Qt l'enveloppe dans un style sans nom)."""
    feuille = APP.styleSheet()
    APP.setStyleSheet("")
    try:
        return APP.style().name().lower()
    finally:
        APP.setStyleSheet(feuille)


class CacheTemporaire(unittest.TestCase):
    """Les icônes du thème vont dans un cache jetable, pas dans ~/.cache."""

    def setUp(self):
        self.cache = tempfile.TemporaryDirectory()
        self.addCleanup(self.cache.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": self.cache.name})
        env.start()
        self.addCleanup(env.stop)


class TestJetons(unittest.TestCase):
    def test_memes_jetons_dans_les_deux_themes(self):
        self.assertEqual(set(jetons.COULEURS[jetons.SOMBRE]),
                         set(jetons.COULEURS[jetons.CLAIR]))
        self.assertEqual(set(jetons.valeurs(jetons.SOMBRE)),
                         set(jetons.valeurs(jetons.CLAIR)))

    def test_couleurs_bien_formees(self):
        for t in THEMES:
            for nom, c in jetons.COULEURS[t].items():
                self.assertRegex(c, r"^#[0-9a-f]{6}$", f"{t}.{nom}")

    def test_contraste_des_textes(self):
        """Seuils des fondations : texte ≥ 7, secondaire ≥ 4.5, discret ≥ 4.5 sur les fonds,
        états ≥ 3 (pastilles) ; afficheur ≥ 7."""
        seuils = {"texte": 7, "texte_secondaire": 4.5, "texte_discret": 4.5}
        for t in THEMES:
            c = jetons.COULEURS[t]
            for fond_ in ("fond", "fond_panneau"):
                for texte, mini in seuils.items():
                    self.assertGreaterEqual(jetons.contraste(c[texte], c[fond_]), mini,
                                            f"{t} : {texte} sur {fond_}")
                for etat in ("ok", "pilote", "lu", "attente", "erreur", "debranche"):
                    self.assertGreaterEqual(jetons.contraste(c[f"etat_{etat}"], c[fond_]), 3,
                                            f"{t} : etat_{etat} sur {fond_}")
            self.assertGreaterEqual(
                jetons.contraste(c["afficheur_chiffres"], c["fond_afficheur"]), 7, t)
            self.assertGreaterEqual(
                jetons.contraste(c["attention_texte"], c["attention_fond"]), 7, t)

    def test_contraste_des_boutons(self):
        for t in THEMES:
            for (role, etat), (fond_, _bordure, texte) in jetons.BOUTONS[t].items():
                if etat == "desactive":
                    continue                       # grisé : lisible mais en retrait
                if fond_ == "transparent":
                    fond_ = jetons.COULEURS[t]["fond"]
                self.assertGreaterEqual(jetons.contraste(texte, fond_), 4.5,
                                        f"{t} : bouton {role} {etat}")

    def test_contraste_symetrique(self):
        self.assertAlmostEqual(jetons.contraste("#000000", "#ffffff"), 21, places=1)
        self.assertEqual(jetons.contraste("#123456", "#abcdef"),
                         jetons.contraste("#abcdef", "#123456"))


class TestFeuilleDeStyle(CacheTemporaire):
    def test_aucun_jeton_oublie(self):
        for t in THEMES:
            texte = qss.rendre(t, self.cache.name)
            self.assertNotRegex(texte, r"@[a-z]", t)
            self.assertIn(jetons.COULEURS[t]["accent"], texte)

    def test_jeton_inconnu(self):
        with mock.patch.object(qss, "GABARIT", "QLabel { color: @pas_un_jeton; }"):
            with self.assertRaises(KeyError):
                qss.rendre(jetons.SOMBRE, self.cache.name)

    def test_icones_ecrites(self):
        for t in THEMES:
            chemins = qss.icones(t, self.cache.name)
            self.assertEqual(set(chemins), set(qss.ICONES))
            for chemin in chemins.values():
                svg = Path(chemin).read_text(encoding="utf-8")
                self.assertTrue(svg.startswith("<svg"), chemin)
            accent = Path(chemins["coche_accent"]).read_text(encoding="utf-8")
            self.assertIn(jetons.COULEURS[t]["accent"], accent)

    def test_icones_citees_existent(self):
        texte = qss.rendre(jetons.CLAIR, self.cache.name)
        for chemin in re.findall(r'url\("?([^")]+)"?\)', texte):
            self.assertTrue(Path(chemin).is_file(), chemin)


class TestTheme(CacheTemporaire):
    def tearDown(self):
        theme.appliquer(APP, theme.SYSTEME)       # les autres tests gardent le système

    def test_sombre_puis_clair(self):
        theme.appliquer(APP, theme.SOMBRE)
        self.assertEqual(style_de_base(), "fusion")
        self.assertEqual(fond(), jetons.COULEURS[jetons.SOMBRE]["fond"])
        self.assertEqual(theme.dessine(APP), jetons.SOMBRE)
        self.assertIn(jetons.COULEURS[jetons.SOMBRE]["accent"], APP.styleSheet())
        theme.appliquer(APP, theme.CLAIR)          # clair même si le bureau est sombre
        self.assertEqual(fond(), jetons.COULEURS[jetons.CLAIR]["fond"])
        self.assertEqual(theme.dessine(APP), jetons.CLAIR)
        self.assertEqual(APP.font().family(), jetons.POLICE)

    def test_systeme_suit_le_bureau(self):
        hints = APP.styleHints()
        with mock.patch.object(hints, "colorScheme", return_value=Qt.ColorScheme.Dark):
            self.assertEqual(theme.resolu(theme.SYSTEME), theme.SOMBRE)
        with mock.patch.object(hints, "colorScheme", return_value=Qt.ColorScheme.Light):
            self.assertEqual(theme.resolu(theme.SYSTEME), theme.CLAIR)
        with mock.patch.object(hints, "colorScheme", return_value=Qt.ColorScheme.Unknown):
            self.assertEqual(theme.resolu(theme.SYSTEME), theme.CLAIR)
        self.assertEqual(theme.resolu(theme.SOMBRE), theme.SOMBRE)

    def test_systeme_toujours_fusion(self):
        theme.appliquer(APP, theme.SYSTEME)
        self.assertEqual(style_de_base(), "fusion")
        self.assertIn(theme.dessine(APP), THEMES)

    def test_texte_grise_lisible(self):
        """Un bouton désactivé reste distinct du texte normal, dans les deux thèmes."""
        for nom in THEMES:
            p = theme.palette(nom)
            self.assertNotEqual(p.color(QPalette.Disabled, QPalette.Text),
                                p.color(QPalette.Active, QPalette.Text), nom)
            self.assertNotEqual(p.color(QPalette.Base), p.color(QPalette.Text), nom)

    def test_reglage_lu(self):
        with tempfile.NamedTemporaryFile(suffix=".conf", delete=False) as f:
            fichier = f.name
        self.addCleanup(os.unlink, fichier)
        reglages = QSettings(fichier, QSettings.IniFormat)
        self.assertEqual(theme.lire(reglages), theme.SYSTEME)     # rien d'enregistré
        reglages.setValue(theme.CLE, theme.SOMBRE)
        self.assertEqual(theme.lire(reglages), theme.SOMBRE)
        reglages.setValue(theme.CLE, "violet")                    # valeur inconnue
        self.assertEqual(theme.lire(reglages), theme.SYSTEME)


class TestGalerie(CacheTemporaire):
    def tearDown(self):
        theme.appliquer(APP, theme.SYSTEME)

    def test_se_construit_dans_les_deux_themes(self):
        from pepit.gui import galerie
        for t in THEMES:
            theme.appliquer(APP, t)
            g = galerie.Galerie()
            g.resize(1280, 1000)
            g.show()
            APP.processEvents()
            self.assertFalse(g.grab().isNull(), t)
            g.close()
            g.deleteLater()


if __name__ == "__main__":
    unittest.main()
