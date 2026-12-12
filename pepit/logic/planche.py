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

Le chargement du profil (logic/config.py) change chaque entrée de « cadrans » en un
cadran posé (cadrans.Pose), entrées résolues avec le dictionnaire. Ce module ne dessine
rien : il donne à l'écran (panel/planche.py) l'état lissé de chaque cadran.
"""

from .cadrans import Pose, _taille
from .controls import Control

MARGE = 0.5                        # mm : chevauchement toléré entre deux cadrans


class Planche(Control):
    type = "planche"
    quiet = True                    # valeurs continues : pas de journal
    ecran = True                    # dessiné sur un écran du PC (carte ECRAN ou WEB)

    def __init__(self, name, cadrans=None, taille=None, **kw):
        super().__init__(name, [], **kw)
        poses = list(cadrans or [])
        if not poses or not all(isinstance(p, Pose) for p in poses):
            raise ValueError("cadrans : {nom: {cadran: <nom au catalogue>, position: [x, y]}},"
                             " au moins un (catalogue : python -m pepit cadrans)")
        self.poses = poses
        if taille is None:
            self.taille = (max(p.x + p.largeur for p in poses), max(p.y + p.hauteur for p in poses))
        else:
            self.taille = _taille(taille, "taille")
        w, h = self.taille
        for p in poses:
            if p.x < -MARGE or p.y < -MARGE or p.x + p.largeur > w + MARGE \
                    or p.y + p.hauteur > h + MARGE:
                raise ValueError(f"cadran {p.nom} : dépasse la planche ({w:g} × {h:g} mm) :"
                                 f" {p.x:g}, {p.y:g}, {p.largeur:g} × {p.hauteur:g} mm")
        for i, a in enumerate(poses):
            for b in poses[i + 1:]:
                dx = min(a.x + a.largeur, b.x + b.largeur) - max(a.x, b.x)
                dy = min(a.y + a.hauteur, b.y + b.hauteur) - max(a.y, b.y)
                if dx > MARGE and dy > MARGE:
                    raise ValueError(f"cadrans {a.nom} et {b.nom} : se chevauchent"
                                     f" ({dx:.1f} × {dy:.1f} mm)")
        self.brut = {}              # dataref → dernière valeur reçue
        self._t = None
        self.essai = False          # valeurs d'essai (cadrage de l'écran)
        self._resume = None

    # --- simulateur
    def sim_datarefs(self):
        return list(dict.fromkeys(r for p in self.poses for r in p.datarefs()))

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
        return [(p, p.etat(self.brut, dt, connecte, self.essai)) for p in self.poses]

    def poll(self, t):
        """Un court résumé pour la page Simulateur (l'écran se redessine de lui-même)."""
        n = len(self.poses)
        refs = self.sim_datarefs()
        if self.essai:
            resume = f"Mire : {n} cadrans aux valeurs d'essai"
        elif not self.sim_connected:
            resume = f"X-Plane absent : {n} cadrans au repos"
        else:
            recues = sum(r in self.brut for r in refs)
            resume = f"{n} cadrans, {recues}/{len(refs)} valeurs reçues"
        if resume == self._resume:
            return None
        self._resume = self.value = resume
        return resume

    def describe(self):
        noms = list(dict.fromkeys(p.cadran for p in self.poses))
        libres = sum(1 for p in self.poses for r in p.refs.values() if r is None)
        w, h = self.taille
        return (f"planche de {len(self.poses)} cadrans ({w:g} × {h:g} mm) : {', '.join(noms)}"
                + (f" ; {libres} entrée(s) non branchée(s)" if libres else ""))
