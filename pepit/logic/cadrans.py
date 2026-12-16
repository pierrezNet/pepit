"""Cadrans : les instruments que Pepit dessine sur un écran, décrits un par un dans un
catalogue, puis assemblés en planche de bord (logic/planche.py).

Comme le dictionnaire des fonctions, le catalogue a deux niveaux :
- base : config/cadrans/*.yaml, fourni avec le programme ;
- avion : section « cadrans: » d'un fichier du dossier de l'avion, qui ajoute des
  cadrans ou en remplace.

Une entrée décrit un instrument seul, indépendant de toute planche :

    exemple.frein:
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

from .. import langues
from ..chemins import FOURNI
from ..langues import N_, tr
from .atmosphere import mach_to_cas
from .dictionary import is_logical

CADRANS_DIR = FOURNI / "cadrans"            # fourni avec le programme
LISSAGE = 0.06                               # s : constante de temps des aiguilles
COULEURS = ("blanc", "jaune", "orange", "rouge", "vert")
CHAMPS = {"description", "avion", "auteur", "verifie", "dessin", "taille", "entrees", "essai"}
CHAMPS_POSE = {"cadran", "position", "taille", "entrees", "essai"}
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


def dans_le_tour(v, depuis):
    """Un angle ramené dans le tour qui commence à `depuis` : [depuis, depuis + 360[.
    Le lissage d'un angle donne 0..360 ; une échelle de -180 à 180 (roulis) attend −43,
    pas 317."""
    return None if v is None else depuis + (v - depuis) % 360.0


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


def radioaltimetre(ft, maximum, pas=1):
    """Fenêtre du radioaltimètre : vide au-dessus de `maximum` (comme l'instrument) ;
    la hauteur tronquée au `pas` (146 : les centaines de pieds seulement)."""
    if ft is None or ft > maximum:
        return ""
    return f"{math.floor(max(0.0, ft) / pas) * pas:.0f}"


def libelle(v):
    """Chiffre d'une graduation : 2.0 → « 2 », 0.5 → « 0.5 »."""
    return f"{v:g}"


# ---------------------------------------------------------------- vérification du YAML
def _taille(v, ou):
    try:
        w, h = (float(x) for x in v)
    except (TypeError, ValueError):
        raise CadranError(tr("{ou} : taille: [largeur, hauteur] en mm").format(ou=ou)) from None
    if w <= 0 or h <= 0:
        raise CadranError(tr("{ou} : taille: [largeur, hauteur] en mm, positives").format(ou=ou))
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
        raise CadranError(tr("{ou} : [[valeur, angle], …], au moins deux points, valeurs"
                             " croissantes").format(ou=ou))
    return points


def _dict(v, ou, cles=None, quoi=None):
    if not isinstance(v, dict) or not v:
        raise CadranError(tr("{ou} : {quoi} attendu").format(
            ou=ou, quoi=tr("un tableau") if quoi is None else quoi))
    if cles is not None:
        inconnues = set(v) - set(cles)
        if inconnues:
            raise CadranError(tr("{ou} : champs inconnus {inconnus} (connus : {connus})").format(
                ou=ou, inconnus=sorted(inconnues), connus=", ".join(sorted(cles))))
    return v


def _couleur(v, ou):
    if v not in COULEURS:
        raise CadranError(tr("{ou} : couleur {couleur} inconnue (connues : {connues})").format(
            ou=ou, couleur=repr(v), connues=", ".join(COULEURS)))
    return v


def _chiffres(spec, ou):
    """Chiffres d'une échelle : liste de valeurs ([60, 80]) ou {valeur: texte}."""
    if spec is None:
        return None
    if isinstance(spec, dict):
        try:
            return [(float(v), str(t)) for v, t in spec.items()]
        except (TypeError, ValueError):
            raise CadranError(tr("{ou} : chiffres: {{valeur: texte}}").format(ou=ou)) from None
    try:
        return [(float(v), libelle(float(v))) for v in spec]
    except (TypeError, ValueError):
        raise CadranError(tr("{ou} : chiffres: [valeur, …] ou {{valeur: texte}}").format(
            ou=ou)) from None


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
    NUIT = False                  # le modèle s'assombrit et s'éclaire lui-même la nuit
    PROPRE = True                 # le dessin a sa taille : « taille » du YAML l'agrandit
    ENTREES = {}
    REGLAGES = {}
    ESSAI = {}

    def __init__(self, reglages, ou, taille=None, dossier=None):
        self.ou = ou
        self.dossier = Path(dossier) if dossier is not None else CADRANS_DIR
        inconnus = set(reglages) - set(self.REGLAGES)
        if inconnus:
            connus = ", ".join(sorted(self.REGLAGES)) or tr("aucun")
            raise CadranError(tr("{ou} : réglages inconnus {inconnus} pour le dessin"
                                 " « {dessin} » (connus : {connus})").format(
                ou=ou, inconnus=sorted(inconnus), dessin=self.dessin, connus=connus))
        manque = [k for k, v in self.REGLAGES.items() if v is REQUIS and k not in reglages]
        if manque:
            raise CadranError(tr("{ou} : le dessin « {dessin} » demande {reglages}").format(
                ou=ou, dessin=self.dessin, reglages=", ".join(manque)))
        self.r = {**self.REGLAGES, **reglages}
        self.taille = self.TAILLE
        if not self.PROPRE:
            if taille is None:
                raise CadranError(tr("{ou} : taille: [largeur, hauteur] en mm (dessin"
                                     " « {dessin} »)").format(ou=ou, dessin=self.dessin))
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
    resume = N_("horizon artificiel : assiette, inclinaison, directeur de vol, glide, localizer,"
                " bille")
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
    resume = N_("anémomètre à deux échelles (extérieure, intérieure), anneau Mach, index de"
                " consigne")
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
                                    tr("graduations: [petite, grande]"))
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
                                  tr("secteur: [de, à] en degrés")))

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
    resume = N_("HSI : rose, flèche de route et barre d'écart, TO/FROM, index de cap, glide,"
                " MILES, GND SPEED")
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
    resume = N_("RMI : rose tournante, aiguilles simple et double, compteurs DME-1 et DME-2")
    TAILLE = (83.0, 100.0)
    ENTREES = {"cap": A, "aiguille1": A, "aiguille2": A, "dme1": B, "dme1_recu": B,
               "dme2": B, "dme2_recu": B}
    REGLAGES = {"libelles": ["NAV", "NAV"]}
    ESSAI = {"cap": 45.0, "aiguille1": 30.0, "aiguille2": -60.0, "dme1": 12.4, "dme1_recu": 1,
             "dme2": 33.0, "dme2_recu": 1}

    def preparer(self):
        libelles = self.r["libelles"]
        if not isinstance(libelles, list) or len(libelles) != 2:
            raise CadranError(tr("{ou} : libelles: [aiguille simple, aiguille double]").format(
                ou=self.ou))
        self.libelles = tuple(str(x) for x in libelles)

    def etat(self, v, connecte):
        return {"cap": v["cap"] or 0.0, "aiguilles": (v["aiguille1"], v["aiguille2"]),
                "dme": (compteur_dme(v["dme1"], bool(v["dme1_recu"])),
                        compteur_dme(v["dme2"], bool(v["dme2_recu"]))),
                "sources": self.libelles}


class Radioaltimetre(Modele):
    dessin = "radioaltimetre"
    resume = N_("radioaltimètre à chiffres : hauteur, DH affichée, voyant DH")
    TAILLE = (51.0, 24.0)
    ENTREES = {"hauteur": B, "dh": B, "allume": B}
    REGLAGES = {"maximum": 2500, "pas": 1}
    ESSAI = {"hauteur": 850.0, "dh": 200.0, "allume": 1}

    def etat(self, v, connecte):
        h, dh = v["hauteur"], v["dh"]
        allume = connecte and v.get("allume") != 0    # « allume » non branché : allumé
        return {"hauteur": radioaltimetre(h, float(self.r["maximum"]), float(self.r["pas"]))
                if allume else "",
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
    resume = N_("cadran rond générique : échelles, aiguilles et inscriptions décrites dans le"
                " YAML")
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
                                        tr("graduations: [petite, grande]"))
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
            spec = _dict(spec, o, ("echelle", "couleur"), tr("une échelle"))
            if spec.get("echelle") not in self.echelles:
                raise CadranError(tr("{ou} : échelle {echelle} inconnue (connues : {connues})")
                                  .format(ou=o, echelle=repr(spec.get('echelle')),
                                          connues=", ".join(self.echelles)))
            self.aiguilles[str(entree)] = (spec["echelle"], _couleur(spec.get("couleur", "blanc"), o))
        self.textes = []
        for i, t in enumerate(self.r["textes"] or []):
            o = f"{ou}.textes[{i}]"
            t = _dict(t, o, ("texte", "position", "taille", "couleur", "gras"), "{texte:, position:}")
            x, y = _nombres(t.get("position"), 2, o, tr("position: [x, y], de -1 à 1"))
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
    resume = N_("échelles verticales à index (une par entrée), décrites dans le YAML")
    PROPRE = False
    REGLAGES = {"echelle": REQUIS, "colonnes": REQUIS, "titre": ""}

    def preparer(self):
        ou = self.ou
        spec = _dict(self.r["echelle"], f"{ou}.echelle", ("de", "a", "graduations", "chiffres"))
        self.de, self.a = float(spec.get("de", 0)), float(spec.get("a", 1))
        if self.a <= self.de:
            raise CadranError(tr("{ou}.echelle : « a » doit dépasser « de »").format(ou=ou))
        petit, grand = _nombres(spec.get("graduations"), 2, f"{ou}.echelle.graduations",
                                tr("graduations: [petite, grande]"))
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


@dataclass(frozen=True)
class Legende:
    """Un voyant, ou une moitié de voyant partagé : sa légende et l'entrée qui l'allume."""
    lignes: tuple
    couleur: tuple                # rvb allumé
    barres: int
    fleche: bool
    entree: str


class Voyants(Modele):
    """Un bloc de voyants d'annonce, dessinés comme ceux du panneau d'annonces ; chacun
    s'allume selon son entrée (0 éteint, 1 plein feu). Un voyant peut être partagé en
    deux moitiés, chacune avec sa légende et son entrée :

        colonnes: 5
        pas: [11, 11]                 # mm d'un voyant au suivant (largeur, hauteur)
        entourage: 0.7                # facultatif : cadre métallique autour de chaque voyant (mm)
        voyants:                      # rangée par rangée, de gauche à droite
          - {texte: "AIR BRK", couleur: blanc, barres: 2, entree: aerofreins}
          - haut: {texte: ATT, couleur: ambre, barres: 2, entree: att}
            bas: {texte: HDG, couleur: ambre, barres: 2, entree: hdg}
          - ~                         # case sans voyant
    """
    dessin = "voyants"
    NUIT = True                   # un voyant allumé brille autant la nuit
    resume = N_("voyants d'annonce, entiers ou partagés en deux, comme le panneau d'annonces")
    REGLAGES = {"colonnes": REQUIS, "pas": [11.0, 11.0], "entourage": 0.0, "voyants": REQUIS}
    CADRE = 2.0                   # mm de boîtier autour des voyants
    JOINT = (1.5, 1.3)            # mm entre deux faces (comme le panneau d'annonces)
    SEUIL = 0.05                  # en dessous : éteint

    def preparer(self):
        from .annunciator_panel import COULEURS
        ou = self.ou
        colonnes = self.r["colonnes"]
        if not isinstance(colonnes, int) or isinstance(colonnes, bool) or colonnes < 1:
            raise CadranError(tr("{ou} : colonnes: <nombre de voyants par rangée>").format(ou=ou))
        pas = _nombres(self.r["pas"], 2, f"{ou}.pas", tr("pas: [largeur, hauteur] en mm"))
        voyants = self.r["voyants"]
        if not isinstance(voyants, list) or not voyants:
            raise CadranError(f"{ou} : voyants: [{{texte:, couleur:, entree:}}, …]")

        def legende(spec, o):
            spec = _dict(spec, o, ("texte", "couleur", "barres", "fleche", "entree"),
                         "{texte:, couleur:, entree:}")
            texte, entree = str(spec.get("texte") or "").strip(), spec.get("entree")
            if not texte or not isinstance(entree, str) or not entree:
                raise CadranError(tr("{ou} : texte: et entree: (le nom de la valeur qui"
                                     " l'allume, voir entrees:)").format(ou=o))
            couleur = str(spec.get("couleur", "blanc"))
            if couleur not in COULEURS:
                raise CadranError(tr("{ou} : couleur {couleur} inconnue ({connues})").format(
                    ou=o, couleur=repr(couleur), connues=", ".join(COULEURS)))
            barres = spec.get("barres", 0)
            if barres not in (0, 1, 2):
                raise CadranError(tr("{ou} : barres: 0, 1 (à gauche) ou 2").format(ou=o))
            return Legende(tuple(l.strip() for l in texte.split("|")), COULEURS[couleur],
                           barres, bool(spec.get("fleche", False)), entree)

        self.cases = []
        for n, spec in enumerate(voyants):
            o = f"{ou}.voyants[{n}]"
            if spec is None:
                self.cases.append(None)
            elif isinstance(spec, dict) and ("haut" in spec or "bas" in spec):
                _dict(spec, o, ("haut", "bas"), "{haut: {…}, bas: {…}}")
                self.cases.append(tuple(legende(spec[m], f"{o}.{m}") if spec.get(m) else None
                                        for m in ("haut", "bas")))
            else:
                self.cases.append((legende(spec, o),))
        rangees = -(-len(self.cases) // colonnes)
        self.colonnes, self.pas = colonnes, pas
        self.taille = (colonnes * pas[0] + 2 * self.CADRE, rangees * pas[1] + 2 * self.CADRE)
        e = _nombres([self.r["entourage"] or 0], 1, f"{ou}.entourage",
                     tr("entourage: <épaisseur du cadre en mm>"))[0]
        self.face = (pas[0] - self.JOINT[0] - 2 * e, pas[1] - self.JOINT[1] - 2 * e)
        if e < 0 or min(self.face) < 3:
            raise CadranError(tr("{ou} : entourage: trop épais pour un pas de {largeur} ×"
                                 " {hauteur} mm").format(ou=ou, largeur=pas[0], hauteur=pas[1]))
        self.entourage = e
        noms = [l.entree for c in self.cases if c for l in c if l]
        self.ENTREES = {e: B for e in noms}
        self.ESSAI = {e: 1.0 for e in noms}

    def position(self, n):
        """Coin haut gauche (mm) de la face du voyant n, dans le cadran."""
        rangee, colonne = divmod(n, self.colonnes)
        return (self.CADRE + colonne * self.pas[0] + self.JOINT[0] / 2 + self.entourage,
                self.CADRE + rangee * self.pas[1] + self.JOINT[1] / 2 + self.entourage)

    def etat(self, v, connecte):
        def lumiere(e):
            x = v.get(e) if connecte else None
            return 0.0 if x is None or x < self.SEUIL else min(1.0, float(x))
        return {"face": self.face, "entourage": self.entourage,
                "cases": [(self.position(n), None if c is None else
                           [None if l is None else (l, lumiere(l.entree)) for l in c])
                          for n, c in enumerate(self.cases)]}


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

    ids = set(ids) - {None}               # un élément sans id n'est jamais retiré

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


CONTENEURS = {"svg", "g", "a", "switch"}     # on descend dedans ; le reste est une « feuille »


def svg_copier(racine, garder):
    """Copie de l'arbre réduite aux feuilles (formes, textes) que `garder(feuille)` accepte,
    avec les groupes qui les contiennent et les définitions ; None si rien n'est gardé."""
    def copier(el):
        neuf = ET.Element(el.tag, el.attrib)
        neuf.text, neuf.tail = el.text, el.tail
        garde = False
        for enfant in el:
            t = _local(enfant.tag)
            if t in GARDES:
                neuf.append(copy.deepcopy(enfant))
            elif t in CONTENEURS:
                sous = copier(enfant)
                if sous is not None:
                    neuf.append(sous)
                    garde = True
            elif garder(enfant):
                neuf.append(copy.deepcopy(enfant))
                garde = True
        return neuf if garde else None
    return copier(racine)


def _montrer(racine, ident):
    """Rend visible l'élément `ident` et les groupes qui le contiennent (un calque masqué
    dans Inkscape, « display:none ») : c'est Pepit qui décide quand il apparaît."""
    parents = {enfant: el for el in racine.iter() for enfant in el}
    n = next((el for el in racine.iter() if el.get("id") == ident), None)
    while n is not None:
        if n.get("display") == "none":
            del n.attrib["display"]
        style = n.get("style")
        if style and re.search(r"display\s*:\s*none", style):
            n.set("style", re.sub(r"display\s*:\s*none\s*;?", "", style).strip())
        n = parents.get(n)


@dataclass(frozen=True)
class Mouvement:
    element: str
    entree: str
    sorte: str                    # rotation, translation, visible, texte
    points: tuple                 # rotation : ((v, angle)) ; translation : ((v, dx, dy)) ;
    pivot: tuple = (0.0, 0.0)     # visible : (de, a), ou None : visible si pas de valeur ;
                                  # texte : (chiffres avant la virgule, après), ou
                                  # ((valeur, mot), …) pour des mots
    repos: float = None           # valeur prise quand l'entrée n'en a pas (X-Plane absent)
    chiffre: int = None           # texte : un seul chiffre (1 : le premier à gauche)


def format_texte(spec, ou):
    """« 0.0 » → (1, 1) : un 0 par chiffre, au moins tant avant la virgule (complété par
    des 0), exactement tant après. {0: VOR, 1: ADF} → ((0, "VOR"), (1, "ADF")) : un mot
    selon la valeur."""
    if isinstance(spec, dict) and spec:
        try:
            mots = tuple(sorted((float(v), str(t)) for v, t in spec.items()))
        except (TypeError, ValueError):
            mots = ()
        if mots:
            return mots
        raise CadranError(tr("{ou} : texte: {{valeur: mot, …}}, par exemple {{0: VOR, 1: ADF}}")
                          .format(ou=ou))
    m = re.fullmatch(r"(0+)(?:\.(0+))?", str(spec)) if isinstance(spec, str) else None
    if not m:
        raise CadranError(tr('{ou} : texte: "0.0", un 0 par chiffre ("000" → 007, "0.0" → 12.4,'
                             ' "0" → 245)').format(ou=ou))
    return len(m.group(1)), len(m.group(2) or "")


def ecrire_texte(x, chiffres, chiffre=None):
    """La valeur `x` écrite selon `chiffres` (format_texte) ; vide sans valeur. Des mots :
    celui de la plus grande valeur atteinte (le premier en dessous). `chiffre` : seulement
    ce chiffre-là (1 : le premier), comme le tambour d'un compteur ; un compteur qui
    déborde ne garde que ses derniers chiffres."""
    if x is None:
        return ""
    if isinstance(chiffres[0], tuple):
        return next((t for v, t in reversed(chiffres) if x >= v), chiffres[0][1])
    entier, decimales = chiffres
    s = f"{x:0{entier + (decimales + 1 if decimales else 0)}.{decimales}f}"
    if chiffre is None:
        return s
    n = entier + decimales
    return "".join(c for c in s if c.isdigit())[-n:].zfill(n)[chiffre - 1]


def _remplacer_texte(el, s):
    """Met `s` dans le premier texte de `el` (un <text>, ou son <tspan> comme Inkscape les
    écrit) et vide les autres lignes."""
    lignes = [n for n in el.iter() if _local(n.tag) in ("text", "tspan")]
    pleines = [n for n in lignes if (n.text or "").strip()] or lignes
    for n in lignes:
        if n is not pleines[0]:
            n.text = ""
    pleines[0].text = s


class Svg(Modele):
    """Cadran dessiné dans un logiciel de dessin (Inkscape…) et enregistré en SVG ; Pepit
    fait bouger les éléments nommés (id) selon les entrées :

        svg: svg/frein.svg            # relatif au dossier du catalogue (ou de l'avion)
        mouvements:                   # dans l'ordre où ils s'appliquent à l'élément
          - {element: aiguille_g, entree: gauche, rotation: [[0, 0], [4000, 110]], pivot: [26, 26]}
          - {element: ciel, entree: assiette, translation: [[-20, [0, -15]], [20, [0, 15]]],
             repos: 0}                # sans valeur (X-Plane absent) : comme à 0
          - {element: drapeau, entree: panne, visible: [1, 1]}
          - {element: drapeau_att, entree: assiette, visible: absent}   # sans valeur seulement
          - {element: drapeau_nav, entree: signal, visible: [0, 0], repos: 0}
          - {element: distance, entree: dme, texte: "0.0"}   # un <text> : 12.4
        fenetres: {ciel: [63.5, 63.5, 40]}  # facultatif : ce qui bouge ne se voit que dans ce
                                      # cercle [x, y, rayon] ou rectangle [x, y, largeur, hauteur]
        eclaires: [graduations, textes, aiguilles]   # facultatif : ce que la lampe éclaire
        ombre: [ciel]                 # facultatif : ce que les projecteurs du poste n'atteignent
                                      # pas (le fond de l'instrument, derrière la vitre) ;
                                      # {ciel: 0.2} : 20 % d'ombre, il en reçoit 80 %
        dessus: verre                 # facultatif : calque remonté par-dessus tout le reste

    Angles en degrés, sens horaire, par rapport au dessin ; pivot et déplacements en mm
    dans le document. Le reste du dessin est fixe. Tout se superpose dans l'ordre du
    document (le premier élément est dessous), comme dans Inkscape. Ce module lit le
    fichier et le découpe en calques (XML) ; panel/cadrans.py les dessine."""
    dessin = "svg"
    NUIT = True
    resume = N_("dessin SVG (Inkscape…) : le fond est fixe, les éléments nommés tournent,"
                " glissent ou s'allument")
    REGLAGES = {"svg": REQUIS, "mouvements": REQUIS, "dessus": None, "eclaires": [],
                "ombre": [], "fenetres": {}}

    def preparer(self):
        ou = self.ou
        chemin = Path(str(self.r["svg"]))
        if not chemin.is_absolute():
            chemin = self.dossier / chemin
        if not chemin.is_file():
            raise CadranError(tr("{ou} : fichier SVG introuvable : {chemin}").format(
                ou=ou, chemin=chemin))
        try:
            racine = ET.parse(chemin).getroot()
        except ET.ParseError as e:
            raise CadranError(tr("{ou} : {fichier} n'est pas un SVG lisible ({erreur})").format(
                ou=ou, fichier=chemin.name, erreur=e)) from None
        if _local(racine.tag) != "svg":
            raise CadranError(tr("{ou} : {fichier} n'est pas un fichier SVG").format(
                ou=ou, fichier=chemin.name))
        boite = [float(x) for x in (racine.get("viewBox") or "").replace(",", " ").split()]
        largeur, hauteur = longueur_mm(racine.get("width")), longueur_mm(racine.get("height"))
        if len(boite) != 4:
            if largeur is None or hauteur is None:
                raise CadranError(tr("{ou} : {fichier} : ni viewBox ni largeur et hauteur")
                                  .format(ou=ou, fichier=chemin.name))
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
            raise CadranError(tr("{ou} : dessus: aucun élément d'id « {id} » dans {fichier}")
                              .format(ou=ou, id=dessus, fichier=chemin.name))
        self.mouvements = []
        if not isinstance(self.r["mouvements"], list) or not self.r["mouvements"]:
            raise CadranError(f"{ou} : mouvements: [{{element:, entree:, rotation: …}}, …]")
        cycliques = set()
        for i, m in enumerate(self.r["mouvements"]):
            o = f"{ou}.mouvements[{i}]"
            m = _dict(m, o, ("element", "entree", "rotation", "pivot", "translation", "visible",
                             "texte", "chiffre", "cyclique", "repos"),
                      "{element:, entree:, rotation: …}")
            element, entree = m.get("element"), m.get("entree")
            if element not in ids:
                proches = difflib.get_close_matches(str(element), sorted(ids), n=3)
                raise CadranError(
                    tr("{ou} : aucun élément d'id « {id} » dans {fichier} (vouliez-vous"
                       " {proches} ?)").format(ou=o, id=element, fichier=chemin.name,
                                               proches=", ".join(proches)) if proches else
                    tr("{ou} : aucun élément d'id « {id} » dans {fichier}").format(
                        ou=o, id=element, fichier=chemin.name))
            if element == dessus:
                raise CadranError(tr("{ou} : « {id} » est le calque du dessus, il ne bouge pas")
                                  .format(ou=o, id=element))
            if not isinstance(entree, str) or not entree:
                raise CadranError(tr("{ou} : entree: <nom>, le nom de la valeur lue (voir"
                                     " entrees:)").format(ou=o))
            sortes = [k for k in ("rotation", "translation", "visible", "texte") if k in m]
            if len(sortes) != 1:
                raise CadranError(tr("{ou} : un seul de rotation, translation, visible, texte")
                                  .format(ou=o))
            sorte = sortes[0]
            if sorte == "rotation":
                points = _points(m["rotation"], f"{o}.rotation")
                pivot = _nombres(m.get("pivot", (largeur / 2, hauteur / 2)), 2, f"{o}.pivot",
                                 tr("pivot: [x, y] en mm dans le document"))
            elif sorte == "translation":
                try:
                    points = tuple((float(v), float(d[0]), float(d[1])) for v, d in m["translation"])
                except (TypeError, ValueError, IndexError):
                    points = ()
                if len(points) < 2 or any(p[0] >= q[0] for p, q in zip(points, points[1:])):
                    raise CadranError(tr("{ou}.translation : [[valeur, [dx, dy]], …] en mm, au"
                                         " moins deux points, valeurs croissantes").format(ou=o))
                pivot = (0.0, 0.0)
            elif sorte == "texte":
                points, pivot = format_texte(m["texte"], f"{o}.texte"), (0.0, 0.0)
                el = next(e for e in racine.iter() if e.get("id") == element)
                if not any(_local(n.tag) == "text" for n in el.iter()):
                    raise CadranError(tr("{ou} : texte: « {id} » ne contient pas de texte"
                                         " (outil Texte d'Inkscape)").format(ou=o, id=element))
            elif m["visible"] == "absent":
                points, pivot = None, (0.0, 0.0)
            else:
                points = _nombres(m["visible"], 2, f"{o}.visible",
                                  tr("visible: [de, à] ou absent"))
                pivot = (0.0, 0.0)
            chiffre = m.get("chiffre")
            if chiffre is not None:
                n = sum(points) if sorte == "texte" and not isinstance(points[0], tuple) else 0
                if not isinstance(chiffre, int) or isinstance(chiffre, bool) \
                        or not 1 <= chiffre <= n:
                    raise CadranError(
                        tr('{ou} : chiffre: 1 à {n}, avec texte: "000.0"').format(ou=o, n=n) if n
                        else tr('{ou} : chiffre: va avec texte: "000.0"').format(ou=o))
            repos = m.get("repos")
            if repos is not None:
                if sorte == "visible" and points is None:
                    raise CadranError(tr("{ou} : repos: ne sert pas avec visible: absent")
                                      .format(ou=o))
                repos = _nombres([repos], 1, f"{o}.repos", tr("repos: <valeur sans X-Plane>"))[0]
            if m.get("cyclique"):
                cycliques.add(entree)
            self.mouvements.append(Mouvement(element, entree, sorte, points, pivot, repos,
                                             chiffre))
        self.mobiles = list(dict.fromkeys(m.element for m in self.mouvements))
        self.dessus = dessus
        self.elements = set(self.mobiles) | ({dessus} if dessus else set())
        eclaires = self.r["eclaires"] or []
        if not isinstance(eclaires, list) or not all(isinstance(e, str) for e in eclaires):
            raise CadranError(tr("{ou} : eclaires: [id, …], les éléments que la lampe éclaire")
                              .format(ou=ou))
        absents = [e for e in eclaires if e not in ids]
        if absents:
            raise CadranError(tr("{ou} : eclaires: aucun élément d'id {ids} dans {fichier}")
                              .format(ou=ou, ids=absents, fichier=chemin.name))
        ombre = self.r["ombre"] or []
        if isinstance(ombre, list):
            ombre = dict.fromkeys(ombre, 1.0)
        try:
            ombre = {str(e): float(v) for e, v in ombre.items() if isinstance(e, str)
                     and 0.0 <= float(v) <= 1.0} if isinstance(ombre, dict) else None
        except (TypeError, ValueError):
            ombre = None
        if ombre is None or len(ombre) != len(self.r["ombre"]):
            raise CadranError(tr("{ou} : ombre: [id, …] (dans l'ombre) ou {{id: part d'ombre de 0"
                                 " à 1}}, ce que les projecteurs n'atteignent pas").format(ou=ou))
        absents = [e for e in ombre if e not in ids]
        if absents:
            raise CadranError(tr("{ou} : ombre: aucun élément d'id {ids} dans {fichier}")
                              .format(ou=ou, ids=absents, fichier=chemin.name))
        self.fenetres = {}
        fenetres = self.r["fenetres"] or {}
        if not isinstance(fenetres, dict):
            raise CadranError(tr("{ou} : fenetres: {{element: [x, y, rayon]}}").format(ou=ou))
        for el, forme in fenetres.items():
            if el not in self.mobiles:
                raise CadranError(tr("{ou} : fenetres: « {id} » n'est pas un élément qui bouge"
                                     " (connus : {connus})").format(
                    ou=ou, id=el, connus=", ".join(self.mobiles)))
            n = len(forme) if isinstance(forme, list) else 0
            self.fenetres[el] = _nombres(forme, 4 if n == 4 else 3, f"{ou}.fenetres.{el}",
                                         tr("[x, y, rayon] ou [x, y, largeur, hauteur] en mm"))
        # calques, dans l'ordre du document (le premier dessous) : les morceaux fixes
        # (« #0 », « #1 »…) entre les éléments qui bougent ; le dessus en dernier
        self.ordre, self.calques, self.lueurs = [], {}, {}
        self.textes = {m.element: None for m in self.mouvements if m.sorte == "texte"}
        morceau = {}                                # feuille fixe → n° de son morceau
        eclaire = set()                             # feuilles fixes éclairées
        n = 0

        def parcourir(el, allume):
            nonlocal n
            for enfant in el:
                ident, t = enfant.get("id"), _local(enfant.tag)
                if ident in self.elements:
                    if ident != dessus:
                        self.ordre.append(ident)
                    n += 1
                elif t in GARDES:
                    continue
                elif t in CONTENEURS:
                    parcourir(enfant, allume or ident in eclaires)
                else:
                    if f"#{n}" not in self.ordre:
                        self.ordre.append(f"#{n}")
                    morceau[enfant] = n
                    if allume or ident in eclaires:
                        eclaire.add(enfant)
        parcourir(racine, False)
        if dessus:
            self.ordre.append(dessus)
        texte = ET.tostring
        parents = {enfant: el for el in racine.iter() for enfant in el}
        self.projetes = {}                          # calque → [(XML, part reçue)] (projecteurs)
        for nom in self.ordre:
            if nom.startswith("#"):
                i = int(nom[1:])
                self.calques[nom] = texte(svg_copier(racine, lambda f: morceau.get(f) == i))
                lueur = svg_copier(racine, lambda f: morceau.get(f) == i and f in eclaire)
                if lueur is not None:
                    self.lueurs[nom] = texte(lueur)
                self._projete(racine, nom, {f for f, j in morceau.items() if j == i},
                              parents, ombre)
            else:
                garde = svg_garder(racine, {nom})
                _montrer(garde, nom)
                self.calques[nom] = texte(garde)
                if nom in self.textes:
                    self.textes[nom] = garde
                el = next(e for e in racine.iter() if e.get("id") == nom)
                feuilles = {f for f in el.iter() if _local(f.tag) not in CONTENEURS | GARDES}
                self._projete(racine, nom, feuilles, parents, ombre)
        # ce que la lampe éclaire dans un élément qui bouge : lui en entier s'il est dans
        # la liste (ou un groupe qui le contient), sinon ses sous-groupes cités (les
        # graduations d'une boule d'horizon, pas son ciel ni son sol)
        for nom in self.ordre:
            if nom.startswith("#"):
                continue
            el = next(e for e in racine.iter() if e.get("id") == nom)
            a = el
            while a is not None and a.get("id") not in eclaires:
                a = parents.get(a)
            if a is not None:
                self.lueurs[nom] = self.calques[nom]
                continue
            dedans = set()

            def allumees(n, allume):
                for enfant in n:
                    allume_e = allume or enfant.get("id") in eclaires
                    if _local(enfant.tag) in CONTENEURS:
                        allumees(enfant, allume_e)
                    elif allume_e and _local(enfant.tag) not in GARDES:
                        dedans.add(enfant)
            allumees(el, False)
            if dedans:
                lueur = svg_copier(racine, lambda f: f in dedans)
                _montrer(lueur, nom)
                self.lueurs[nom] = texte(lueur)

        self.cycliques = cycliques
        self.ENTREES = {}
        for m in self.mouvements:
            lisse = m.sorte in ("rotation", "translation") or self.ENTREES.get(m.entree, B).lisse
            self.ENTREES[m.entree] = Entree(lisse=lisse, angle=m.entree in cycliques)
        self.ESSAI = {}
        for m in self.mouvements:
            if m.entree not in self.ESSAI:
                if m.sorte == "texte":
                    mots = isinstance(m.points[0], tuple)
                    self.ESSAI[m.entree] = m.points[-1][0] if mots else 123.4
                elif m.sorte == "visible":
                    if m.points is not None:
                        self.ESSAI[m.entree] = m.points[1]
                else:
                    bas, haut = m.points[0][0], m.points[-1][0]
                    self.ESSAI[m.entree] = bas + 0.6 * (haut - bas)

    def etat(self, v, connecte):
        ops = {el: [] for el in self.mobiles}
        caches, textes = set(), {}
        for m in self.mouvements:
            x = v.get(m.entree)
            if x is None:
                x = m.repos
            if m.sorte == "texte":
                textes[m.element] = ecrire_texte(x, m.points, m.chiffre)
                continue
            if m.sorte == "visible":
                if (x is not None) if m.points is None else \
                        (x is None or not m.points[0] <= x <= m.points[1]):
                    caches.add(m.element)
                continue
            if m.entree in self.cycliques and m.sorte in ("rotation", "translation") \
                    and x is not None and not m.points[0][0] <= x <= m.points[-1][0]:
                x = dans_le_tour(x, m.points[0][0])     # lissé en 0..360 : dans l'échelle
            if m.sorte == "rotation":
                ops[m.element].append(("rotation", angle_echelle(m.points, x)) + m.pivot)
            else:
                dx = angle_echelle(tuple((p[0], p[1]) for p in m.points), x)
                dy = angle_echelle(tuple((p[0], p[2]) for p in m.points), x)
                ops[m.element].append(("translation", dx, dy))
        return {"modele": self, "mobiles": [(el, ops[el]) for el in self.mobiles
                                             if el not in caches], "textes": textes}

    def _projete(self, racine, nom, feuilles, parents, ombre):
        """Ce que les projecteurs éclairent d'un calque : ses feuilles regroupées selon la
        part de lumière qu'elles reçoivent (1 moins l'ombre du groupe le plus proche qui en
        a une) ; le calque entier s'il n'y a qu'une part."""
        def part(f):
            while f is not None:
                if f.get("id") in ombre:
                    return 1.0 - ombre[f.get("id")]
                f = parents.get(f)
            return 1.0
        parts = {}
        for f in feuilles:
            parts.setdefault(part(f), set()).add(f)
        if len(parts) == 1:
            p = next(iter(parts))
            if p > 0:
                self.projetes[nom] = [(self.calques[nom], p)]
            return
        self.projetes[nom] = []
        for p, groupe in sorted(parts.items()):
            copie = svg_copier(racine, lambda f: f in groupe) if p > 0 else None
            if copie is not None:
                if not nom.startswith("#"):
                    _montrer(copie, nom)
                self.projetes[nom].append((ET.tostring(copie), p))
        if not self.projetes[nom]:
            del self.projetes[nom]

    def calque_texte(self, nom, s):
        """Le calque de l'élément `nom` (XML) avec `s` à la place de son texte."""
        arbre = copy.deepcopy(self.textes[nom])
        _remplacer_texte(next(e for e in arbre.iter() if e.get("id") == nom), s)
        return ET.tostring(arbre)


MODELES = {m.dessin: m for m in (Horizon, Anemometre, Hsi, Rmi, Radioaltimetre, Cadran, Colonnes,
                                 Voyants, Svg)}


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
    essai: dict = field(default_factory=dict)      # valeurs de la mire propres à la planche

    def datarefs(self):
        return [r[0] for r in self.refs.values() if r]

    def valeurs(self, brut, dt, essai=False):
        """Les entrées à l'instant présent : cible reçue (ou d'essai), lissée s'il le faut."""
        if essai:
            cibles = {**self.modele.essai(), **self.essai}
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
                raise CadranError(tr("{fichier} : cadran « {cadran} » déjà dans {autre}").format(
                    fichier=f"cadrans/{path.name}", cadran=nom, autre=out[nom][1]))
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
            ou = tr("{ou} : cadran « {cadran} »").format(ou=where, cadran=nom)
            modele = self._modele(entree, {}, ou, dossier)
            entrees = entree.get("entrees") or {}
            if not isinstance(entrees, dict):
                raise CadranError(tr("{ou} : entrees: {{nom: fonction}} attendu").format(ou=ou))
            inconnues = set(entrees) - set(modele.entrees())
            manque = [e for e in modele.entrees() if e not in entrees]
            if inconnues or manque:
                if inconnues and manque:
                    quoi = tr("entrées inconnues {inconnues} ; manquantes {manque}")
                elif inconnues:
                    quoi = tr("entrées inconnues {inconnues}")
                else:
                    quoi = tr("entrées manquantes {manque}")
                quoi = quoi.format(inconnues=sorted(inconnues), manque=manque)
                raise CadranError(tr("{ou} : {erreur} (le dessin « {dessin} » lit : {entrees} ;"
                                     " null pour une entrée non branchée)").format(
                    ou=ou, erreur=quoi, dessin=entree['dessin'],
                    entrees=", ".join(modele.entrees())))
            self.cadrans[str(nom)] = dict(entree)
            self.modeles[str(nom)] = modele
            self.origine[str(nom)] = where
            self.dossiers[str(nom)] = dossier

    @staticmethod
    def _modele(entree, surcharge, ou, dossier=None):
        if not isinstance(entree, dict):
            raise CadranError(tr("{ou} : il faut des champs (dessin, entrees…)").format(ou=ou))
        dessin = entree.get("dessin")
        if dessin not in MODELES:
            raise CadranError(tr("{ou} : dessin {dessin} inconnu (connus : {connus})").format(
                ou=ou, dessin=repr(dessin), connus=", ".join(MODELES)))
        cls = MODELES[dessin]
        inconnus = set(entree) - CHAMPS - set(cls.REGLAGES)
        if inconnus:
            raise CadranError(tr("{ou} : champs inconnus {inconnus} (connus : {connus})").format(
                ou=ou, inconnus=sorted(inconnus), connus=", ".join(sorted(CHAMPS | set(cls.REGLAGES)))))
        reglages = {k: v for k, v in entree.items() if k in cls.REGLAGES}
        reglages.update(surcharge)
        modele = cls(reglages, ou, None if cls.PROPRE else entree.get("taille"), dossier)
        essai = entree.get("essai") or {}
        if not isinstance(essai, dict) or set(essai) - set(modele.entrees()):
            raise CadranError(tr("{ou} : essai: {{entrée: valeur}}, entrées parmi {entrees}")
                              .format(ou=ou, entrees=", ".join(modele.entrees())))
        modele._essai.update(essai)
        return modele

    def entree(self, nom, ou):
        if nom not in self.cadrans:
            proches = difflib.get_close_matches(str(nom), self.cadrans, n=3)
            if proches:
                raise CadranError(tr("{ou} : cadran « {cadran} » absent du catalogue (vouliez-vous"
                                     " {proches} ?)").format(ou=ou, cadran=nom,
                                                             proches=", ".join(proches)))
            raise CadranError(tr("{ou} : cadran « {cadran} » absent du catalogue").format(
                ou=ou, cadran=nom))
        return self.cadrans[nom]

    def poser(self, nom, spec, dictionary, ou):
        """Un cadran de la planche : {cadran:, position: [x, y], taille:, entrees:, et les
        réglages du modèle à changer} → Pose, entrées résolues en datarefs."""
        if not isinstance(spec, dict) or "cadran" not in spec:
            raise CadranError(tr("{ou} : {{cadran: <nom au catalogue>, position: [x, y]}} attendu")
                              .format(ou=ou))
        entree = self.entree(spec["cadran"], ou)
        cls = MODELES[entree["dessin"]]
        inconnus = set(spec) - CHAMPS_POSE - set(cls.REGLAGES)
        if inconnus:
            raise CadranError(tr("{ou} : champs inconnus {inconnus} (connus : {connus})").format(
                ou=ou, inconnus=sorted(inconnus),
                connus=", ".join(sorted(CHAMPS_POSE | set(cls.REGLAGES)))))
        surcharge = {k: v for k, v in spec.items() if k in cls.REGLAGES}
        modele = self._modele(entree, surcharge, ou, self.dossiers.get(spec["cadran"])) \
            if surcharge else self.modeles[spec["cadran"]]
        branchements = dict(entree.get("entrees") or {})
        autres = spec.get("entrees") or {}
        if not isinstance(autres, dict) or set(autres) - set(modele.entrees()):
            raise CadranError(tr("{ou} : entrees: {{entrée: fonction}}, entrées parmi {entrees}")
                              .format(ou=ou, entrees=", ".join(modele.entrees())))
        branchements.update(autres)
        essai = spec.get("essai") or {}
        if not isinstance(essai, dict) or set(essai) - set(modele.entrees()):
            raise CadranError(tr("{ou} : essai: {{entrée: valeur}}, entrées parmi {entrees}")
                              .format(ou=ou, entrees=", ".join(modele.entrees())))
        refs = {e: self.brancher(branchements.get(e), dictionary, f"{ou}.entrees.{e}")
                for e in modele.entrees()}
        x, y = _nombres(spec.get("position"), 2, ou,
                        tr("position: [x, y] en mm (coin haut gauche)"))
        if "taille" in spec:
            largeur, hauteur = _taille(spec["taille"], ou)
        elif "taille" in entree and cls.PROPRE:
            largeur, hauteur = _taille(entree["taille"], ou)
        else:
            largeur, hauteur = modele.taille
        return Pose(str(nom), str(spec["cadran"]), modele, x, y, largeur, hauteur, refs,
                    essai=dict(essai))

    @staticmethod
    def brancher(nom, dictionary, ou):
        """Fonction du dictionnaire ou dataref → (dataref, échelle) ; None : non branchée."""
        if nom is None:
            return None
        if not isinstance(nom, str):
            raise CadranError(tr("{ou} : fonction du dictionnaire ou dataref attendu, pas {nom}")
                              .format(ou=ou, nom=repr(nom)))
        if not is_logical(nom):
            return (nom, 1.0)
        if dictionary is None:
            raise CadranError(tr("{ou} : « {nom} » : pas de dictionnaire (section sim: absente)")
                              .format(ou=ou, nom=nom))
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
            lignes.append(f"    {entree.get('description') or langues.tr(modele.resume)}")
            for champ, titre in (("avion", tr("inspiré de")), ("auteur", tr("auteur"))):
                if entree.get(champ):
                    lignes.append(f"    {titre:<14} {entree[champ]}")
            for e, f in (entree.get("entrees") or {}).items():
                lignes.append("    " + tr("entrée {entree:<18} {fonction}").format(
                    entree=e, fonction=f if f is not None else tr("(non branchée)")))
            lignes.append(f"    source         {self.origine.get(nom, '')}"
                          + (tr(" ; vérifié {date}").format(date=entree['verifie'])
                             if entree.get("verifie") else ""))
        return lignes


def nom_fichier(nom):
    """Nom de cadran → nom de fichier d'image (« bae146.frein » → « bae146-frein »)."""
    return nom.replace(".", "-").replace(os.sep, "-")
