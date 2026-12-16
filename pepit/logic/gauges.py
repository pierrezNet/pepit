"""Jauge du bus FDBUS (EFDE) pilotée par une valeur du simulateur.

La jauge est désignée par le nom qu'on lui a donné dans le banc de test (onglet FDBUS) :
ce nom renvoie, dans config/fdbus.yaml, à une sortie de module (adresse, sortie) et à
l'étalonnage de son cadran. Rien n'est figé ici : brancher une autre jauge sur une
sortie se règle dans le banc, puis dans le profil d'avion (nom de jauge → dataref).

Le bus est initialisé par la carte (hw/device.py) ; le moteur logique transmet la liste
des modules trouvés (`attach`). La jauge produit ensuite ses trames de position
(`take_frames`), que le moteur écrit sur la carte.

Sans valeur du simulateur (X-Plane absent ou perdu), l'aiguille revient sur la valeur
de repos du cadran (`rest`, 0 par défaut : 0 ft/min, volets rentrés).

La page Simulateur dessine le cadran (`cadran()`, un cadran rond générique de
logic/cadrans.py) : une graduation chiffrée à chaque repère d'étalonnage, placée à
l'angle de sa position du moteur, et l'aiguille à la position envoyée. L'angle que
parcourt l'aiguille d'un bout à l'autre des positions du module n'est pas connu de
Pepit : `course` (degrés, 270 par défaut) le règle dans le profil, et `rotation` (degrés,
sens horaire ; -90 : un quart de tour à gauche, le zéro de l'IVSI à 9 heures) tourne tout
le cadran.
"""

import math

from ..hw import fdbus
from ..langues import N_, tr
from .controls import Control

REPORT_EVERY = 0.25      # s : l'état affiché suit la valeur sans inonder le panneau
PAUSE_ESSAI = 1.5        # s sur chaque repère pendant le balayage d'essai
COURSE = 270.0           # degrés parcourus par l'aiguille sur toutes les positions du module
TAILLE_CADRAN = 52       # mm : un instrument de 2 pouces


def angle_moteur(position, lo, hi, course=COURSE, rotation=0.0):
    """Position du moteur → angle de l'aiguille (degrés, sens horaire depuis le haut) :
    la course centrée sur le haut du cadran, `lo` à gauche, `hi` à droite, puis tournée
    de `rotation`."""
    f = 0.5 if hi == lo else (position - lo) / (hi - lo)
    return -course / 2 + f * course + rotation


def chiffres_cadran(valeurs):
    """Chiffres des repères : en milliers quand tous en sont (−5000 → « −5 ») ; rend
    ({valeur: texte}, multiplicateur à écrire sur le cadran ou "")."""
    if all(abs(v) >= 1000 or v == 0 for v in valeurs) and all(v % 1000 == 0 for v in valeurs):
        return {v: f"{v / 1000:g}".replace("-", "−") for v in valeurs}, "×1000"
    return {v: f"{v:g}".replace("-", "−") for v in valeurs}, ""


def format_value(value, unit):
    """−3350 ft/min, 18°, 1 200 tr/min… (signe moins typographique, milliers espacés)."""
    if abs(value) >= 1000:
        text = f"{abs(value):,.0f}".replace(",", " ")
    elif abs(value - round(value)) < 0.05:
        text = f"{abs(value):.0f}"
    else:
        text = f"{abs(value):.1f}".replace(".", ",")
    if round(value, 1) < 0:
        text = "−" + text
    sep = "" if unit.startswith(("°", "%")) else " "
    return f"{text}{sep}{unit}" if unit else text


class Gauge(Control):
    type = "gauge"
    quiet = True         # change en continu : pas de ligne de journal à chaque valeur
    ESSAI = N_("Balayer les repères d'étalonnage")
    _essai = False
    _essai_debut = None
    _valeur_essai = None

    @property
    def essai(self):
        return self._essai

    @essai.setter
    def essai(self, oui):
        """Mire : l'aiguille va d'un repère d'étalonnage à l'autre, aller et retour, et
        s'arrête PAUSE_ESSAI sur chacun (de quoi vérifier l'étalonnage sur le cadran)."""
        self._essai, self._essai_debut, self._valeur_essai = bool(oui), None, None
        self._render()

    def _balayer(self, t):
        if self._essai_debut is None:
            self._essai_debut = t
        valeurs = sorted(self.calibration.points)
        tour = valeurs + valeurs[-2:0:-1]
        v = tour[int((t - self._essai_debut) / PAUSE_ESSAI) % len(tour)]
        if v != self._valeur_essai:
            self._valeur_essai = v
            self._render()

    def cible(self):
        """Valeur que l'aiguille doit indiquer : repère du balayage, simulateur ou repos."""
        if self._essai and self._valeur_essai is not None:
            return self._valeur_essai
        return self.rest if self.sim_value is None else self.sim_value

    def __init__(self, name, gauge, dataref=None, scale=1.0, rest=0.0, course=COURSE,
                 rotation=0.0, **kw):
        super().__init__(name, [], **kw)
        self.gauge = str(gauge)
        self.course = float(course)
        self.rotation = float(rotation)
        if not 0 < self.course <= 360:
            raise ValueError(tr("{nom} : course = degrés parcourus par l'aiguille, de 1 à 360")
                             .format(nom=name))
        self.dataref = dataref
        self.scale = float(scale)
        self.rest = float(rest)
        self.address = self.channel = None
        self.calibration = None
        self.module = None
        self.problem = tr("bus FDBUS pas encore initialisé")
        self.sim_value = None     # valeur reçue (simulateur ou panneau), None = aucune
        self.position = None      # dernière position demandée au moteur
        self._outputs = fdbus.FdbusOutputs()
        self._queue = []
        self._changed = True
        self._reported = None
        self._connected = False

    # ------------------------------------------------------------ configuration
    def resolve(self, calibrations):
        """Trouve la sortie et l'étalonnage de la jauge dans config/fdbus.yaml."""
        wanted = self.gauge.strip().casefold()
        found = [(key, cal) for key, cal in calibrations.items()
                 if cal.name.strip().casefold() == wanted]
        names = sorted({cal.name for cal in calibrations.values() if cal.name})
        if not found:
            raise ValueError(tr("jauge « {jauge} » inconnue dans config/fdbus.yaml"
                                " (jauges nommées dans le banc : {noms})").format(
                jauge=self.gauge, noms=", ".join(names) or tr("aucune")))
        if len(found) > 1:
            where = ", ".join(tr("module {adresse} sortie {sortie}").format(adresse=a, sortie=c)
                              for (a, c), _ in found)
            raise ValueError(tr("jauge « {jauge} » : nom porté par plusieurs sorties ({sorties})")
                             .format(jauge=self.gauge, sorties=where))
        (self.address, self.channel), self.calibration = found[0]
        if len(self.calibration) < 2:
            raise ValueError(tr("jauge « {jauge} » : il faut au moins deux repères"
                                " d'étalonnage (banc de test, onglet FDBUS)").format(jauge=self.gauge))

    @property
    def unit(self):
        return self.calibration.unit if self.calibration else ""

    # ------------------------------------------------------------ bus
    def attach(self, modules):
        """Fin d'initialisation du bus : modules trouvés (hw.fdbus.Module)."""
        self._outputs = fdbus.FdbusOutputs()     # la première position sera doublée
        self.module = None
        m = next((m for m in modules if m.address == self.address), None)
        if m is None:
            self.problem = tr("module {adresse} absent du bus").format(adresse=self.address)
        elif self.calibration.module_type not in (None, m.type):
            self.problem = tr("module {adresse} de type {type}, étalonné pour le type"
                              " {type_etalonne} : autre module à cette adresse ?").format(
                adresse=self.address, type=m.type, type_etalonne=self.calibration.module_type)
        else:
            self.module, self.problem = m, None
            self.position = None
            self._render()
        self._changed = True

    def restart(self, cold=False):
        """Carte (re)connectée : on attend la fin de l'initialisation du bus."""
        self.module, self.problem = None, tr("initialisation du bus…")
        self._queue = []
        self._changed = True

    def bus_failed(self, reason):
        self.module, self.problem = None, tr("initialisation du bus : {raison}").format(raison=reason)
        self._changed = True

    # ------------------------------------------------------------ valeur
    def sim_datarefs(self):
        return [self.dataref] if self.dataref else []

    def on_sim(self, name, value, t):
        if name == self.dataref:
            self.set_value(value * self.scale)

    @property
    def sim_connected(self):
        return self._connected

    @sim_connected.setter
    def sim_connected(self, on):
        if self._connected and not on:
            self.set_value(None)              # X-Plane perdu : aiguille au repos
        self._connected = on

    def set_value(self, value):
        """Valeur à indiquer (unité du cadran) ; None = repos."""
        self.sim_value = None if value is None else float(value)
        self._render()

    @property
    def shown_value(self):
        """Valeur indiquée par l'aiguille : la demandée, bornée au cadran étalonné."""
        if self.position is None or self.calibration is None:
            return None
        return self.calibration.value(self.position)

    @property
    def position_voulue(self):
        """Position du moteur envoyée, ou qui le serait sans module (page Simulateur sans
        la carte) ; None sans étalonnage."""
        if self.module is not None:
            return self.position
        if self.calibration is None or len(self.calibration) < 2:
            return None
        target = self.cible()
        lo, hi = self.limites()
        return max(lo, min(hi, self.calibration.position(target)))

    def limites(self):
        """Positions extrêmes du moteur : celles du module, 0-255 sans lui."""
        return self.module.limits(self.channel) if self.module is not None else (0, 255)

    def cadran(self):
        """Le cadran à dessiner (logic/cadrans.Cadran) : un chiffre par repère
        d'étalonnage, à l'angle de sa position du moteur."""
        from .cadrans import Cadran
        lo, hi = self.limites()
        points = sorted(self.calibration.points.items())
        angles = [[v, angle_moteur(p, lo, hi, self.course)] for v, p in points]
        if angles[-1][1] < angles[0][1]:          # moteur monté à l'envers : même dessin
            angles = [[v, -a] for v, a in angles]
        angles = [[v, a + self.rotation] for v, a in angles]
        chiffres, multiple = chiffres_cadran([v for v, _ in points])
        # inscriptions dans le vide que laisse la course (en bas, tourné avec le cadran)
        vide = math.radians(180 + self.rotation)
        x, y = 0.45 * math.sin(vide), -0.45 * math.cos(vide)
        textes = [{"texte": self.unit, "position": [x, y - (0.09 if multiple else 0)],
                   "taille": 3.2, "gras": False}]
        if multiple:
            textes.append({"texte": multiple, "position": [x, y + 0.09], "taille": 2.8,
                           "gras": False})
        return Cadran({"echelles": {"jauge": {"angles": angles, "chiffres": chiffres}},
                       "aiguilles": {"jauge": "jauge"}, "textes": textes},
                      self.gauge, taille=[TAILLE_CADRAN, TAILLE_CADRAN])

    def etat_cadran(self, cadran):
        """Ce que dessine `cadran` : l'aiguille à la position voulue."""
        p = self.position_voulue
        return cadran.etat({"jauge": None if p is None else self.calibration.value(p)}, True)

    def _render(self):
        self._changed = True
        if self.module is None:
            return
        position = self.calibration.position(self.cible())
        lo, hi = self.module.limits(self.channel)
        self.position = max(lo, min(hi, position))
        frames = self._outputs.position(self.module, self.position, self.channel)
        key = ("jauge", self.address, self.channel)
        for k, f in enumerate(frames):
            self._queue.append((key + (k,), f))   # 1re commande doublée : deux clés

    def take_frames(self):
        out, self._queue = self._queue, []
        return out

    # ------------------------------------------------------------ temps
    def poll(self, t):
        if self._essai and self.calibration is not None and len(self.calibration) >= 2:
            self._balayer(t)
        if not self._changed:
            return None
        if self._reported is not None and t - self._reported < REPORT_EVERY:
            return None
        self._changed, self._reported = False, t
        self.value = self.summary()
        return self.value

    def summary(self):
        if self.problem:
            return self.problem
        v = self.shown_value
        return tr("{valeur} (moteur {moteur})").format(
            valeur=f"{v:.0f} {self.unit}".strip(), moteur=self.position)

    def describe(self):
        where = (tr("module {adresse} sortie {sortie}").format(adresse=self.address,
                                                               sortie=self.channel)
                 if self.address is not None else tr("sortie à trouver"))
        src = self.dataref or tr("aucun dataref")
        return tr("jauge « {jauge} » ({sortie}) ← {source}").format(
            jauge=self.gauge, sortie=where, source=src) + (
            f" × {self.scale:g}" if self.scale != 1 else "")
