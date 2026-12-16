"""Cadrans et planche de bord : calculs, catalogue, cadrans posés, planche, SVG, dessin."""

import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pepit.logic import cadrans  # noqa: E402
from pepit.logic.cadrans import (CadranError, Catalogue, angle_echelle, anneau_mach,  # noqa: E402
                                 compteur_dme, ecart_angle, graduations, lisser, longueur_mm,
                                 miles, radioaltimetre, svg_garder, svg_retirer)
from pepit.logic.dictionary import Dictionary  # noqa: E402
from pepit.logic.planche import Planche  # noqa: E402

ASI = ((60, 5), (80, 33), (100, 61), (120, 87), (140, 112), (160, 134), (200, 178),
       (250, 226), (300, 267), (350, 301), (400, 331))
I = "sim/cockpit2/gauges/indicators/"
R = "sim/cockpit2/radios/indicators/"
SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="20mm" viewBox="0 0 40 20">
  <defs><linearGradient id="g"/></defs>
  <g id="fond"><rect width="40" height="20" fill="#333"/></g>
  <g id="calque"><path id="aiguille" d="M 19 10 L 21 10 L 20 2 Z" fill="#fff"/></g>
  <circle id="voyant" cx="35" cy="5" r="2" fill="red"/>
  <circle id="verre" cx="20" cy="10" r="1"/>
</svg>"""


def un_cadran(**champs):
    entree = {"dessin": "cadran", "taille": [50, 50],
              "echelles": {"e": {"angles": [[0, -120], [100, 120]], "graduations": [10, 50],
                                 "chiffres": [0, 50, 100]}},
              "aiguilles": {"v": "e"}, "entrees": {"v": "f.v"}}
    entree.update(champs)
    return entree


def dictionnaire():
    d = Dictionary()
    d.extend({"f.v": {"dataref": "a/v"}, "f.k": {"dataref": "a/k", "echelle": 0.001}}, "essai")
    return d


class TestCalculs(unittest.TestCase):
    def test_echelle(self):
        for kt, deg in ASI:
            self.assertAlmostEqual(angle_echelle(ASI, kt), deg)
        self.assertEqual(angle_echelle(ASI, 0, -6), -6)             # au sol : en butée
        self.assertEqual(angle_echelle(ASI, None), 5)
        self.assertAlmostEqual(angle_echelle(ASI, 180), 156)
        self.assertEqual(angle_echelle(ASI, 500), 331)
        angles = [angle_echelle(ASI, v) for v in range(60, 401, 5)]
        self.assertEqual(angles, sorted(angles))                    # l'aiguille avance toujours

    def test_graduations(self):
        g = graduations(160, 400, 10, 50)
        self.assertEqual(len(g), 25)
        self.assertEqual([v for v, longue in g if longue], [200, 250, 300, 350, 400])
        self.assertEqual(len(graduations(0, 3, 0.2, 1)), 16)       # flottants : pas d'oubli

    def test_anneau_mach_suit_l_altitude(self):
        """Le même Mach se lit à une vitesse plus faible en altitude."""
        bas, haut = dict(anneau_mach(ASI, 10000)), dict(anneau_mach(ASI, 30000))
        self.assertLess(haut[0.6], bas[0.6])
        self.assertAlmostEqual(haut[0.6], angle_echelle(ASI, cadrans.mach_to_cas(0.6, 30000)))
        self.assertEqual(anneau_mach(ASI, None), [])
        self.assertNotIn(0.8, dict(anneau_mach(ASI, 0)))           # au-delà de 400 kt

    def test_lissage(self):
        self.assertEqual(lisser(None, 10.0, 0.1), 10.0)             # première valeur : d'emblée
        x = lisser(0.0, 10.0, cadrans.LISSAGE)
        self.assertAlmostEqual(x, 10.0 * (1 - 1 / 2.718281828), places=3)
        self.assertAlmostEqual(lisser(0.0, 10.0, 5.0), 10.0, places=6)
        self.assertEqual(ecart_angle(350, 10), 20)                  # par le nord
        x = lisser(350.0, 10.0, cadrans.LISSAGE, angle=True)
        self.assertTrue(x > 350 or x < 10, x)

    def test_textes(self):
        self.assertEqual(compteur_dme(12.4), "0124")
        self.assertEqual(compteur_dme(12.4, recu=False), "----")
        self.assertEqual(compteur_dme(2000), "9999")
        self.assertEqual(miles(3.25), "3.2")
        self.assertEqual(miles(3.25, recu=False), "")
        self.assertEqual(radioaltimetre(850.4, 2500), "850")
        self.assertEqual(radioaltimetre(-3, 2500), "0")
        self.assertEqual(radioaltimetre(3000, 2500), "")            # au-dessus : éteint
        self.assertEqual(radioaltimetre(1738.6, 2500, 100), "1700")  # 146 : les centaines
        self.assertEqual(radioaltimetre(60, 2500, 100), "0")


class TestCatalogue(unittest.TestCase):
    def test_fourni(self):
        c = Catalogue.fourni()
        for nom in ("bae146.horizon", "bae146.anemometre", "bae146.hsi", "bae146.rmi",
                    "bae146.radioaltimetre", "bae146.frein", "bae146.vibrations", "exemple.frein"):
            self.assertIn(nom, c.cadrans)
            self.assertTrue(c.cadrans[nom].get("description"), nom)
        texte = "\n".join(c.describe("frein"))
        self.assertIn("exemple.frein", texte)
        self.assertNotIn("bae146.hsi", texte)
        self.assertIn("inspiré de", texte)

    def test_erreurs(self):
        cas = (({"dessin": "inconnu"}, "dessin 'inconnu' inconnu"),
               (un_cadran(couleur="rouge"), "champs inconnus ['couleur']"),
               (un_cadran(entrees={}), "manquantes ['v']"),
               (un_cadran(entrees={"v": None, "w": None}), "inconnues ['w']"),
               (un_cadran(taille=None), "taille"),
               (un_cadran(aiguilles={"v": "x"}), "échelle 'x' inconnue"),
               (un_cadran(aiguilles={"v": {"echelle": "e", "couleur": "mauve"}}), "couleur"),
               (un_cadran(echelles={"e": {"angles": [[10, 0], [5, 90]]}}), "croissantes"),
               (un_cadran(essai={"w": 1}), "essai"),
               ({"dessin": "rmi", "libelles": ["A"], "entrees": {}}, "libelles"),
               ({"dessin": "anemometre", "entrees": {}}, "demande echelle"),
               ({"dessin": "radioaltimetre", "portee": 1}, "connus : auteur, avion"))
        for entree, attendu in cas:
            with self.subTest(attendu=attendu):
                with self.assertRaises(CadranError) as e:
                    Catalogue().extend({"x.y": entree}, "essai.yaml")
                self.assertIn(attendu, str(e.exception))
                self.assertIn("essai.yaml : cadran « x.y »", str(e.exception))

    def test_poser(self):
        c = Catalogue()
        c.extend({"x.cadran": un_cadran()}, "essai.yaml")
        d = dictionnaire()
        p = c.poser("a", {"cadran": "x.cadran", "position": [10, 20]}, d, "planche.a")
        self.assertEqual((p.x, p.y, p.largeur, p.hauteur), (10, 20, 50, 50))
        self.assertEqual(p.refs, {"v": ("a/v", 1.0)})
        # entrées de la planche, échelle du dictionnaire, dataref direct, taille changée
        p = c.poser("b", {"cadran": "x.cadran", "position": [0, 0], "taille": [25, 25],
                          "entrees": {"v": "f.k"}}, d, "planche.b")
        self.assertEqual(p.refs, {"v": ("a/k", 0.001)})
        self.assertEqual((p.largeur, p.hauteur), (25, 25))
        p = c.poser("c", {"cadran": "x.cadran", "position": [0, 0], "entrees": {"v": "z/v"}},
                    d, "planche.c")
        self.assertEqual(p.refs, {"v": ("z/v", 1.0)})
        for spec, attendu in (({"cadran": "x.cadrn", "position": [0, 0]}, "vouliez-vous x.cadran"),
                              ({"cadran": "x.cadran"}, "position"),
                              ({"cadran": "x.cadran", "position": [0, 0], "rouge": 1}, "inconnus"),
                              ({"cadran": "x.cadran", "position": [0, 0],
                                "entrees": {"w": "f.v"}}, "entrées parmi"),
                              ({"position": [0, 0]}, "cadran:")):
            with self.subTest(attendu=attendu):
                with self.assertRaises(CadranError) as e:
                    c.poser("a", spec, d, "planche.a")
                self.assertIn(attendu, str(e.exception))

    def test_reglage_change_par_la_planche(self):
        from pepit.logic import config
        dico = config.load("config/avions/bae146-jf").dictionary
        c = Catalogue.fourni()
        p = c.poser("rmi", {"cadran": "exemple.rmi", "position": [0, 0], "libelles": ["VOR", "ADF"],
                            "entrees": {"aiguille2": None}}, dico, "planche.rmi")
        self.assertEqual(p.modele.libelles, ("VOR", "ADF"))
        self.assertEqual(c.modeles["exemple.rmi"].libelles, ("NAV", "NAV"))   # intact
        self.assertIsNone(p.refs["aiguille2"])

    def test_essai_par_la_planche(self):
        """La planche change les valeurs de mire d'un cadran posé, pas celles du catalogue."""
        c = Catalogue.fourni()
        p = c.poser("frein", {"cadran": "bae146.frein", "position": [0, 0],
                              "essai": {"gauche": 0}}, None, "planche.frein")
        self.assertEqual(p.valeurs({}, 0.0, essai=True)["gauche"], 0.0)
        self.assertEqual(c.modeles["bae146.frein"].essai()["gauche"], 3000)
        with self.assertRaises(CadranError):
            c.poser("frein", {"cadran": "bae146.frein", "position": [0, 0],
                              "essai": {"gauce": 0}}, None, "planche.frein")

    def test_valeurs_lissees_et_essai(self):
        c = Catalogue()
        c.extend({"x.cadran": un_cadran()}, "essai.yaml")
        p = c.poser("a", {"cadran": "x.cadran", "position": [0, 0]}, dictionnaire(), "a")
        self.assertEqual(p.valeurs({}, 0.0), {"v": None})
        self.assertEqual(p.valeurs({"a/v": 40.0}, 0.0), {"v": 40.0})    # d'emblée
        v = p.valeurs({"a/v": 80.0}, cadrans.LISSAGE)["v"]
        self.assertTrue(40.0 < v < 80.0, v)                              # glisse
        self.assertAlmostEqual(p.valeurs({}, 0.0, essai=True)["v"], 60.0, delta=20)
        e = p.etat({"a/v": 100.0}, 10.0, True)
        self.assertAlmostEqual(e["aiguilles"][0][0], 120.0, places=3)


class TestModeles(unittest.TestCase):
    def setUp(self):
        self.c = Catalogue.fourni()

    def test_horizon(self):
        m = self.c.modeles["exemple.horizon"]
        v = dict.fromkeys(m.entrees())
        e = m.etat(v, False)
        self.assertTrue(e["panne"])
        self.assertIsNone(e["glide"])
        v.update(assiette=4.0, inclinaison=348.0, glide=9.0, glide_affiche=1, fd_mode=1,
                 fd_assiette=1.0)
        e = m.etat(v, True)
        self.assertEqual(e["glide"], 2.5)                           # borné au bord
        self.assertTrue(e["dv"] and not e["panne"])

    def test_anemometre(self):
        m = self.c.modeles["exemple.anemometre"]
        e = m.etat({"vitesse": 140.0, "consigne": None, "altitude": 30000.0}, True)
        self.assertAlmostEqual(e["angle"], 112)
        self.assertIsNone(e["consigne"])
        self.assertTrue(all(200 <= a % 360 <= 345 for _, a in e["mach"]))
        repos = m.etat({"vitesse": 0, "consigne": None, "altitude": None}, True)
        self.assertEqual(repos["angle"], -6)
        exterieure = e["echelles"][0]
        self.assertEqual([t for _, t in exterieure["chiffres"]], ["60", "80", "100", "120", "140"])

    def test_hsi_rmi_radioaltimetre(self):
        hsi = self.c.modeles["exemple.hsi"]
        v = dict.fromkeys(hsi.entrees())
        v.update(cap=355.0, ecart=9.0, ecart_affiche=1, miles=7.3, miles_recu=1, vitesse_sol=245.4)
        e = hsi.etat(v, True)
        self.assertEqual((e["ecart"], e["miles"], e["vitesse_sol"]), (2.5, "7.3", "245"))
        self.assertEqual(hsi.etat(v, False)["vitesse_sol"], "")
        rmi = self.c.modeles["exemple.rmi"]
        v = dict.fromkeys(rmi.entrees())
        v.update(dme1=7.3, dme1_recu=1)
        self.assertEqual(rmi.etat(v, True)["dme"], ("0073", "----"))
        ra = self.c.modeles["bae146.radioaltimetre"]
        e = ra.etat({"hauteur": 180.0, "dh": 200.0}, True)
        self.assertEqual((e["hauteur"], e["dh"], e["minimum"]), ("100", "200", True))
        self.assertEqual(ra.etat({"hauteur": 180.0, "dh": 200.0, "allume": 0}, True)["hauteur"], "")
        self.assertEqual(ra.etat({"hauteur": 180.0, "dh": 200.0}, False)["hauteur"], "")

    def test_voyants(self):
        """Un bloc de voyants : entiers ou partagés, allumés selon leur entrée, éteints
        sans X-Plane ; la taille suit les colonnes et le pas."""
        c = Catalogue()
        c.extend({"x.voyants": {
            "dessin": "voyants", "colonnes": 2, "pas": [11, 11],
            "voyants": [{"haut": {"texte": "ATT", "couleur": "ambre", "entree": "att"},
                         "bas": {"texte": "HDG", "entree": "hdg"}},
                        None, {"texte": "AIR|BRK", "barres": 2, "entree": "ab"}],
            "entrees": {"att": None, "hdg": None, "ab": None}}}, "essai.yaml")
        m = c.modeles["x.voyants"]
        self.assertEqual(m.taille, (26.0, 26.0))                  # 2 × 2 voyants + boîtier
        self.assertEqual(set(m.entrees()), {"att", "hdg", "ab"})
        e = m.etat({"att": 1.0, "hdg": 0.02, "ab": 0.5}, True)
        (pos, (att, hdg)), (_, vide), (pos3, (ab,)) = e["cases"]
        self.assertEqual((att[1], hdg[1], vide, ab[1]), (1.0, 0.0, None, 0.5))
        self.assertEqual(ab[0].lignes, ("AIR", "BRK"))
        self.assertEqual(pos3[1] - pos[1], 11.0)                   # rangée suivante
        e = m.etat({"att": 1.0, "hdg": 1.0, "ab": 1.0}, False)
        self.assertFalse(any(l[1] for _, c in e["cases"] if c for l in c))
        # un cadre métallique : la face rétrécit, le pas et la taille ne changent pas
        c.extend({"y.voyants": {"dessin": "voyants", "colonnes": 1, "pas": [12.5, 12.5],
                                "entourage": 0.7, "voyants": [{"texte": "X", "entree": "x"}],
                                "entrees": {"x": None}}}, "essai.yaml")
        m = c.modeles["y.voyants"]
        self.assertEqual((m.taille, tuple(round(f, 2) for f in m.face)), ((16.5, 16.5), (9.6, 9.8)))
        self.assertEqual(m.etat({"x": 1}, True)["cases"][0][0], (2.0 + 0.75 + 0.7, 2.0 + 0.65 + 0.7))
        for voyant, attendu in (({"texte": "X"}, "entree"), ({"texte": "X", "entree": "x",
                                                               "couleur": "rose"}, "couleur")):
            with self.subTest(attendu=attendu), self.assertRaises(CadranError) as err:
                Catalogue().extend({"x": {"dessin": "voyants", "colonnes": 1, "voyants": [voyant],
                                          "entrees": {"x": None}}}, "essai.yaml")
            self.assertIn(attendu, str(err.exception))

    def test_colonnes(self):
        m = self.c.modeles["bae146.vibrations"]
        e = m.etat({"moteur1": 1.5, "moteur2": None, "moteur3": 9.0, "moteur4": 0.0}, True)
        self.assertEqual([f for _, f in e["colonnes"]], [0.5, None, 1.0, 0.0])
        self.assertEqual([c for _, _, c in e["graduations"] if c], ["0", "1", "2", "3"])
        self.assertEqual(e["titre"], "VIBN")


class TestSvg(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        Path(self.dossier.name, "c.svg").write_text(SVG, encoding="utf-8")

    def tearDown(self):
        self.dossier.cleanup()

    def entree(self, **champs):
        e = {"dessin": "svg", "svg": "c.svg", "dessus": "verre",
             "mouvements": [{"element": "aiguille", "entree": "cap", "cyclique": True,
                             "rotation": [[0, 0], [360, 360]], "pivot": [20, 10]},
                            {"element": "aiguille", "entree": "assiette",
                             "translation": [[-10, [0, -5]], [10, [0, 5]]]},
                            {"element": "voyant", "entree": "alarme", "visible": [1, 1]}],
             "entrees": {"cap": None, "assiette": None, "alarme": None}}
        e.update(champs)
        return e

    def test_outils(self):
        self.assertEqual(longueur_mm("52mm"), 52)
        self.assertAlmostEqual(longueur_mm("96"), 25.4)
        self.assertIsNone(longueur_mm("12em"))
        racine = ET.fromstring(SVG)
        ids = {el.get("id") for el in svg_garder(racine, {"aiguille"}).iter()}
        self.assertTrue({"aiguille", "calque", "g"} <= ids)              # groupe, définitions
        self.assertFalse({"fond", "voyant", "verre"} & ids)
        ids = {el.get("id") for el in svg_retirer(racine, {"aiguille", "verre"}).iter()}
        self.assertTrue({"fond", "calque", "voyant"} <= ids)
        self.assertFalse({"aiguille", "verre"} & ids)
        self.assertIn("aiguille", {el.get("id") for el in racine.iter()})   # original intact

    def test_modele(self):
        c = Catalogue()
        c.extend({"x.svg": self.entree()}, "essai.yaml", self.dossier.name)
        m = c.modeles["x.svg"]
        self.assertEqual(m.taille, (40.0, 20.0))
        self.assertEqual(m.mobiles, ["aiguille", "voyant"])
        self.assertEqual(m.ordre, ["#0", "aiguille", "voyant", "verre"])   # verre : dessus
        self.assertEqual(set(m.calques), set(m.ordre))
        self.assertTrue(m.entrees()["cap"].angle and m.entrees()["cap"].lisse)
        self.assertFalse(m.entrees()["alarme"].lisse)
        e = m.etat({"cap": 90.0, "assiette": 10.0, "alarme": 0}, True)
        self.assertEqual(e["mobiles"], [("aiguille", [("rotation", 90.0, 20.0, 10.0),
                                                      ("translation", 0.0, 5.0)])])
        e = m.etat({"cap": None, "assiette": None, "alarme": 1}, True)
        self.assertEqual([el for el, _ in e["mobiles"]], ["aiguille", "voyant"])

    def test_eclaires(self):
        c = Catalogue()
        c.extend({"x.svg": self.entree(eclaires=["calque", "fond"])}, "essai.yaml",
                 self.dossier.name)
        m = c.modeles["x.svg"]
        self.assertEqual(set(m.lueurs), {"#0", "aiguille"})         # aiguille : par son groupe
        ids = {el.get("id") for el in ET.fromstring(m.lueurs["#0"]).iter()}
        self.assertIn("fond", ids)
        self.assertFalse({"aiguille", "voyant", "verre"} & ids)    # ce qui bouge : à part
        c.extend({"y.svg": self.entree()}, "essai.yaml", self.dossier.name)
        self.assertEqual(c.modeles["y.svg"].lueurs, {})
        with self.assertRaises(CadranError) as e:
            c.extend({"z.svg": self.entree(eclaires=["calk"])}, "essai.yaml", self.dossier.name)
        self.assertIn("eclaires", str(e.exception))

    def test_ordre_fenetre_repos_absent(self):
        """Ce qui bouge reste à sa place dans la pile (dessous si dessiné dessous) ; un
        calque masqué est montré par Pepit ; sans valeur : repos, ou drapeau « absent »."""
        svg = SVG.replace('<g id="fond">', '<g id="boule"><rect width="40" height="40"/></g>'
                          '<g id="fond">').replace(
            '<circle id="voyant"', '<g style="display:none"><circle id="voyant"').replace(
            'fill="red"/>', 'fill="red"/></g>')
        Path(self.dossier.name, "b.svg").write_text(svg, encoding="utf-8")
        mouvements = [{"element": "boule", "entree": "assiette", "repos": 0,
                       "translation": [[-10, [0, -10]], [10, [0, 10]]]},
                      {"element": "aiguille", "entree": "cap", "rotation": [[0, 0], [360, 360]]},
                      {"element": "voyant", "entree": "cap", "visible": "absent"}]
        c = Catalogue()
        c.extend({"b.svg": self.entree(svg="b.svg", dessus=None, mouvements=mouvements,
                                       fenetres={"boule": [20, 10, 8]},
                                       entrees={"assiette": None, "cap": None})},
                 "essai.yaml", self.dossier.name)
        m = c.modeles["b.svg"]
        self.assertEqual(m.ordre, ["boule", "#1", "aiguille", "voyant", "#3"])
        self.assertNotIn(b"display", m.calques["voyant"])
        self.assertEqual(m.fenetres, {"boule": (20.0, 10.0, 8.0)})
        e = dict(m.etat({"assiette": None, "cap": None}, False)["mobiles"])
        self.assertEqual(e["boule"], [("translation", 0.0, 0.0)])      # repos
        self.assertIn("voyant", e)                                      # pas de valeur
        e = dict(m.etat({"assiette": 5.0, "cap": 90.0}, True)["mobiles"])
        self.assertEqual(e["boule"], [("translation", 0.0, 5.0)])
        self.assertNotIn("voyant", e)
        for champs, attendu in (({"fenetres": {"fond": [1, 2, 3]}}, "n'est pas un élément"),
                                ({"fenetres": {"boule": [1, 2]}}, "fenetres.boule"),
                                ({"mouvements": [dict(mouvements[2], repos=0)]}, "repos")):
            with self.subTest(attendu=attendu), self.assertRaises(CadranError) as err:
                c.extend({"x.svg": self.entree(**{"svg": "b.svg", "dessus": None,
                                                  "mouvements": mouvements,
                                                  "entrees": {"assiette": None, "cap": None},
                                                  **champs})}, "essai.yaml", self.dossier.name)
            self.assertIn(attendu, str(err.exception))

    def test_sous_groupe_eclaire(self):
        """Dans un élément qui bouge, seul le sous-groupe cité luit (les traits de la
        boule, pas son ciel)."""
        svg = SVG.replace('<g id="fond">', '<g id="boule"><rect id="ciel" width="40" height="20"/>'
                          '<g id="traits"><line x1="0" y1="10" x2="40" y2="10"/></g></g>'
                          '<g id="fond">')
        Path(self.dossier.name, "s.svg").write_text(svg, encoding="utf-8")
        c = Catalogue()
        c.extend({"s.svg": self.entree(
            svg="s.svg", dessus=None, eclaires=["traits"], entrees={"assiette": None},
            mouvements=[{"element": "boule", "entree": "assiette",
                         "translation": [[-10, [0, -10]], [10, [0, 10]]]}])},
            "essai.yaml", self.dossier.name)
        m = c.modeles["s.svg"]
        self.assertEqual(set(m.lueurs), {"boule"})
        ids = {el.get("id") for el in ET.fromstring(m.lueurs["boule"]).iter()}
        self.assertIn("traits", ids)
        self.assertNotIn("ciel", ids)

    def test_ombre(self):
        """Les projecteurs n'atteignent pas ce qui est à l'ombre : une pièce entière, ou une
        partie du fond."""
        svg = SVG.replace('<g id="fond">', '<g id="fond"><g id="trou"><rect width="5" height="5"/></g>')
        Path(self.dossier.name, "o.svg").write_text(svg, encoding="utf-8")
        c = Catalogue()
        c.extend({"o.svg": self.entree(svg="o.svg", ombre=["aiguille", "trou"])},
                 "essai.yaml", self.dossier.name)
        m = c.modeles["o.svg"]
        self.assertNotIn("aiguille", m.projetes)
        self.assertEqual(m.projetes["voyant"], [(m.calques["voyant"], 1.0)])
        (xml, part), = m.projetes["#0"]
        self.assertNotIn("trou", {el.get("id") for el in ET.fromstring(xml).iter()})
        self.assertIn(b'id="trou"', m.calques["#0"])
        c.extend({"p.svg": self.entree(svg="o.svg", ombre={"trou": 0.2})},
                 "essai.yaml", self.dossier.name)                 # 20 % d'ombre
        self.assertEqual([p for _, p in c.modeles["p.svg"].projetes["#0"]], [0.8, 1.0])
        with self.assertRaises(CadranError) as e:
            Catalogue().extend({"o.svg": self.entree(svg="o.svg", ombre=["tru"])},
                               "essai.yaml", self.dossier.name)
        self.assertIn("ombre", str(e.exception))
        with self.assertRaises(CadranError) as e:
            Catalogue().extend({"o.svg": self.entree(svg="o.svg", ombre={"trou": 2})},
                               "essai.yaml", self.dossier.name)
        self.assertIn("de 0 à 1", str(e.exception))

    def test_horizon_svg(self):
        """L'horizon du 146 : la boule sous le cadre, vue par la fenêtre ; ATT sans X-Plane."""
        m = Catalogue.fourni().modeles["bae146.horizon"]
        self.assertEqual(m.ordre[0], "boule")
        self.assertIn("boule", m.fenetres)
        v = dict.fromkeys(m.entrees())
        e = dict(m.etat(v, False)["mobiles"])
        self.assertIn("drapeau_att", e)
        self.assertNotIn("drapeau_gs", e)
        self.assertEqual(e["boule"], [("translation", 0.0, 0.0), ("rotation", 0.0, 63.5, 63.5)])
        v.update(assiette=10.0, inclinaison=20.0)
        e = dict(m.etat(v, True)["mobiles"])
        self.assertNotIn("drapeau_att", e)
        self.assertEqual(e["boule"], [("translation", 0.0, 10.0), ("rotation", -20.0, 63.5, 63.5)])
        # aile gauche basse : le lissage des angles rend 317 pour −43, la boule tourne de 43°
        # (et pas d'un demi-tour, butée de l'échelle −180..180 : horizon à l'envers)
        for roulis in (-43.0, 317.0):
            v.update(assiette=22.0, inclinaison=roulis)
            e = dict(m.etat(v, True)["mobiles"])
            self.assertEqual(e["boule"][1][:2], ("rotation", 43.0))
            self.assertEqual(e["aiguille_roulis"][0][:2], ("rotation", 43.0))
        self.assertEqual(cadrans.dans_le_tour(317.0, -180), -43.0)
        # barres du directeur de vol garées hors échelle par Thranda : cachées
        v.update(fd_mode=1, fd_assiette=-50.0, fd_inclinaison=-80.0)
        self.assertFalse({"barre_fd_tangage", "barre_fd_roulis"} & set(dict(m.etat(v, True)["mobiles"])))
        v.update(fd_assiette=7.0, fd_inclinaison=9.0)
        self.assertLessEqual({"barre_fd_tangage", "barre_fd_roulis"}, set(dict(m.etat(v, True)["mobiles"])))
        self.assertEqual(cadrans.dans_le_tour(10.0, 0), 10.0)

    def test_texte(self):
        """Un <text> du dessin affiche une valeur (« 0.0 » : 12.4) ; vide sans valeur."""
        self.assertEqual(cadrans.format_texte("00.0", "o"), (2, 1))
        self.assertEqual(cadrans.ecrire_texte(7.26, (2, 1)), "07.3")
        self.assertEqual(cadrans.ecrire_texte(245.4, (1, 0)), "245")
        self.assertEqual(cadrans.ecrire_texte(None, (1, 0)), "")
        # un chiffre seul (tambour d'un compteur) ; un compteur qui déborde roule
        self.assertEqual([cadrans.ecrire_texte(12.4, (3, 1), i) for i in (1, 2, 3, 4)],
                         ["0", "1", "2", "4"])
        self.assertEqual(cadrans.ecrire_texte(1234.5, (3, 1), 1), "2")
        # des mots selon la valeur
        mots = cadrans.format_texte({0: "VOR", 1: "ADF"}, "o")
        self.assertEqual([cadrans.ecrire_texte(x, mots) for x in (0, 1, 0.4, -3)],
                         ["VOR", "ADF", "VOR", "VOR"])
        svg = SVG.replace('<circle id="verre"', '<text id="miles" x="5" y="18"><tspan>88.8</tspan>'
                          '</text><circle id="verre"')
        Path(self.dossier.name, "t.svg").write_text(svg, encoding="utf-8")
        c = Catalogue()
        c.extend({"t.svg": self.entree(
            svg="t.svg", entrees={"dme": None, "recu": None},
            mouvements=[{"element": "miles", "entree": "recu", "visible": [1, 1], "repos": 1},
                        {"element": "miles", "entree": "dme", "texte": "0.0"}])},
            "essai.yaml", self.dossier.name)
        m = c.modeles["t.svg"]
        self.assertFalse(m.entrees()["dme"].lisse)                 # pas d'animation des chiffres
        e = m.etat({"dme": 12.44, "recu": None}, True)               # repos 1 : affiché
        self.assertEqual((e["textes"], dict(e["mobiles"])), ({"miles": "12.4"}, {"miles": []}))
        self.assertEqual(m.etat({"dme": 12.44, "recu": 0}, True)["mobiles"], [])
        xml = ET.fromstring(m.calque_texte("miles", "12.4"))
        self.assertEqual("".join(xml.itertext()).strip(), "12.4")
        for mouvement, attendu in (({"element": "fond", "entree": "dme", "texte": "0.0"},
                                    "ne contient pas de texte"),
                                   ({"element": "miles", "entree": "dme", "texte": "#.#"},
                                    "un 0 par chiffre"),
                                   ({"element": "miles", "entree": "dme", "visible": "absent",
                                     "repos": 0}, "repos"),
                                   ({"element": "miles", "entree": "dme", "texte": "0.0",
                                     "chiffre": 3}, "chiffre: 1 à 2"),
                                   ({"element": "miles", "entree": "dme", "texte": {}},
                                    "un 0 par chiffre")):
            with self.subTest(attendu=attendu), self.assertRaises(CadranError) as err:
                Catalogue().extend({"t.svg": self.entree(svg="t.svg", entrees={"dme": None},
                                                         mouvements=[mouvement])},
                                   "essai.yaml", self.dossier.name)
            self.assertIn(attendu, str(err.exception))

    def test_hsi_svg(self):
        """Le HSI du 146 : la rose tourne à l'envers du cap, la flèche de sa route moins le
        cap ; sans X-Plane, nord en haut, drapeaux HDG et NAV, fenêtres vides."""
        m = Catalogue.fourni().modeles["bae146.hsi"]
        v = dict.fromkeys(m.entrees())
        e = m.etat(v, False)
        mobiles = dict(e["mobiles"])
        self.assertTrue({"drapeau_hdg", "drapeau_nav", "rose"} <= set(mobiles))
        self.assertFalse({"barre_ecart", "index_cap", "aiguille_rnav", "drapeau_vert"} & set(mobiles))
        self.assertEqual(e["textes"], {"texte_distance": "", "texte_vitesse_sol": ""})
        v.update(cap=45.0, route=70.0, consigne=90.0, ecart=-1.0, ecart_affiche=1, vers=2,
                 miles=7.3, miles_recu=1, vitesse_sol=245.4)
        e = m.etat(v, True)
        mobiles = dict(e["mobiles"])
        self.assertFalse({"drapeau_hdg", "drapeau_nav"} & set(mobiles))
        self.assertEqual(mobiles["rose"], [("rotation", -45.0, 63.5, 75.0)])
        self.assertEqual(sum(op[1] for op in mobiles["index_cap"]), 45.0)
        self.assertEqual(mobiles["barre_ecart"][0], ("translation", -6.5, 0.0))
        self.assertEqual(sum(op[1] for op in mobiles["indicateur_to_from"]), 180.0 + 25.0)
        self.assertEqual(e["textes"], {"texte_distance": "7.3", "texte_vitesse_sol": "245"})

    def test_rmi_svg(self):
        """Le RMI du 146 : compteurs à tambours, obturateur sans DME, VOR par défaut."""
        m = Catalogue.fourni().modeles["bae146.rmi"]
        v = dict.fromkeys(m.entrees())
        e = m.etat(v, False)
        self.assertIn("obturateur_dme1", dict(e["mobiles"]))
        self.assertEqual((e["textes"]["mode_1"], e["textes"]["dme1_chiffre1"]), ("VOR", ""))
        self.assertEqual(dict(e["mobiles"])["aiguille_1"], [("rotation", 90.0, 41.5, 56.0)])
        v.update(dme1=12.4, dme1_recu=1, source2=1, aiguille1=30.0)
        e = m.etat(v, True)
        self.assertNotIn("obturateur_dme1", dict(e["mobiles"]))
        self.assertEqual("".join(e["textes"][f"dme1_chiffre{i}"] for i in range(1, 5)), "0124")
        self.assertEqual(e["textes"]["mode_2"], "ADF")

    def test_erreurs(self):
        mouvement = {"element": "aiguille", "entree": "cap", "rotation": [[0, 0], [1, 1]]}
        cas = ((self.entree(svg="absent.svg"), "introuvable"),
               (self.entree(dessus="vere"), "dessus"),
               (self.entree(mouvements=[dict(mouvement, element="aiguile")],
                            entrees={"cap": None}), "vouliez-vous aiguille"),
               (self.entree(mouvements=[dict(mouvement, visible=[0, 1])], entrees={"cap": None}),
                "un seul"),
               (self.entree(mouvements=[dict(mouvement, element="verre")], entrees={"cap": None}),
                "dessus"),
               (self.entree(entrees={"cap": None}), "manquantes"))
        for entree, attendu in cas:
            with self.subTest(attendu=attendu):
                with self.assertRaises(CadranError) as e:
                    Catalogue().extend({"x.svg": entree}, "essai.yaml", self.dossier.name)
                self.assertIn(attendu, str(e.exception))


class TestPlanche(unittest.TestCase):
    def setUp(self):
        self.c = Catalogue()
        self.c.extend({"x.cadran": un_cadran()}, "essai.yaml")
        self.d = dictionnaire()

    def poses(self, *positions):
        return [self.c.poser(f"c{i}", {"cadran": "x.cadran", "position": pos}, self.d, "p")
                for i, pos in enumerate(positions)]

    def test_place(self):
        p = Planche("p", self.poses([0, 0], [50, 0]))
        self.assertEqual(p.taille, (100, 50))                       # juste la place
        with self.assertRaises(ValueError) as e:
            Planche("p", self.poses([0, 0], [40, 10]))
        self.assertIn("se chevauchent", str(e.exception))
        with self.assertRaises(ValueError) as e:
            Planche("p", self.poses([0, 0]), taille=[40, 60])
        self.assertIn("dépasse la planche", str(e.exception))
        for mauvais in (None, [], [{"cadran": "x.cadran"}]):
            with self.assertRaises(ValueError):
                Planche("p", mauvais)

    def test_etat_et_resume(self):
        p = Planche("p", self.poses([0, 0], [50, 0]))
        self.assertEqual(p.sim_datarefs(), ["a/v"])
        self.assertEqual(p.poll(0), "X-Plane absent : 2 cadrans au repos")
        self.assertIsNone(p.poll(0))                                # inchangé : rien
        p.sim_connected = True
        self.assertEqual(p.poll(0), "2 cadrans, 0/1 valeurs reçues")
        p.on_sim("a/v", 100.0, 0.0)
        self.assertEqual(p.poll(0), "2 cadrans, 1/1 valeurs reçues")
        etats = p.etat(0.0)
        self.assertEqual([pose.nom for pose, _ in etats], ["c0", "c1"])
        self.assertAlmostEqual(etats[0][1]["aiguilles"][0][0], 120.0)
        p.essai = True
        self.assertIn("Mire", p.poll(1))

    def test_lumiere_reglee(self):
        """Lumière de l'écran : nuit ou jour forcés même sans X-Plane ; avec X-Plane,
        l'intensité tempère le bouton de rétroéclairage."""
        e = {"jour": ("j", 1.0), "lampe": ("l", 1.0)}
        p = Planche("p", self.poses([0, 0]), eclairage=e)
        self.assertEqual(p.cible_lumiere(), (1.0, 0.0))             # X-Plane absent : jour
        p.regler_lumiere("nuit", 0.6)
        self.assertEqual(p.cible_lumiere(), (0.0, 0.6))
        self.assertIn("nuit, lampe à 60 %", p.poll(0))
        p.essai = True
        self.assertEqual(p.cible_lumiere(), (0.0, 0.6))             # mire de nuit aussi
        p.essai, p.sim_connected = False, True
        p.regler_lumiere("simulateur", 0.5)
        p.on_sim("j", 0.0, 0)
        p.on_sim("l", 0.8, 0)
        self.assertEqual(p.cible_lumiere(), (0.0, 0.4))             # bouton 0,8 × 50 %
        p.regler_lumiere("jour", 0.5)
        self.assertEqual(p.cible_lumiere(), (1.0, 0.0))
        self.assertTrue(p.poll(0).endswith("; jour"))
        p.regler_lumiere("nuit", 7)
        self.assertEqual(p.intensite, 1.0)                           # borné
        with self.assertRaises(ValueError):
            p.regler_lumiere("crepuscule", 0.5)
        p.etat(0.0)
        p.etat(5.0)                                                  # fondu terminé
        self.assertAlmostEqual(p.lumiere[1], 1.0, places=5)

    def test_eclairage(self):
        from pepit.logic.planche import NUIT, eclat, lumiere
        self.assertEqual(lumiere(None, None), (1.0, 0.0))           # sans valeurs : de jour
        self.assertEqual(lumiere(0.78, 0.5), (1.0, 0.5))            # midi : plein jour
        self.assertEqual(lumiere(0.0, 0.8, 28.0, 18.0), (0.0, 0.8))
        self.assertEqual(lumiere(0.0, 0.8, 12.0, 18.0), (0.0, 0.0))  # barre trop faible
        self.assertEqual(lumiere(0.0, 0.8, None, 18.0), (0.0, 0.0))
        self.assertEqual((eclat(1.0), eclat(0.0)), (1.0, NUIT))
        e = {"jour": ("j", 1.0), "lampe": ("l", 1.0), "alimentation": ("v", 1.0), "seuil": 18}
        p = Planche("p", self.poses([0, 0]), eclairage=e)
        self.assertEqual(p.sim_datarefs(), ["a/v", "j", "l", "v"])
        p.sim_connected = True
        for ref, v in (("j", 0.0), ("l", 1.0), ("v", 28.0)):
            p.on_sim(ref, v, 0.0)
        p.etat(0.0)
        self.assertEqual(p.lumiere, (1.0, 0.0))                     # fondu : pas d'un coup
        p.etat(0.3)
        self.assertTrue(0.3 < p.lumiere[0] < 0.4 and 0.6 < p.lumiere[1] < 0.7, p.lumiere)
        p.etat(5.0)
        self.assertAlmostEqual(p.lumiere[0], 0.0, places=3)
        p.essai = True                                              # la mire : de jour
        p.etat(10.0)
        self.assertAlmostEqual(p.lumiere[0], 1.0, places=3)
        for mauvais in ({"soleil": ("s", 1)}, {"alimentation": ("v", 1.0)}):
            with self.assertRaises(ValueError):
                Planche("p", self.poses([0, 0]), eclairage=mauvais)

    def test_profil_146(self):
        from pepit.logic import config
        c = config.load("config/avions/bae146-jf")
        ctrl = c.instruments["planche"].controls["planche"]
        self.assertIsInstance(ctrl, Planche)
        self.assertEqual(c.cards[c.instruments["planche"].card].product, "ECRAN")
        self.assertEqual(ctrl.taille, (270.0, 322.0))
        refs = ctrl.sim_datarefs()
        for ref in (I + "pitch_AHARS_deg_pilot", R + "nav2_relative_bearing_deg",
                    "thranda/brakes/brakePSI_RR", "thranda/engine/vibration[3]"):
            self.assertIn(ref, refs)
        freins = {p.nom: p.refs for p in ctrl.poses if p.cadran == "bae146.frein"}
        self.assertEqual(freins["frein_bas"]["gauche"], ("thranda/brakes/brakePSI_RL", 1.0))
        self.assertIsNotNone(c.cadrans)
        self.assertEqual(ctrl.eclairage["lampe"],
                         ("sim/cockpit2/switches/instrument_brightness_ratio[3]", 1.0))
        self.assertEqual(ctrl.eclairage["seuil"], 18.0)

    def test_cadrans_de_l_avion(self):
        """Un avion ajoute ses cadrans (section cadrans:), SVG dans son dossier."""
        from pepit.logic import config
        with tempfile.TemporaryDirectory() as dossier:
            Path(dossier, "c.svg").write_text(SVG, encoding="utf-8")
            data = {"cards": {"e": {"product": "ECRAN"}}, "sim": {"type": "xplane"},
                    "_dossier": dossier,
                    "cadrans": {"mon.cadran": {"dessin": "svg", "svg": "c.svg", "mouvements": [
                        {"element": "aiguille", "entree": "v", "rotation": [[0, 0], [1, 90]]}],
                        "entrees": {"v": "vitesse.indiquee"}}},
                    "instruments": {"i": {"card": "e", "controls": {"p": {
                        "type": "planche",
                        "cadrans": {"a": {"cadran": "mon.cadran", "position": [0, 0]}}}}}}}
            c = config.parse(data)
            p = c.instruments["i"].controls["p"]
            self.assertEqual(p.sim_datarefs(), [I + "airspeed_kts_pilot"])
            data["instruments"]["i"]["controls"]["p"]["cadrans"]["a"]["cadran"] = "mon.cadrn"
            with self.assertRaises(config.ConfigError) as e:
                config.parse(data)
            self.assertIn("vouliez-vous mon.cadran", str(e.exception))


class TestDessin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])

    def test_chaque_cadran(self):
        from pepit.panel.cadrans import image
        c = Catalogue.fourni()
        for nom, modele in c.modeles.items():
            with self.subTest(nom=nom):
                img = image(modele, 4.0)
                couleurs = {img.pixel(x, y) for x in range(0, img.width(), 7)
                            for y in range(0, img.height(), 7)}
                self.assertGreater(len(couleurs), 3)                # quelque chose est dessiné

    def test_svg_tourne(self):
        """Le frein du 146 en SVG : les aiguilles ne sont pas au même endroit à 0 et à 4000 psi."""
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QImage, QPainter
        from pepit.panel.cadrans import dessiner_cadran
        m = Catalogue.fourni().modeles["bae146.frein"]
        images = []
        for psi in (0, 4000):
            img = QImage(208, 208, QImage.Format_ARGB32)
            img.fill(0)
            p = QPainter(img)
            dessiner_cadran(p, m, QRectF(0, 0, 208, 208),
                            m.etat({"gauche": psi, "droite": psi}, True), 4.0)
            p.end()
            images.append(img)
        self.assertNotEqual(images[0], images[1])

    def test_projecteurs(self):
        """La nuit, les projecteurs éclairent toute la planche en ambre, selon la lampe ;
        de jour, rien ne change."""
        from pepit.panel.cadrans import projecteur, voile
        self.assertEqual(projecteur(1.0, 1.0), 0.0)
        self.assertEqual(voile(1.0, 1.0).getRgb()[:3], (255, 255, 255))
        noir, eclaire = voile(0.05, 0.0), voile(0.05, 1.0)
        self.assertEqual(len(set(noir.getRgb()[:3])), 1)             # gris : la nuit seule
        self.assertGreater(eclaire.red(), eclaire.blue())            # ambre
        self.assertGreater(eclaire.blue(), noir.blue())

    def test_svg_sans_dessus(self):
        """Sans calque « dessus », le fond garde tout ce qui n'a pas d'id (régression : un
        id None retirait tous les éléments sans id) ; l'aiguille suit la loi des nœuds."""
        m = Catalogue.fourni().modeles["bae146.anemometre"]
        self.assertIsNone(m.dessus)
        self.assertIn(b'id="graduations"', m.calques["#0"])
        self.assertGreater(len(m.calques["#0"]), 10000)
        e = m.etat(dict.fromkeys(m.entrees(), None) | {"vitesse": 200.0}, True)
        ops = dict(e["mobiles"])
        self.assertAlmostEqual(ops["aiguille_vitesse"][0][1], 183.8)
        self.assertEqual(ops["aiguille_vitesse"][0][2:], (41.5, 41.5))

    def test_planche_au_repos_et_en_essai(self):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QImage, QPainter
        from pepit.logic import config
        from pepit.panel.planche import dessiner
        p = config.load("config/avions/bae146-jf").instruments["planche"].controls["planche"]
        for essai in (False, True):
            p.essai = essai
            img = QImage(432, 515, QImage.Format_RGB32)
            img.fill(0)
            peintre = QPainter(img)
            dessiner(peintre, p, QRectF(0, 0, 432, 515))
            peintre.end()
            centre = img.pixelColor(216, 250)
            self.assertNotEqual((centre.red(), centre.green(), centre.blue()), (0, 0, 0))

    def test_onglet_lumiere(self):
        """L'onglet de la planche règle sa lumière et la garde (config/ecrans.yaml)."""
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        from pepit.hw import screens
        from pepit.logic import config
        from pepit.panel.planche import PlancheWidget
        QApplication.instance() or QApplication([])
        p = config.load("config/avions/bae146-jf").instruments["planche"].controls["planche"]
        gardes = {"planche": screens.ScreenSetup(lumiere="nuit", intensite=40)}
        with mock.patch.object(screens, "load_screens", return_value=gardes), \
                mock.patch.object(screens, "save_screens") as sauver:
            w = PlancheWidget(p)
            self.assertEqual((p.mode_lumiere, p.intensite), ("nuit", 0.4))   # relu
            sauver.assert_not_called()
            w.intensite.setValue(70)
            self.assertEqual(p.intensite, 0.7)
            w.mode_lumiere.setCurrentIndex(w.mode_lumiere.findData("jour"))
            self.assertEqual(p.mode_lumiere, "jour")
            self.assertFalse(w.intensite.isEnabled())
            garde = sauver.call_args[0][0]["planche"]
            self.assertEqual((garde.lumiere, garde.intensite, garde.output), ("jour", 70, ""))
            w.margins[0].setValue(12)                    # le cadrage garde la lumière
            garde = sauver.call_args[0][0]["planche"]
            self.assertEqual((garde.margins[0], garde.lumiere), (12, "jour"))
            w.window.close()

    def test_nuit_et_lampe(self):
        """De nuit la planche s'assombrit ; la lampe allumée, le frein SVG s'éclaire."""
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QImage, QPainter
        from pepit.logic import config
        from pepit.panel.planche import dessiner
        p = config.load("config/avions/bae146-jf").instruments["planche"].controls["planche"]
        p.sim_connected = True

        def rendu(jour, lampe):
            for ref, v in ((p.eclairage["jour"][0], jour), (p.eclairage["lampe"][0], lampe),
                           (p.eclairage["alimentation"][0], 28.0)):
                p.on_sim(ref, v, 0.0)
            p._t = None
            p.etat(0.0)
            p.etat(10.0)
            img = QImage(270, 322, QImage.Format_RGB32)
            img.fill(0)
            peintre = QPainter(img)
            dessiner(peintre, p, QRectF(0, 0, 270, 322))
            peintre.end()
            return sum(img.pixelColor(x, y).red() for x in range(215, 270, 3)
                       for y in range(190, 300, 3))
        jour, nuit, lampe = rendu(0.8, 0.0), rendu(0.0, 0.0), rendu(0.0, 1.0)
        self.assertLess(nuit, jour / 5)
        self.assertGreater(lampe, nuit * 2)

    def test_exports(self):
        import contextlib
        import io
        from pepit import cli
        with tempfile.TemporaryDirectory() as dossier, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["cadrans", "--filtre", "frein", "--images", dossier]), 0)
            self.assertEqual(sorted(os.listdir(dossier)), ["bae146-frein.png", "exemple-frein.png"])
            self.assertEqual(cli.main(["cadrans", "--filtre", "rmi", "--svg", dossier]), 0)
            racine = ET.parse(Path(dossier, "bae146-rmi.svg")).getroot()
            self.assertEqual((racine.get("width"), racine.get("viewBox")), ("83mm", "0 0 83 100"))


if __name__ == "__main__":
    unittest.main()
