"""Langue de l'interface : choix, fichiers .po, relevé des textes du code."""

import tempfile
import unittest
from pathlib import Path

from pepit import langues
from pepit.langues import extraire

PO = r'''# essai
msgid ""
msgstr ""
"Language: en\n"

#: pepit/a.py
msgid "Carte introuvable"
msgstr "Card not found"

msgid "{n} carte"
msgid_plural "{n} cartes"
msgstr[0] "{n} card"
msgstr[1] "{n} cards"

#, fuzzy
msgid "Clair"
msgstr "Bright"

msgid "Sur deux "
"lignes\n"
"avec \"guillemets\""
msgstr "On two lines\n"
"with \"quotes\""

msgid "Pas traduit"
msgstr ""
'''


class TestLangue(unittest.TestCase):
    def tearDown(self):
        langues.choisir("fr")

    def test_langue_du_systeme(self):
        self.assertEqual(langues.langue_systeme({"LANG": "fr_FR.UTF-8"}), "fr")
        self.assertEqual(langues.langue_systeme({"LANG": "de_DE.UTF-8"}), "en")
        self.assertEqual(langues.langue_systeme({"LANGUAGE": "en_GB:fr", "LANG": "fr_FR"}), "en")
        self.assertEqual(langues.langue_systeme({"LC_ALL": "C", "LANG": "fr_FR.UTF-8"}), "fr")
        self.assertEqual(langues.langue_systeme({}), "en")

    def test_po_et_traduction(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "en.po").write_text(PO, encoding="utf-8")
            self.assertEqual(langues.choisir("en", dossier=d), "en")
            self.assertEqual(langues.tr("Carte introuvable"), "Card not found")
            self.assertEqual(langues.tr("Clair"), "Clair")             # fuzzy : à revoir
            self.assertEqual(langues.tr("Pas traduit"), "Pas traduit")
            self.assertEqual(langues.tr('Sur deux lignes\navec "guillemets"'),
                             'On two lines\nwith "quotes"')
            self.assertEqual(langues.trn("{n} carte", "{n} cartes", 1).format(n=1), "1 card")
            self.assertEqual(langues.trn("{n} carte", "{n} cartes", 0).format(n=0), "0 cards")
            langues.choisir("fr", dossier=d)
            self.assertEqual(langues.tr("Carte introuvable"), "Carte introuvable")
            self.assertEqual(langues.trn("{n} carte", "{n} cartes", 0).format(n=0), "0 carte")
            self.assertEqual(langues.trn("{n} carte", "{n} cartes", 2).format(n=2), "2 cartes")

    def test_relever_et_ecrire(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d, "pepit")
            src.mkdir()
            Path(src, "a.py").write_text(
                'from .langues import N_, tr, trn\n'
                'COULEURS = {"x": N_("Clair")}\n'
                'MAL = tr("au chargement")\n'
                'def f(nom, n):\n'
                '    tr(f"{nom} perdu")\n'
                '    return tr("{nom} : perdu").format(nom=nom), trn("{n} carte", "{n} cartes", n)\n',
                encoding="utf-8")
            textes, problemes = extraire.relever(src)
            self.assertEqual(set(textes), {("Clair", None), ("au chargement", None),
                                           ("{nom} : perdu", None), ("{n} carte", "{n} cartes")})
            self.assertEqual(len(problemes), 2)
            self.assertIn("a.py:3", problemes[0])                 # tr() au chargement
            self.assertIn("a.py:5", problemes[1])                 # f-string
            anciennes = {("{nom} : perdu", None): {"msgstr": "{nom}: lost"}}
            contenu = extraire.ecrire_po(textes, anciennes, "en")
            t, p = langues.lire_po(contenu)
            self.assertEqual(t, {"{nom} : perdu": "{nom}: lost"})
            manquants, faux = extraire.bilan(contenu)
            self.assertEqual(len(manquants), 3)
            self.assertEqual(faux, [])
            faux_po = contenu.replace('msgstr "{nom}: lost"', 'msgstr "{name}: lost"')
            self.assertEqual(extraire.bilan(faux_po)[1], ["{nom} : perdu"])


class TestCode(unittest.TestCase):
    def test_textes_du_code_traduisibles_et_en_po_a_jour(self):
        """Pas de tr() au texte calculé ni au chargement d'un module ; en.po suit le code
        (sinon : python -m pepit.langues.extraire)."""
        contenu, change, problemes = extraire.mettre_a_jour("en")
        self.assertEqual(problemes, [])
        self.assertFalse(change, "en.po n'est pas à jour : python -m pepit.langues.extraire")
        manquants, faux = extraire.bilan(contenu)
        self.assertEqual(faux, [], "champs {…} différents dans en.po")
        self.assertEqual(manquants, [], "textes sans traduction anglaise dans en.po")

    def test_champs_et_accolades_doublees(self):
        self.assertEqual(extraire.champs("{ou} : {{valeur: texte}} {n:2d}"), ["n", "ou"])
        self.assertEqual(extraire.champs("cadrans : {nom: {cadran: …}}"), ["nom"])

    def test_anglais_charge(self):
        try:
            self.assertEqual(langues.choisir("en"), "en")
            self.assertEqual(langues.tr("Simulateur"), "Simulator")
            self.assertEqual(langues.trn("{n} moteur", "{n} moteurs", 1), "{n} engine")
            self.assertEqual(langues.trn("{n} moteur", "{n} moteurs", 0), "{n} engines")
        finally:
            langues.choisir("fr")


if __name__ == "__main__":
    unittest.main()
