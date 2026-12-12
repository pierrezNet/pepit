"""Cadrans : les instruments que Pepit dessine sur un écran, décrits un par un dans un
catalogue, puis assemblés en planche de bord (logic/planche.py).

Comme le dictionnaire des fonctions, le catalogue a deux niveaux :
- base : config/cadrans/*.yaml, fourni avec le programme ;
- avion : section « cadrans: » d'un fichier du dossier de l'avion, qui ajoute des
  cadrans ou en remplace.

Une entrée décrit un instrument seul, indépendant de toute planche :

    bae146.frein:
      description: pression des freins, deux aiguilles de 0 à 4000 psi
      dessin: cadran                       # modèle de dessin (MODELES, plus bas)
      taille: [52, 52]                     # mm
      echelles: …                          # réglages propres au modèle
      entrees:                             # ce que lit le cadran : une fonction du
        gauche: freins.pression.gauche.1   #   dictionnaire, un dataref, ou null
      essai: {gauche: 3000}                # valeurs de la mire

Deux sortes de modèles :
- dessinés par Pepit et réglables (horizon, anemometre, hsi, rmi, radioaltimetre) : la
  forme est dans le code, le YAML règle les échelles et branche les entrées ;
- génériques, décrits entièrement dans le YAML : « cadran » (rond, échelles et
  aiguilles) et « colonnes » (échelles verticales à index). Un nouvel instrument de ce
  genre s'écrit sans une ligne de code.

Ce module ne dessine rien : chaque modèle change ses entrées en un état à dessiner
(angles, textes, positions) ; le dessin est dans panel/cadrans.py. Entre deux valeurs
d'X-Plane, les aiguilles glissent (lissage exponentiel, constante LISSAGE).
"""

import copy
import difflib
import math
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..chemins import FOURNI
from .atmosphere import mach_to_cas
from .dictionary import is_logical

CADRANS_DIR = FOURNI / "cadrans"            # fourni avec le programme
LISSAGE = 0.06                               # s : constante de temps des aiguilles
COULEURS = ("blanc", "jaune", "orange", "rouge", "vert")
CHAMPS = {"description", "avion", "auteur", "verifie", "dessin", "taille", "entrees", "essai"}
CHAMPS_POSE = {"cadran", "position", "taille", "entrees"}
REQUIS = object()                            # réglage sans valeur par défaut


class CadranError(ValueError):
    pass


# ---------------------------------------------------------------- calculs (testés)
def angle_echelle(points, v, butee=None):
    """Valeur → angle (degrés, sens horaire depuis le haut) sur une échelle donnée par
    points [(valeur, angle)], linéaire entre deux points. Sous le premier point :
    `butee` (l'aiguille au repos), sinon le premier angle."""
    if v is None or v < points[0][0]:
        return points[0][1] if butee is None else butee
    for (v0, a0), (v1, a1) in zip(points, points[1:]):
        if v <= v1:
            return a0 + (a1 - a0) * (v - v0) / (v1 - v0)
    return points[-1][1]


def anneau_mach(points, altitude_ft, de=0.40, a=0.80, pas=0.01):
    """Graduations de l'anneau Mach d'un anémomètre : [(mach, angle)] à l'altitude
    pression donnée. Sur le vrai cadran, l'anneau tourne avec l'altitude pour que
    l'aiguille lise aussi le Mach ; ici, chaque graduation est placée à l'angle de la
    vitesse indiquée qui donne ce Mach."""
    if altitude_ft is None:
        return []
    out = []
    for i in range(round((a - de) / pas) + 1):
        m = round(de + i * pas, 2)
        cas = mach_to_cas(m, max(0.0, altitude_ft))
        if points[0][0] <= cas <= points[-1][0]:
            out.append((m, angle_echelle(points, cas)))
    return out


def multiple(v, pas):
    return pas is not None and abs(v / pas - round(v / pas)) < 1e-6


def graduations(de, a, petit, grand):
    """[(valeur, longue)] de `de` à `a` tous les `petit`, longues aux multiples de `grand`."""
    n = int(round((a - de) / petit))
    return [(de + i * petit, multiple(de + i * petit, grand)) for i in range(n + 1)]


def ecart_angle(a, b):
    """Plus petit écart signé de a vers b (degrés), dans ]-180, 180]."""
    d = (b - a) % 360.0
    return d - 360.0 if d > 180.0 else d


def lisser(actuel, cible, dt, angle=False, constante=LISSAGE):
    """Un pas de glissement de `actuel` vers `cible` après `dt` secondes."""
    if actuel is None or cible is None or dt <= 0:
        return cible if actuel is None or cible is None else actuel
    k = 1.0 - math.exp(-dt / constante)
    if angle:
        return (actuel + ecart_angle(actuel, cible) * k) % 360.0
    return actuel + (cible - actuel) * k


def borne(x, lo, hi):
    return None if x is None else min(hi, max(lo, x))


def compteur_dme(nm, recu=True):
    """Compteur du RMI : 4 chiffres, le dernier en dixièmes (12,4 NM → « 0124 »)."""
    if nm is None or not recu or nm < 0:
        return "----"
    return f"{min(nm, 999.9) * 10:04.0f}"


def miles(nm, recu=True):
    """Fenêtre MILES du HSI : vide sans DME."""
    return "" if nm is None or not recu or nm < 0 else f"{min(nm, 999.9):.1f}"


def vitesse_sol(kt):
    return "" if kt is None else f"{max(0.0, kt):.0f}"


def radioaltimetre(ft, maximum):
    """Fenêtre du radioaltimètre : vide au-dessus de `maximum` (comme l'instrument)."""
    if ft is None or ft > maximum:
        return ""
    return f"{max(0.0, ft):.0f}"


def libelle(v):
    """Chiffre d'une graduation : 2.0 → « 2 », 0.5 → « 0.5 »."""
    return f"{v:g}"


# ---------------------------------------------------------------- vérification du YAML
def _taille(v, ou):
    try:
        w, h = (float(x) for x in v)
    except (TypeError, ValueError):
        raise CadranError(f"{ou} : taille: [largeur, hauteur] en mm") from None
    if w <= 0 or h <= 0:
        raise CadranError(f"{ou} : taille: [largeur, hauteur] en mm, positives")
    return w, h


def _nombres(v, n, ou, quoi):
    try:
        out = tuple(float(x) for x in v)
    except (TypeError, ValueError):
        out = ()
    if len(out) != n:
        raise CadranError(f"{ou} : {quoi}")
    return out


def _points(v, ou):
    """[[valeur, angle], …] croissant en valeur, au moins deux points."""
    try:
        points = tuple((float(a), float(b)) for a, b in v)
    except (TypeError, ValueError):
        points = ()
    if len(points) < 2 or any(p[0] >= q[0] for p, q in zip(points, points[1:])):
        raise CadranError(f"{ou} : [[valeur, angle], …], au moins deux points, valeurs croissantes")
    return points


def _dict(v, ou, cles=None, quoi="un tableau"):
    if not isinstance(v, dict) or not v:
        raise CadranError(f"{ou} : {quoi} attendu")
    if cles is not None:
        inconnues = set(v) - set(cles)
        if inconnues:
            raise CadranError(f"{ou} : champs inconnus {sorted(inconnues)}"
                              f" (connus : {', '.join(sorted(cles))})")
    return v


def _couleur(v, ou):
    if v not in COULEURS:
        raise CadranError(f"{ou} : couleur {v!r} inconnue (connues : {', '.join(COULEURS)})")
    return v


def _chiffres(spec, ou):
    """Chiffres d'une échelle : liste de valeurs ([60, 80]) ou {valeur: texte}."""
    if spec is None:
        return None
    if isinstance(spec, dict):
        try:
            return [(float(v), str(t)) for v, t in spec.items()]
        except (TypeError, ValueError):
            raise CadranError(f"{ou} : chiffres: {{valeur: texte}}") from None
    try:
        return [(float(v), libelle(float(v))) for v in spec]
    except (TypeError, ValueError):
        raise CadranError(f"{ou} : chiffres: [valeur, …] ou {{valeur: texte}}") from None


# ---------------------------------------------------------------- modèles
@dataclass(frozen=True)
class Entree:
    lisse: bool = False          # l'aiguille glisse vers la valeur (sinon : d'un coup)
    angle: bool = False          # tourne sur 360° (cap) : glisse par le plus court


L, A, B = Entree(lisse=True), Entree(lisse=True, angle=True), Entree()


class Modele:
    """Un modèle de dessin. Sous-classes : `dessin` (nom dans le YAML et dans
    panel/cadrans.py), `ENTREES`, `REGLAGES` (valeurs par défaut, REQUIS sinon),
    `ESSAI` (valeurs de la mire), `etat()`."""
    dessin = None
    resume = ""
    TAILLE = None                 # mm, taille propre du dessin (None : celle du YAML)
    PROPRE = True                 # le dessin a sa taille : « taille » du YAML l'agrandit
    ENTREES = {}
    REGLAGES = {}
    ESSAI = {}

    def __init__(self, reglages, ou, taille=None, dossier=None):
        self.ou = ou
        self.dossier = Path(dossier) if dossier is not None else CADRANS_DIR
        inconnus = set(reglages) - set(self.REGLAGES)
        if inconnus:
            connus = ", ".join(sorted(self.REGLAGES)) or "aucun"
            raise CadranError(f"{ou} : réglages inconnus {sorted(inconnus)} pour le dessin"
                              f" « {self.dessin} » (connus : {connus})")
        manque = [k for k, v in self.REGLAGES.items() if v is REQUIS and k not in reglages]
        if manque:
            raise CadranError(f"{ou} : le dessin « {self.dessin} » demande {', '.join(manque)}")
        self.r = {**self.REGLAGES, **reglages}
        self.taille = self.TAILLE
        if not self.PROPRE:
            if taille is None:
                raise CadranError(f"{ou} : taille: [largeur, hauteur] en mm (dessin « {self.dessin} »)")
            self.taille = _taille(taille, ou)
        self.preparer()
        self._essai = dict(self.ESSAI)

    def preparer(self):
        """Vérifie les réglages et prépare ce qui ne change pas (graduations…)."""

    def entrees(self):
        return self.ENTREES

    def essai(self):
        return self._essai

    def etat(self, v, connecte):
        """Entrées {nom: valeur ou None} (lissées) → ce que dessine panel/cadrans.py."""
        raise NotImplementedError


class Horizon(Modele):
    dessin = "horizon"
    resume = "horizon artificiel : assiette, inclinaison, directeur de vol, glide, localizer, bille"
    TAILLE = (127.0, 133.0)
    ENTREES = {"assiette": L, "inclinaison": A, "derapage": L, "fd_assiette": L,
               "fd_inclinaison": L, "fd_mode": B, "glide": L, "glide_affiche": B,
               "localizer": L, "localizer_affiche": B}
    ESSAI = {"assiette": 5.0, "inclinaison": 15.0, "derapage": 2.0, "fd_assiette": 2.0,
             "fd_inclinaison": -8.0, "fd_mode": 1, "glide": 0.8, "glide_affiche": 1,
             "localizer": -0.5, "localizer_affiche": 1}

    def etat(self, v, connecte):
        glide = v["glide"] if v["glide_affiche"] else None
        loc = v["localizer"] if v["localizer_affiche"] else None
        return {"tangage": v["assiette"] or 0.0, "roulis": v["inclinaison"] or 0.0,
                "bille": borne(v["derapage"] or 0.0, -8.0, 8.0),
                "dv": bool(v["fd_mode"]) and v["fd_assiette"] is not None,
                "dv_tangage": borne(v["fd_assiette"] or 0.0, -15.0, 15.0),
                "dv_roulis": borne(v["fd_inclinaison"] or 0.0, -30.0, 30.0),
                "glide": borne(glide, -2.5, 2.5), "loc": borne(loc, -2.5, 2.5),
                "panne": not connecte}


class Anemometre(Modele):
    dessin = "anemometre"
    resume = "anémomètre à deux échelles (extérieure, intérieure), anneau Mach, index de consigne"
    TAILLE = (83.0, 83.0)
    ENTREES = {"vitesse": L, "consigne": L, "altitude": B}
    REGLAGES = {"echelle": REQUIS, "butee": None, "exterieure": REQUIS, "interieure": REQUIS,
                "mach": None}
    ESSAI = {"vitesse": 180.0, "consigne": 210.0, "altitude": 15000.0}

    def preparer(self):
        ou = self.ou
        self.points = _points(self.r["echelle"], f"{ou}.echelle")
        self.butee = None if self.r["butee"] is None else float(self.r["butee"])
        self.echelles = []
        for nom in ("exterieure", "interieure"):
            spec = _dict(self.r[nom], f"{ou}.{nom}", ("de", "a", "graduations", "chiffres"))
            de, a = (float(spec.get(k, 0)) for k in ("de", "a"))
            petit, grand = _nombres(spec.get("graduations"), 2, f"{ou}.{nom}.graduations",
                                    "graduations: [petite, grande]")
            chiffres = _chiffres(spec.get("chiffres"), f"{ou}.{nom}.chiffres") or []
            valeurs = {v for v, _ in chiffres}
            self.echelles.append({
                "graduations": [(angle_echelle(self.points, x), longue or x in valeurs)
                                for x, longue in graduations(de, a, petit, grand)],
                "chiffres": [(angle_echelle(self.points, x), t) for x, t in chiffres]})
        mach = self.r["mach"]
        self.mach = None
        if mach is not None:
            spec = _dict(mach, f"{ou}.mach", ("de", "a", "secteur"))
            self.mach = (float(spec.get("de", 0.4)), float(spec.get("a", 0.8)),
                         _nombres(spec.get("secteur", (0, 360)), 2, f"{ou}.mach.secteur",
                                  "secteur: [de, à] en degrés"))

    def etat(self, v, connecte):
        anneau = []
        if self.mach is not None:
            de, a, (s0, s1) = self.mach
            anneau = [(m, ang) for m, ang in anneau_mach(self.points, v["altitude"], de, a)
                      if s0 <= ang % 360 <= s1]
        return {"angle": angle_echelle(self.points, v["vitesse"], self.butee),
                "consigne": None if v["consigne"] is None
                else angle_echelle(self.points, v["consigne"]),
                "echelles": self.echelles, "mach": anneau}


class Hsi(Modele):
    dessin = "hsi"
    resume = "HSI : rose, flèche de route et barre d'écart, TO/FROM, index de cap, glide, MILES, GND SPEED"
    TAILLE = (127.0, 133.0)
    ENTREES = {"cap": A, "route": A, "consigne": A, "ecart": L, "ecart_affiche": B,
               "vers": B, "glide": L, "glide_affiche": B, "miles": B, "miles_recu": B,
               "vitesse_sol": B}
    ESSAI = {"cap": 45.0, "route": 70.0, "consigne": 90.0, "ecart": -0.5, "ecart_affiche": 1,
             "vers": 1, "glide": 0.8, "glide_affiche": 1, "miles": 12.4, "miles_recu": 1,
             "vitesse_sol": 245.0}

    def etat(self, v, connecte):
        ecart = v["ecart"] if v["ecart_affiche"] else None
        glide = v["glide"] if v["glide_affiche"] else None
        return {"cap": v["cap"] or 0.0, "route": v["route"] or 0.0, "consigne": v["consigne"],
                "ecart": borne(ecart, -2.5, 2.5), "vers": int(v["vers"] or 0),
                "glide": borne(glide, -2.5, 2.5),
                "miles": miles(v["miles"], bool(v["miles_recu"])),
                "vitesse_sol": vitesse_sol(v["vitesse_sol"]) if connecte else "",
                "panne": not connecte}


class Rmi(Modele):
    dessin = "rmi"
    resume = "RMI : rose tournante, aiguilles simple et double, compteurs DME-1 et DME-2"
    TAILLE = (83.0, 100.0)
    ENTREES = {"cap": A, "aiguille1": A, "aiguille2": A, "dme1": B, "dme1_recu": B,
               "dme2": B, "dme2_recu": B}
    REGLAGES = {"libelles": ["NAV", "NAV"]}
    ESSAI = {"cap": 45.0, "aiguille1": 30.0, "aiguille2": -60.0, "dme1": 12.4, "dme1_recu": 1,
             "dme2": 33.0, "dme2_recu": 1}

    def preparer(self):
        libelles = self.r["libelles"]
        if not isinstance(libelles, list) or len(libelles) != 2:
            raise CadranError(f"{self.ou} : libelles: [aiguille simple, aiguille double]")
        self.libelles = tuple(str(x) for x in libelles)

    def etat(self, v, connecte):
        return {"cap": v["cap"] or 0.0, "aiguilles": (v["aiguille1"], v["aiguille2"]),
                "dme": (compteur_dme(v["dme1"], bool(v["dme1_recu"])),
                        compteur_dme(v["dme2"], bool(v["dme2_recu"]))),
                "sources": self.libelles}


class Radioaltimetre(Modele):
    dessin = "radioaltimetre"
    resume = "radioaltimètre à chiffres : hauteur, DH affichée, voyant DH"
    TAILLE = (51.0, 24.0)
    ENTREES = {"hauteur": B, "dh": B}
    REGLAGES = {"maximum": 2500}
    ESSAI = {"hauteur": 850.0, "dh": 200.0}

    def etat(self, v, connecte):
        h, dh = v["hauteur"], v["dh"]
        return {"hauteur": radioaltimetre(h, float(self.r["maximum"])) if connecte else "",
                "dh": "---" if dh is None else f"{max(0.0, dh):03.0f}",
                "minimum": connecte and None not in (h, dh) and h <= dh}


class Cadran(Modele):
    """Cadran rond générique, entièrement décrit dans le YAML :

        echelles:                     # une ou plusieurs échelles
          gauche:
            angles: [[0, 215], [4000, 325]]   # valeur → angle, sens horaire depuis le haut
            graduations: [250, 1000]          # petites, grandes (en unités de la valeur)
            chiffres: {1000: "1", 2000: "2"}  # ou une liste de valeurs : [0, 10, 20]
        aiguilles:                    # entrée → échelle (ou {echelle:, couleur:})
          gauche: gauche
        textes:                       # inscriptions : position de -1 à 1 (rayon)
          - {texte: BRAKE, position: [0, -0.35], taille: 2.8}
    """
    dessin = "cadran"
    resume = "cadran rond générique : échelles, aiguilles et inscriptions décrites dans le YAML"
    PROPRE = False
    REGLAGES = {"echelles": REQUIS, "aiguilles": REQUIS, "textes": []}

    def preparer(self):
        ou = self.ou
        self.echelles = {}
        for nom, spec in _dict(self.r["echelles"], f"{ou}.echelles").items():
            o = f"{ou}.echelles.{nom}"
            spec = _dict(spec, o, ("angles", "graduations", "chiffres"))
            points = _points(spec.get("angles"), f"{o}.angles")
            ticks = []
            if spec.get("graduations") is not None:
                petit, grand = _nombres(spec["graduations"], 2, f"{o}.graduations",
                                        "graduations: [petite, grande]")
                ticks = [(angle_echelle(points, x), longue)
                         for x, longue in graduations(points[0][0], points[-1][0], petit, grand)]
            chiffres = [(angle_echelle(points, x), t)
                        for x, t in _chiffres(spec.get("chiffres"), f"{o}.chiffres") or []]
            self.echelles[str(nom)] = {"points": points, "graduations": ticks, "chiffres": chiffres}
        self.aiguilles = {}
        for entree, spec in _dict(self.r["aiguilles"], f"{ou}.aiguilles").items():
            o = f"{ou}.aiguilles.{entree}"
            if isinstance(spec, str):
                spec = {"echelle": spec}
            spec = _dict(spec, o, ("echelle", "couleur"), "une échelle")
            if spec.get("echelle") not in self.echelles:
                raise CadranError(f"{o} : échelle {spec.get('echelle')!r} inconnue"
                                  f" (connues : {', '.join(self.echelles)})")
            self.aiguilles[str(entree)] = (spec["echelle"], _couleur(spec.get("couleur", "blanc"), o))
        self.textes = []
        for i, t in enumerate(self.r["textes"] or []):
            o = f"{ou}.textes[{i}]"
            t = _dict(t, o, ("texte", "position", "taille", "couleur", "gras"), "{texte:, position:}")
            x, y = _nombres(t.get("position"), 2, o, "position: [x, y], de -1 à 1")
            self.textes.append({"texte": str(t.get("texte", "")), "x": x, "y": y,
                                "taille": float(t.get("taille", 3.0)),
                                "couleur": _couleur(t.get("couleur", "blanc"), o),
                                "gras": bool(t.get("gras", True))})
        self.ENTREES = {e: L for e in self.aiguilles}
        self.ESSAI = {}
        for e, (nom, _) in self.aiguilles.items():
            points = self.echelles[nom]["points"]
            self.ESSAI[e] = points[0][0] + 0.6 * (points[-1][0] - points[0][0])

    def etat(self, v, connecte):
        return {"echelles": list(self.echelles.values()),
                "aiguilles": [(angle_echelle(self.echelles[nom]["points"], v[e]), couleur)
                              for e, (nom, couleur) in self.aiguilles.items()],
                "textes": self.textes}


class Colonnes(Modele):
    """Échelles verticales côte à côte, un index triangulaire par colonne, entièrement
    décrites dans le YAML :

        echelle: {de: 0, a: 3, graduations: [0.2, 1]}   # chiffres : les grandes
        colonnes: {moteur1: "1", moteur2: "2"}          # entrée → libellé sous la colonne
        titre: VIBN
    """
    dessin = "colonnes"
    resume = "échelles verticales à index (une par entrée), décrites dans le YAML"
    PROPRE = False
    REGLAGES = {"echelle": REQUIS, "colonnes": REQUIS, "titre": ""}

    def preparer(self):
        ou = self.ou
        spec = _dict(self.r["echelle"], f"{ou}.echelle", ("de", "a", "graduations", "chiffres"))
        self.de, self.a = float(spec.get("de", 0)), float(spec.get("a", 1))
        if self.a <= self.de:
            raise CadranError(f"{ou}.echelle : « a » doit dépasser « de »")
        petit, grand = _nombres(spec.get("graduations"), 2, f"{ou}.echelle.graduations",
                                "graduations: [petite, grande]")
        chiffres = dict(_chiffres(spec.get("chiffres"), f"{ou}.echelle.chiffres") or [])
        self.graduations = [((x - self.de) / (self.a - self.de), longue,
                             chiffres.get(x, libelle(x) if longue and not chiffres else None))
                            for x, longue in graduations(self.de, self.a, petit, grand)]
        colonnes = _dict(self.r["colonnes"], f"{ou}.colonnes")
        self.colonnes = {str(e): str(t) for e, t in colonnes.items()}
        self.ENTREES = {e: L for e in self.colonnes}
        self.ESSAI = {e: self.de + (0.4 + 0.1 * (i % 3)) * (self.a - self.de)
                      for i, e in enumerate(self.colonnes)}

    def etat(self, v, connecte):
        def fraction(x):
            return None if x is None else borne((x - self.de) / (self.a - self.de), 0.0, 1.0)
        return {"graduations": self.graduations, "titre": str(self.r["titre"] or ""),
                "colonnes": [(t, fraction(v[e])) for e, t in self.colonnes.items()]}


# ---------------------------------------------------------------- dessin SVG (Inkscape…)
SVG_NS = "http://www.w3.org/2000/svg"
GARDES = {"defs", "style", "namedview", "metadata", "title", "desc"}
UNITES = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "px": 25.4 / 96,
          "": 25.4 / 96}
for _prefixe, _ns in (("", SVG_NS), ("xlink", "http://www.w3.org/1999/xlink"),
                      ("inkscape", "http://www.inkscape.org/namespaces/inkscape"),
                      ("sodipodi", "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd")):
    ET.register_namespace(_prefixe, _ns)


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def longueur_mm(texte):
    """« 52mm », « 3in », « 200 » (px à 96 ppp) → mm ; None si illisible."""
    m = re.fullmatch(r"\s*([0-9.]+)\s*([a-z]*)\s*", str(texte or ""))
    if not m or m.group(2) not in UNITES:
        return None
    return float(m.group(1)) * UNITES[m.group(2)]


def svg_retirer(racine, ids):
    """Retire de l'arbre les éléments dont l'id est dans `ids` (copie)."""
    racine = copy.deepcopy(racine)

    def visiter(el):
        for enfant in list(el):
            if enfant.get("id") in ids:
                el.remove(enfant)
            else:
                visiter(enfant)
    visiter(racine)
    return racine


def svg_garder(racine, ids):
    """Ne garde que les éléments dont l'id est dans `ids` (avec leur contenu, les groupes
    qui les contiennent, et les définitions : dégradés, styles) (copie)."""
    racine = copy.deepcopy(racine)

    def visiter(el):
        garde = False
        for enfant in list(el):
            if enfant.get("id") in ids or _local(enfant.tag) in GARDES or visiter(enfant):
                garde = True
            else:
                el.remove(enfant)
        return garde
    visiter(racine)
    return racine


@dataclass(frozen=True)
class Mouvement:
    element: str
    entree: str
    sorte: str                    # rotation, translation, visible
    points: tuple                 # rotation : ((v, angle)) ; translation : ((v, dx, dy)) ;
    pivot: tuple = (0.0, 0.0)     # visible : (de, a)


class Svg(Modele):
    """Cadran dessiné dans un logiciel de dessin (Inkscape…) et enregistré en SVG ; Pepit
    fait bouger les éléments nommés (id) selon les entrées :

        svg: svg/frein.svg            # relatif au dossier du catalogue (ou de l'avion)
        dessus: verre                 # facultatif : calque dessiné par-dessus ce qui bouge
        mouvements:                   # dans l'ordre où ils s'appliquent à l'élément
          - {element: aiguille_g, entree: gauche, rotation: [[0, 0], [4000, 110]], pivot: [26, 26]}
          - {element: ciel, entree: assiette, translation: [[-20, [0, -15]], [20, [0, 15]]]}
          - {element: drapeau, entree: panne, visible: [1, 1]}

    Angles en degrés, sens horaire, par rapport au dessin ; pivot et déplacements en mm
    dans le document. Le reste du dessin est le fond, fixe. Ce module lit le fichier et
    le découpe en calques (XML) ; panel/cadrans.py les dessine."""
    dessin = "svg"
    resume = "dessin SVG (Inkscape…) : le fond est fixe, les éléments nommés tournent, glissent ou s'allument"
    REGLAGES = {"svg": REQUIS, "mouvements": REQUIS, "dessus": None}

    def preparer(self):
        ou = self.ou
        chemin = Path(str(self.r["svg"]))
        if not chemin.is_absolute():
            chemin = self.dossier / chemin
        if not chemin.is_file():
            raise CadranError(f"{ou} : fichier SVG introuvable : {chemin}")
        try:
            racine = ET.parse(chemin).getroot()
        except ET.ParseError as e:
            raise CadranError(f"{ou} : {chemin.name} n'est pas un SVG lisible ({e})") from None
        if _local(racine.tag) != "svg":
            raise CadranError(f"{ou} : {chemin.name} n'est pas un fichier SVG")
        boite = [float(x) for x in (racine.get("viewBox") or "").replace(",", " ").split()]
        largeur, hauteur = longueur_mm(racine.get("width")), longueur_mm(racine.get("height"))
        if len(boite) != 4:
            if largeur is None or hauteur is None:
                raise CadranError(f"{ou} : {chemin.name} : ni viewBox ni largeur et hauteur")
            boite = [0.0, 0.0, largeur / UNITES["px"], hauteur / UNITES["px"]]
        if largeur is None or hauteur is None:      # sans unités : 1 unité = 1 px
            largeur, hauteur = boite[2] * UNITES["px"], boite[3] * UNITES["px"]
        self.chemin = chemin
        self.taille = (largeur, hauteur)
        self.unite = largeur / boite[2]             # mm par unité du document
        self.origine_doc = (boite[0], boite[1])
        ids = {el.get("id") for el in racine.iter() if el.get("id")}
        dessus = self.r["dessus"]
        if dessus is not None and dessus not in ids:
            raise CadranError(f"{ou} : dessus: aucun élément d'id « {dessus} » dans {chemin.name}")
        self.mouvements = []
        if not isinstance(self.r["mouvements"], list) or not self.r["mouvements"]:
            raise CadranError(f"{ou} : mouvements: [{{element:, entree:, rotation: …}}, …]")
        cycliques = set()
        for i, m in enumerate(self.r["mouvements"]):
            o = f"{ou}.mouvements[{i}]"
            m = _dict(m, o, ("element", "entree", "rotation", "pivot", "translation", "visible",
                             "cyclique"), "{element:, entree:, rotation: …}")
            element, entree = m.get("element"), m.get("entree")
            if element not in ids:
                proches = difflib.get_close_matches(str(element), sorted(ids), n=3)
                raise CadranError(f"{o} : aucun élément d'id « {element} » dans {chemin.name}"
                                  + (f" (vouliez-vous {', '.join(proches)} ?)" if proches else ""))
            if element == dessus:
                raise CadranError(f"{o} : « {element} » est le calque du dessus, il ne bouge pas")
            if not isinstance(entree, str) or not entree:
                raise CadranError(f"{o} : entree: <nom>, le nom de la valeur lue (voir entrees:)")
            sortes = [k for k in ("rotation", "translation", "visible") if k in m]
            if len(sortes) != 1:
                raise CadranError(f"{o} : un seul de rotation, translation, visible")
            sorte = sortes[0]
            if sorte == "rotation":
                points = _points(m["rotation"], f"{o}.rotation")
                pivot = _nombres(m.get("pivot", (largeur / 2, hauteur / 2)), 2, f"{o}.pivot",
                                 "pivot: [x, y] en mm dans le document")
            elif sorte == "translation":
                try:
                    points = tuple((float(v), float(d[0]), float(d[1])) for v, d in m["translation"])
                except (TypeError, ValueError, IndexError):
                    points = ()
                if len(points) < 2 or any(p[0] >= q[0] for p, q in zip(points, points[1:])):
                    raise CadranError(f"{o}.translation : [[valeur, [dx, dy]], …] en mm, au moins"
                                      " deux points, valeurs croissantes")
                pivot = (0.0, 0.0)
            else:
                points = _nombres(m["visible"], 2, f"{o}.visible", "visible: [de, à]")
                pivot = (0.0, 0.0)
            if m.get("cyclique"):
                cycliques.add(entree)
            self.mouvements.append(Mouvement(element, entree, sorte, points, pivot))
        self.mobiles = list(dict.fromkeys(m.element for m in self.mouvements))
        self.dessus = dessus
        # calques : le fond (sans ce qui bouge ni le dessus), chaque élément mobile, le dessus
        texte = ET.tostring
        self.calques = {"": texte(svg_retirer(racine, set(self.mobiles) | {dessus}))}
        for el in self.mobiles + ([dessus] if dessus else []):
            self.calques[el] = texte(svg_garder(racine, {el}))
        self.ENTREES = {}
        for m in self.mouvements:
            lisse = m.sorte != "visible" or self.ENTREES.get(m.entree, B).lisse
            self.ENTREES[m.entree] = Entree(lisse=lisse, angle=m.entree in cycliques)
        self.ESSAI = {}
        for m in self.mouvements:
            if m.entree not in self.ESSAI:
                bas, haut = (m.points[0], m.points[1]) if m.sorte == "visible" \
                    else (m.points[0][0], m.points[-1][0])
                self.ESSAI[m.entree] = haut if m.sorte == "visible" else bas + 0.6 * (haut - bas)

    def etat(self, v, connecte):
        ops = {el: [] for el in self.mobiles}
        caches = set()
        for m in self.mouvements:
            x = v.get(m.entree)
            if m.sorte == "visible":
                if x is None or not m.points[0] <= x <= m.points[1]:
                    caches.add(m.element)
            elif m.sorte == "rotation":
                ops[m.element].append(("rotation", angle_echelle(m.points, x)) + m.pivot)
            else:
                dx = angle_echelle(tuple((p[0], p[1]) for p in m.points), x)
                dy = angle_echelle(tuple((p[0], p[2]) for p in m.points), x)
                ops[m.element].append(("translation", dx, dy))
        return {"modele": self, "mobiles": [(el, ops[el]) for el in self.mobiles
                                             if el not in caches]}


MODELES = {m.dessin: m for m in (Horizon, Anemometre, Hsi, Rmi, Radioaltimetre, Cadran, Colonnes,
                                 Svg)}


# ---------------------------------------------------------------- un cadran posé
@dataclass
class Pose:
    """Un cadran du catalogue posé sur une planche : où (mm), et ce qu'il lit."""
    nom: str                      # nom dans la planche
    cadran: str                   # nom au catalogue
    modele: Modele
    x: float
    y: float
    largeur: float
    hauteur: float
    refs: dict                    # entrée → (dataref, échelle) ou None (non branchée)
    affiche: dict = field(default_factory=dict)    # entrée → valeur lissée

    def datarefs(self):
        return [r[0] for r in self.refs.values() if r]

    def valeurs(self, brut, dt, essai=False):
        """Les entrées à l'instant présent : cible reçue (ou d'essai), lissée s'il le faut."""
        if essai:
            cibles = dict(self.modele.essai())
        else:
            cibles = {e: None if r is None or brut.get(r[0]) is None else brut[r[0]] * r[1]
                      for e, r in self.refs.items()}
        out = {e: cibles.get(e) for e in self.modele.entrees()}
        for e, entree in self.modele.entrees().items():
            if entree.lisse:
                self.affiche[e] = out[e] = lisser(self.affiche.get(e), out[e], dt, entree.angle)
        return out

    def etat(self, brut, dt, connecte, essai=False):
        return self.modele.etat(self.valeurs(brut, dt, essai), connecte)


# ---------------------------------------------------------------- catalogue
def load_base(folder=CADRANS_DIR):
    """Cadrans fournis : {nom: (entrée, fichier)}, de tous les .yaml du dossier."""
    out = {}
    folder = Path(folder)
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.yaml")):
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        for nom, entree in (data.get("cadrans") or {}).items():
            if nom in out:
                raise CadranError(f"cadrans/{path.name} : cadran « {nom} » déjà dans"
                                  f" {out[nom][1]}")
            out[str(nom)] = (entree, f"cadrans/{path.name}")
    return out


class Catalogue:
    def __init__(self):
        self.cadrans = {}             # nom → entrée du YAML
        self.modeles = {}             # nom → Modele (réglages du catalogue)
        self.origine = {}             # nom → fichier
        self.dossiers = {}            # nom → dossier de ses fichiers (SVG)

    @classmethod
    def fourni(cls, folder=CADRANS_DIR):
        c = cls()
        for nom, (entree, ou) in load_base(folder).items():
            c.extend({nom: entree}, ou, folder)
        return c

    def extend(self, cadrans, where, dossier=None):
        for nom, entree in cadrans.items():
            ou = f"{where} : cadran « {nom} »"
            modele = self._modele(entree, {}, ou, dossier)
            entrees = entree.get("entrees") or {}
            if not isinstance(entrees, dict):
                raise CadranError(f"{ou} : entrees: {{nom: fonction}} attendu")
            inconnues = set(entrees) - set(modele.entrees())
            manque = [e for e in modele.entrees() if e not in entrees]
            if inconnues or manque:
                raise CadranError(
                    f"{ou} : entrées" + (f" inconnues {sorted(inconnues)}" if inconnues else "")
                    + (" ;" if inconnues and manque else "")
                    + (f" manquantes {manque}" if manque else "")
                    + f" (le dessin « {entree['dessin']} » lit : {', '.join(modele.entrees())} ;"
                    " null pour une entrée non branchée)")
            self.cadrans[str(nom)] = dict(entree)
            self.modeles[str(nom)] = modele
            self.origine[str(nom)] = where
            self.dossiers[str(nom)] = dossier

    @staticmethod
    def _modele(entree, surcharge, ou, dossier=None):
        if not isinstance(entree, dict):
            raise CadranError(f"{ou} : il faut des champs (dessin, entrees…)")
        dessin = entree.get("dessin")
        if dessin not in MODELES:
            raise CadranError(f"{ou} : dessin {dessin!r} inconnu (connus : {', '.join(MODELES)})")
        cls = MODELES[dessin]
        inconnus = set(entree) - CHAMPS - set(cls.REGLAGES)
        if inconnus:
            raise CadranError(f"{ou} : champs inconnus {sorted(inconnus)} (connus :"
                              f" {', '.join(sorted(CHAMPS | set(cls.REGLAGES)))})")
        reglages = {k: v for k, v in entree.items() if k in cls.REGLAGES}
        reglages.update(surcharge)
        modele = cls(reglages, ou, None if cls.PROPRE else entree.get("taille"), dossier)
        essai = entree.get("essai") or {}
        if not isinstance(essai, dict) or set(essai) - set(modele.entrees()):
            raise CadranError(f"{ou} : essai: {{entrée: valeur}}, entrées parmi"
                              f" {', '.join(modele.entrees())}")
        modele._essai.update(essai)
        return modele

    def entree(self, nom, ou):
        if nom not in self.cadrans:
            proches = difflib.get_close_matches(str(nom), self.cadrans, n=3)
            aide = f" (vouliez-vous {', '.join(proches)} ?)" if proches else ""
            raise CadranError(f"{ou} : cadran « {nom} » absent du catalogue{aide}")
        return self.cadrans[nom]

    def poser(self, nom, spec, dictionary, ou):
        """Un cadran de la planche : {cadran:, position: [x, y], taille:, entrees:, et les
        réglages du modèle à changer} → Pose, entrées résolues en datarefs."""
        if not isinstance(spec, dict) or "cadran" not in spec:
            raise CadranError(f"{ou} : {{cadran: <nom au catalogue>, position: [x, y]}} attendu")
        entree = self.entree(spec["cadran"], ou)
        cls = MODELES[entree["dessin"]]
        inconnus = set(spec) - CHAMPS_POSE - set(cls.REGLAGES)
        if inconnus:
            raise CadranError(f"{ou} : champs inconnus {sorted(inconnus)} (connus :"
                              f" {', '.join(sorted(CHAMPS_POSE | set(cls.REGLAGES)))})")
        surcharge = {k: v for k, v in spec.items() if k in cls.REGLAGES}
        modele = self._modele(entree, surcharge, ou, self.dossiers.get(spec["cadran"])) \
            if surcharge else self.modeles[spec["cadran"]]
        branchements = dict(entree.get("entrees") or {})
        autres = spec.get("entrees") or {}
        if not isinstance(autres, dict) or set(autres) - set(modele.entrees()):
            raise CadranError(f"{ou} : entrees: {{entrée: fonction}}, entrées parmi"
                              f" {', '.join(modele.entrees())}")
        branchements.update(autres)
        refs = {e: self._brancher(branchements.get(e), dictionary, f"{ou}.entrees.{e}")
                for e in modele.entrees()}
        x, y = _nombres(spec.get("position"), 2, ou, "position: [x, y] en mm (coin haut gauche)")
        if "taille" in spec:
            largeur, hauteur = _taille(spec["taille"], ou)
        elif "taille" in entree and cls.PROPRE:
            largeur, hauteur = _taille(entree["taille"], ou)
        else:
            largeur, hauteur = modele.taille
        return Pose(str(nom), str(spec["cadran"]), modele, x, y, largeur, hauteur, refs)

    @staticmethod
    def _brancher(nom, dictionary, ou):
        """Fonction du dictionnaire ou dataref → (dataref, échelle) ; None : non branchée."""
        if nom is None:
            return None
        if not isinstance(nom, str):
            raise CadranError(f"{ou} : fonction du dictionnaire ou dataref attendu, pas {nom!r}")
        if not is_logical(nom):
            return (nom, 1.0)
        if dictionary is None:
            raise CadranError(f"{ou} : « {nom} » : pas de dictionnaire (section sim: absente)")
        return (dictionary.field(nom, "dataref", ou),
                float(dictionary.functions[nom].get("echelle", 1.0)))

    # ------------------------------------------------------------ consultation
    def describe(self, filtre=""):
        """Lignes lisibles, un cadran par bloc, triés par nom."""
        voulu = filtre.casefold()
        lignes = []
        for nom in sorted(self.cadrans):
            entree, modele = self.cadrans[nom], self.modeles[nom]
            if voulu and voulu not in nom.casefold() \
                    and voulu not in str(entree.get("description", "")).casefold():
                continue
            w, h = modele.taille
            lignes.append(f"{nom}  ({entree['dessin']}, {w:g} × {h:g} mm)")
            lignes.append(f"    {entree.get('description') or modele.resume}")
            for champ, titre in (("avion", "inspiré de"), ("auteur", "auteur")):
                if entree.get(champ):
                    lignes.append(f"    {titre:<14} {entree[champ]}")
            for e, f in (entree.get("entrees") or {}).items():
                lignes.append(f"    entrée {e:<18} {f if f is not None else '(non branchée)'}")
            lignes.append(f"    source         {self.origine.get(nom, '')}"
                          + (f" ; vérifié {entree['verifie']}" if entree.get("verifie") else ""))
        return lignes


def nom_fichier(nom):
    """Nom de cadran → nom de fichier d'image (« bae146.frein » → « bae146-frein »)."""
    return nom.replace(".", "-").replace(os.sep, "-")
