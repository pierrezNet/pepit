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
        p = c.poser("rmi", {"cadran": "bae146.rmi", "position": [0, 0], "libelles": ["VOR", "ADF"],
                            "entrees": {"aiguille2": None}}, dico, "planche.rmi")
        self.assertEqual(p.modele.libelles, ("VOR", "ADF"))
        self.assertEqual(c.modeles["bae146.rmi"].libelles, ("NAV", "NAV"))   # intact
        self.assertIsNone(p.refs["aiguille2"])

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
        m = self.c.modeles["bae146.horizon"]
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
        m = self.c.modeles["bae146.anemometre"]
        e = m.etat({"vitesse": 140.0, "consigne": None, "altitude": 30000.0}, True)
        self.assertAlmostEqual(e["angle"], 112)
        self.assertIsNone(e["consigne"])
        self.assertTrue(all(200 <= a % 360 <= 345 for _, a in e["mach"]))
        repos = m.etat({"vitesse": 0, "consigne": None, "altitude": None}, True)
        self.assertEqual(repos["angle"], -6)
        exterieure = e["echelles"][0]
        self.assertEqual([t for _, t in exterieure["chiffres"]], ["60", "80", "100", "120", "140"])

    def test_hsi_rmi_radioaltimetre(self):
        hsi = self.c.modeles["bae146.hsi"]
        v = dict.fromkeys(hsi.entrees())
        v.update(cap=355.0, ecart=9.0, ecart_affiche=1, miles=7.3, miles_recu=1, vitesse_sol=245.4)
        e = hsi.etat(v, True)
        self.assertEqual((e["ecart"], e["miles"], e["vitesse_sol"]), (2.5, "7.3", "245"))
        self.assertEqual(hsi.etat(v, False)["vitesse_sol"], "")
        rmi = self.c.modeles["bae146.rmi"]
        v = dict.fromkeys(rmi.entrees())
        v.update(dme1=7.3, dme1_recu=1)
        self.assertEqual(rmi.etat(v, True)["dme"], ("0073", "----"))
        ra = self.c.modeles["bae146.radioaltimetre"]
        e = ra.etat({"hauteur": 180.0, "dh": 200.0}, True)
        self.assertEqual((e["hauteur"], e["dh"], e["minimum"]), ("180", "200", True))
        self.assertEqual(ra.etat({"hauteur": 180.0, "dh": 200.0}, False)["hauteur"], "")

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
        self.assertEqual(set(m.calques), {"", "aiguille", "voyant", "verre"})
        self.assertTrue(m.entrees()["cap"].angle and m.entrees()["cap"].lisse)
        self.assertFalse(m.entrees()["alarme"].lisse)
        e = m.etat({"cap": 90.0, "assiette": 10.0, "alarme": 0}, True)
        self.assertEqual(e["mobiles"], [("aiguille", [("rotation", 90.0, 20.0, 10.0),
                                                      ("translation", 0.0, 5.0)])])
        e = m.etat({"cap": None, "assiette": None, "alarme": 1}, True)
        self.assertEqual([el for el, _ in e["mobiles"]], ["aiguille", "voyant"])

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
        """Le cadran SVG d'exemple : l'aiguille n'est pas au même endroit à 0 et à 4000 psi."""
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QImage, QPainter
        from pepit.panel.cadrans import dessiner_cadran
        m = Catalogue.fourni().modeles["exemple.frein"]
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
