"""Le format des profils (logic/format.py) et la conversion des anciens (conversion.py)."""

import glob
import os
import tempfile
import unittest
from pathlib import Path

import yaml

from pepit.logic import config, conversion, format as fmt

RACINE = Path(__file__).resolve().parent.parent

ANCIEN = """\
# Mon cockpit
cards:
  nano: {product: PEPIT-GENERIQUE, usb_port: "1-3"}   # sur l'étagère

instruments:
  radio:
    label: Radio
    card: nano
    controls:
      # le phare, à gauche
      phare:
        type: switch        # deux positions
        input: 2
        command_on: a/on
        command_off: a/off
      cdu:
        type: ufmc_screen   # l'UFMC
      cdu2: {type: ufmc_screen}
      b:
        type: boitier
        encodeurs: {e1: [3, 4, 5]}
        modes:
          com: {e1: {turn: radio.com1.mhz, push: suivant}}
"""


class TestLecture(unittest.TestCase):
    def commande(self, **spec):
        return {"instruments": {"i": {"carte": "c", "commandes": {"x": spec}}}}

    def refus(self, data):
        with self.assertRaises(fmt.FormatError) as e:
            fmt.lire(data)
        return str(e.exception), e.exception.noms

    def test_noms_du_code(self):
        d = fmt.lire(self.commande(type="encodeur", entrees=[1, 2], commande_plus="a/b"))
        self.assertEqual(d["instruments"]["i"]["controls"]["x"],
                         {"type": "encoder", "inputs": [1, 2], "command_up": "a/b"})

    def test_faute_de_frappe(self):
        texte, noms = self.refus(self.commande(type="interrupteur", entre=2))
        self.assertIn("vouliez-vous dire « entree »", texte)
        self.assertEqual(noms, ("instruments", "i", "commandes", "x", "entre"))

    def test_ancien_nom(self):
        texte, _ = self.refus(self.commande(type="interrupteur", command_on="a/b"))
        self.assertIn("« command_on » s'écrit « commande_on »", texte)
        texte, _ = self.refus(self.commande(type="switch"))
        self.assertIn("interrupteur", texte)
        texte, _ = self.refus({"cards": {}})
        self.assertIn("cartes", texte)

    def test_reglage_d_un_autre_type(self):
        self.refus(self.commande(type="interrupteur", commande_plus="a/b"))

    def test_type_inconnu(self):
        texte, _ = self.refus(self.commande(type="interupteur"))
        self.assertIn("vouliez-vous dire « interrupteur »", texte)

    def test_ecran_de_cdu(self):
        def type_(**s):
            return fmt.lire(self.commande(type="ecran_cdu", **s))[
                "instruments"]["i"]["controls"]["x"]["type"]
        self.assertEqual(type_(), "cdu_screen")
        self.assertEqual(type_(source="xplane"), "cdu_screen")
        self.assertEqual(type_(source="ufmc"), "ufmc_screen")
        self.refus(self.commande(type="ecran_cdu", source="autre"))

    def test_format_plus_recent(self):
        texte, noms = self.refus({"format": fmt.FORMAT + 1})
        self.assertIn("mettez Pepit à jour", texte)
        self.assertEqual(noms, ("format",))
        self.refus({"format": "un"})

    def test_partage(self):
        d = {"partage": {"auteur": "x", "licence": "CC0-1.0", "plus_tard": 1}}
        self.assertEqual(fmt.lire(d), d)            # une clé d'un Pepit plus récent passe
        self.assertEqual(fmt.lire({"partage": None}), {"partage": None})
        self.assertIn("auteur", self.refus({"partage": "x"})[0])

    def test_profil_avec_partage(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "materiel.yaml").write_text("format: 1\ncartes:\n  n: {produit: "
                                                "PEPIT-GENERIQUE}\n")
            for nom in ("a", "b"):                  # chaque fichier peut avoir la sienne
                Path(d, f"{nom}.yaml").write_text(
                    f"format: 1\npartage: {{auteur: {nom}}}\ninstruments:\n  {nom}:\n"
                    "    carte: n\n    commandes:\n      x: {type: interrupteur, entree: 2}\n")
            self.assertEqual(set(config.load(d).instruments), {"a", "b"})

    def test_ligne_de_la_faute(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "materiel.yaml").write_text("format: 1\ncartes:\n  n: {produit: "
                                                "PEPIT-GENERIQUE}\n")
            Path(d, "a.yaml").write_text(
                "format: 1\ninstruments:\n  i:\n    carte: n\n    commandes:\n      x:\n"
                "        type: interrupteur\n        entree: 2\n        comande_on: a/b\n")
            with self.assertRaises(config.ConfigError) as e:
                config.load(d)
        self.assertEqual((os.path.basename(e.exception.fichier), e.exception.ligne),
                         ("a.yaml", 9))
        self.assertNotIn("convertir", str(e.exception))


class TestTables(unittest.TestCase):
    def test_pas_deux_reglages_sous_le_meme_nom(self):
        from pepit.logic.controls import types
        for t in types():
            noms = [fmt.nom_reglage(r) for r in fmt.reglages_de(t)]
            self.assertEqual(len(noms), len(set(noms)), t)

    def test_tous_les_types_ont_un_nom_du_code(self):
        from pepit.logic.controls import types
        self.assertEqual(set(fmt.TYPES) - set(types()), set())


class TestProfilsFournis(unittest.TestCase):
    def test_au_format_et_aller_retour(self):
        # les fichiers suivis par git ou fournis : ceux de config/ (sauvegardes à part)
        fichiers = [RACINE / "config/materiel.yaml",
                    *map(Path, sorted(glob.glob(str(RACINE / "config/avions/*/*.yaml"))))]
        self.assertGreater(len(fichiers), 30)
        for f in fichiers:
            with self.subTest(fichier=str(f.relative_to(RACINE))):
                data = yaml.safe_load(f.read_text(encoding="utf-8"))
                self.assertEqual(data.get("format"), fmt.FORMAT)
                code = fmt.lire(data)
                self.assertEqual(fmt.lire(fmt.ecrire(code)), code)


class TestConversion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name)
        self.avion = self.config / "avions" / "a"
        self.avion.mkdir(parents=True)
        self.fichier = self.avion / "radio.yaml"
        self.fichier.write_text(ANCIEN, encoding="utf-8")

    def test_texte(self):
        t = conversion.convertir_texte(ANCIEN)
        data = yaml.safe_load(t)
        self.assertEqual(data["format"], fmt.FORMAT)
        c = fmt.lire(data)["instruments"]["radio"]["controls"]     # accepté, sans ancien nom
        self.assertEqual([c["cdu"]["type"], c["cdu2"]["type"]], ["ufmc_screen"] * 2)
        self.assertEqual(c["b"]["modes"]["com"]["e1"], {"turn": "radio.com1.mhz",
                                                        "push": "suivant"})
        for commentaire in ("# Mon cockpit", "# sur l'étagère", "# le phare, à gauche",
                            "# deux positions", "# l'UFMC"):
            self.assertIn(commentaire, t)

    def test_convertit_une_fois_et_garde_l_original(self):
        faits, echecs = conversion.convertir_reglages(self.config)
        self.assertEqual((faits, echecs), ([self.fichier], []))
        copie = self.config / "sauvegardes/avant-format-1/avions/a/radio.yaml"
        self.assertEqual(copie.read_text(encoding="utf-8"), ANCIEN)
        self.assertEqual(conversion.convertir_reglages(self.config), ([], []))

    def test_sauvegarde_jamais_ecrasee(self):
        conversion.convertir_reglages(self.config)
        autre = ANCIEN.replace("Mon cockpit", "Un autre")
        self.fichier.write_text(autre, encoding="utf-8")
        conversion.convertir_reglages(self.config)
        dossier = self.config / "sauvegardes/avant-format-1/avions/a"
        self.assertEqual((dossier / "radio.yaml").read_text(encoding="utf-8"), ANCIEN)
        self.assertEqual((dossier / "radio.yaml.2").read_text(encoding="utf-8"), autre)

    def test_illisible_laisse_tel_quel(self):
        casse = "cards:\n  nano: [\n"
        self.fichier.write_text(casse, encoding="utf-8")
        faits, echecs = conversion.convertir_reglages(self.config)
        self.assertEqual((faits, [f for f, _r in echecs]), ([], [self.fichier]))
        self.assertEqual(self.fichier.read_text(encoding="utf-8"), casse)
        self.assertFalse((self.config / "sauvegardes").exists())

    def test_fins_de_ligne_windows(self):
        self.fichier.write_bytes(ANCIEN.replace("\n", "\r\n").encode())
        conversion.convertir_reglages(self.config)
        fmt.lire(yaml.safe_load(self.fichier.read_text(encoding="utf-8")))

    def test_fichier_vide(self):
        self.fichier.write_text("# rien\n", encoding="utf-8")
        self.assertEqual(conversion.convertir_reglages(self.config), ([], []))

    def test_le_profil_et_son_materiel(self):
        materiel = self.config / "materiel.yaml"
        materiel.write_text("cards:\n  x: {product: IOCard-MCP}\n")
        faits, _ = conversion.convertir_profil(str(self.avion), self.config)
        self.assertEqual({f.name for f in faits}, {"radio.yaml", "materiel.yaml"})

    def test_commande_convertir(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from pepit import cli
        sortie = StringIO()
        with redirect_stdout(sortie):
            code = cli.main(["convertir", str(self.avion)])
        self.assertEqual(code, 0)
        self.assertIn("radio.yaml", sortie.getvalue())
        self.assertFalse(conversion.a_convertir(self.fichier.read_text(encoding="utf-8")))
        self.assertTrue((self.avion / "sauvegardes/avant-format-1/radio.yaml").exists())


class TestLexique(unittest.TestCase):
    def test_tous_les_noms_y_sont(self):
        """Un nom ajouté au format a sa ligne dans le lexique, en français et en anglais."""
        from pepit.logic.controls import types
        noms = set(fmt.types_connus()) | set(fmt.PARTAGE)
        for t in [*types(), "boitier"]:
            noms |= {fmt.nom_reglage(r) for r in fmt.reglages_de(t)}
        for table, connues in ((fmt.SECTIONS, fmt.SECTIONS_CONNUES), (fmt.CARTE, fmt.CARTE_CONNUES),
                               (fmt.INSTRUMENT, fmt.INSTRUMENT_CONNUES), (fmt.SIM, fmt.SIM_CONNUES),
                               (fmt.BOITIER, tuple(fmt.BOITIER))):
            noms |= {table.get(n, n) for n in connues}
        for page in ("lexique.md", "lexique.en.md"):
            texte = (RACINE / "docs/configuration" / page).read_text(encoding="utf-8")
            self.assertEqual({n for n in noms if f"| `{n}` |" not in texte}, set(), page)


if __name__ == "__main__":
    unittest.main()
