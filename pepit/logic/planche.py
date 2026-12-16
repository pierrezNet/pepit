"""Planche de bord : des cadrans du catalogue (logic/cadrans.py) posés sur un écran du PC.

Une vue d'X-Plane coûte des images par seconde (X-Plane redessine le tableau 3D) ; ici,
X-Plane n'envoie que des valeurs et Pepit dessine les instruments lui-même, comme la page
du GNS 430 ou le panneau d'annonces. Chaque cadran est décrit une fois dans le catalogue ;
la planche dit seulement où il se pose (mm, coin haut gauche) et, au besoin, ce qu'il lit
ou un réglage qui change :

    planche:
      type: planche
      taille: [270, 322]                  # mm (défaut : juste la place des cadrans)
      cadrans:
        horizon: {cadran: bae146.horizon, position: [71.5, 56]}
        frein_haut:
          cadran: bae146.frein
          position: [216.5, 192]
          entrees: {gauche: freins.pression.gauche.1, droite: freins.pression.gauche.2}

Éclairage (facultatif), comme le compas wifi du 146 : de jour les cadrans gardent leurs
couleurs ; la nuit on les devine à peine (NUIT), et la lampe des instruments donne une
lueur ambre aux éléments éclairés des cadrans SVG (« eclaires »), selon le bouton de
rétroéclairage, tant que la barre électrique est alimentée :

      eclairage:
        jour: exterieur.lumiere           # lumière du jour, 0 à 1
        lampe: eclairage.planche          # bouton de rétroéclairage, 0 à 1
        alimentation: electricite.barre   # facultatif : lampe éteinte sous `seuil` volts
        seuil: 18

Sur l'écran, la lumière se règle aussi à la main (onglet de la planche, page Simulateur,
gardé dans config/ecrans.yaml) : « simulateur » suit X-Plane, « jour » et « nuit » la
forcent, même sans X-Plane, pour régler l'écran dans le cockpit. L'intensité (0 à 1) est
celle de la lampe : de nuit forcée, la lampe elle-même ; avec X-Plane, elle tempère le
bouton de rétroéclairage (un écran de PC éclaire plus qu'un instrument).

Le chargement du profil (logic/config.py) change chaque entrée de « cadrans » en un
cadran posé (cadrans.Pose), entrées résolues avec le dictionnaire, et les fonctions de
l'éclairage en datarefs. Ce module ne dessine rien : il donne à l'écran
(panel/planche.py) l'état lissé de chaque cadran et la lumière.
"""

import math

from ..langues import N_, tr, trn
from .cadrans import Pose, _taille, borne
from .controls import Control

MARGE = 0.5                        # mm : chevauchement toléré entre deux cadrans
PLEIN_JOUR = 0.5                   # lumière du jour au-delà de laquelle c'est le plein jour
                                   # (X-Plane donne ~0,78 à midi)
NUIT = 0.05                        # ce qu'on devine encore des cadrans, nuit noire sans lampe
FONDU = 0.3                        # s : constante de temps de la lumière (pas d'à-coups)
CHAMPS_ECLAIRAGE = ("jour", "lampe", "alimentation", "seuil")
MODES_LUMIERE = {"simulateur": N_("Selon X-Plane"), "jour": N_("Jour"), "nuit": N_("Nuit")}


def lumiere(jour, lampe, alimentation=None, seuil=None):
    """Valeurs reçues → (jour, lampe), de 0 à 1 : jour 1 sans valeur (de jour), lampe 0
    sans valeur ou sans alimentation."""
    j = 1.0 if jour is None else borne(jour / PLEIN_JOUR, 0.0, 1.0)
    alimente = seuil is None or (alimentation is not None and alimentation >= seuil)
    l = 0.0 if lampe is None or not alimente else borne(lampe, 0.0, 1.0)
    return j, l


def eclat(jour):
    """Ce qu'il reste des couleurs de jour : 1 de jour, NUIT dans la nuit noire."""
    return NUIT + (1.0 - NUIT) * jour


class Planche(Control):
    ESSAI = N_("Mire : valeurs d'essai (cadrage de l'écran)")
    type = "planche"
    quiet = True                    # valeurs continues : pas de journal
    ecran = True                    # dessiné sur un écran du PC (carte ECRAN ou WEB)

    def __init__(self, name, cadrans=None, taille=None, eclairage=None, **kw):
        super().__init__(name, [], **kw)
        poses = list(cadrans or [])
        if not poses or not all(isinstance(p, Pose) for p in poses):
            raise ValueError(tr("cadrans : {{nom: {{cadran: <nom au catalogue>,"
                                " position: [x, y]}}}}, au moins un (catalogue :"
                                " python -m pepit cadrans)").format())
        self.poses = poses
        if taille is None:
            self.taille = (max(p.x + p.largeur for p in poses), max(p.y + p.hauteur for p in poses))
        else:
            self.taille = _taille(taille, "taille")
        w, h = self.taille
        for p in poses:
            if p.x < -MARGE or p.y < -MARGE or p.x + p.largeur > w + MARGE \
                    or p.y + p.hauteur > h + MARGE:
                raise ValueError(tr("cadran {nom} : dépasse la planche ({w:g} × {h:g} mm) :"
                                    " {x:g}, {y:g}, {largeur:g} × {hauteur:g} mm").format(
                    nom=p.nom, w=w, h=h, x=p.x, y=p.y, largeur=p.largeur, hauteur=p.hauteur))
        for i, a in enumerate(poses):
            for b in poses[i + 1:]:
                dx = min(a.x + a.largeur, b.x + b.largeur) - max(a.x, b.x)
                dy = min(a.y + a.hauteur, b.y + b.hauteur) - max(a.y, b.y)
                if dx > MARGE and dy > MARGE:
                    raise ValueError(tr("cadrans {a} et {b} : se chevauchent"
                                        " ({dx:.1f} × {dy:.1f} mm)").format(a=a.nom, b=b.nom,
                                                                           dx=dx, dy=dy))
        self.eclairage = self._eclairage(eclairage)
        self.lumiere = (1.0, 0.0)  # (jour, lampe) lissés, de 0 à 1
        self.mode_lumiere = "simulateur"    # ou jour, nuit : réglage de l'écran
        self.intensite = 1.0                # lampe : 0 à 1, réglage de l'écran
        self.brut = {}              # dataref → dernière valeur reçue
        self._t = None
        self.essai = False          # valeurs d'essai (cadrage de l'écran)
        self._resume = None

    @staticmethod
    def _eclairage(spec):
        """{jour, lampe, alimentation: (dataref, échelle) ou None, seuil: V ou None}."""
        if spec is None:
            return {}
        if not isinstance(spec, dict) or set(spec) - set(CHAMPS_ECLAIRAGE):
            raise ValueError("eclairage: {jour:, lampe:, alimentation:, seuil:}")
        if (spec.get("alimentation") is None) != (spec.get("seuil") is None):
            raise ValueError(tr("eclairage : alimentation et seuil vont ensemble"))
        out = dict(spec)
        if out.get("seuil") is not None:
            out["seuil"] = float(out["seuil"])
        return out

    # --- simulateur
    def sim_datarefs(self):
        refs = [r for p in self.poses for r in p.datarefs()]
        refs += [self.eclairage[k][0] for k in ("jour", "lampe", "alimentation")
                 if self.eclairage.get(k)]
        return list(dict.fromkeys(refs))

    def _valeur(self, cle):
        ref = self.eclairage.get(cle)
        if not ref or self.brut.get(ref[0]) is None:
            return None
        return self.brut[ref[0]] * ref[1]

    def on_sim(self, name, value, t):
        self.brut[name] = value

    def update(self, active, t):
        pass

    def etat(self, t):
        """[(cadran posé, état à dessiner)] à l'instant `t` (s, horloge monotone) : les
        aiguilles ont glissé vers les dernières valeurs depuis l'appel précédent."""
        dt = 0.0 if self._t is None else max(0.0, t - self._t)
        self._t = t
        connecte = self.sim_connected or self.essai
        cible = self.cible_lumiere()
        k = 1.0 - math.exp(-dt / FONDU)                # fondu, comme le compas
        self.lumiere = tuple(a + (b - a) * k for a, b in zip(self.lumiere, cible))
        return [(p, p.etat(self.brut, dt, connecte, self.essai)) for p in self.poses]

    def regler_lumiere(self, mode, intensite):
        """Le réglage de l'écran : mode (MODES_LUMIERE) et intensité de la lampe (0 à 1)."""
        if mode not in MODES_LUMIERE:
            raise ValueError(tr("lumière : {mode} ? ({modes})").format(
                mode=mode, modes=", ".join(MODES_LUMIERE)))
        self.mode_lumiere = mode
        self.intensite = borne(float(intensite), 0.0, 1.0)
        self._resume = None                 # le résumé dit la lumière forcée

    def cible_lumiere(self):
        """(jour, lampe) vers lesquels la lumière glisse, de 0 à 1."""
        if self.mode_lumiere == "jour":
            return 1.0, 0.0
        if self.mode_lumiere == "nuit":
            return 0.0, self.intensite
        if self.essai or not self.sim_connected:
            return 1.0, 0.0
        jour, lampe = lumiere(self._valeur("jour"), self._valeur("lampe"),
                              self._valeur("alimentation"), self.eclairage.get("seuil"))
        return jour, lampe * self.intensite

    def poll(self, t):
        """Un court résumé pour la page Simulateur (l'écran se redessine de lui-même)."""
        n = len(self.poses)
        refs = self.sim_datarefs()
        if self.essai:
            resume = trn("Mire : {n} cadran aux valeurs d'essai",
                         "Mire : {n} cadrans aux valeurs d'essai", n).format(n=n)
        elif not self.sim_connected:
            resume = trn("X-Plane absent : {n} cadran au repos",
                         "X-Plane absent : {n} cadrans au repos", n).format(n=n)
        else:
            recues = sum(r in self.brut for r in refs)
            resume = trn("{n} cadran, {recues}/{total} valeurs reçues",
                         "{n} cadrans, {recues}/{total} valeurs reçues", n).format(
                n=n, recues=recues, total=len(refs))
        if self.mode_lumiere == "nuit":
            resume += tr(" ; nuit, lampe à {pourcent} %").format(
                pourcent=round(self.intensite * 100))
        elif self.mode_lumiere == "jour":
            resume += tr(" ; jour")
        if resume == self._resume:
            return None
        self._resume = self.value = resume
        return resume

    def describe(self):
        noms = list(dict.fromkeys(p.cadran for p in self.poses))
        libres = sum(1 for p in self.poses for r in p.refs.values() if r is None)
        w, h = self.taille
        n = len(self.poses)
        texte = trn("planche de {n} cadran ({w:g} × {h:g} mm) : {noms}",
                    "planche de {n} cadrans ({w:g} × {h:g} mm) : {noms}", n).format(
            n=n, w=w, h=h, noms=", ".join(noms))
        if libres:
            texte += trn(" ; {n} entrée non branchée", " ; {n} entrées non branchées",
                         libres).format(n=libres)
        return texte
