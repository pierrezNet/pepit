"""Levier à crans : un axe d'une manette physique pose un levier de l'avion sur un cran.

Exemple : le levier des volets de la TCA Q-Eng (cinq crans) sur le levier des volets du
BAe 146 (0°, 18°, 24°, 30°, 33°). Le profil donne, pour chaque cran, la position de l'axe
(0..1, fournie par la carte) et la valeur à écrire dans le simulateur :

    crans:              # nom: [position de l'axe, valeur écrite]
      "0°":  [0.00, 0]
      "18°": [0.257, 0.25]

L'axe choisit le cran le plus proche ; près de la limite entre deux crans, on reste sur le
cran actuel (HYSTERESIS) : une vibration du levier ne fait pas osciller les volets.

Le matériel fait foi : le cran est écrit à chaque changement, à la connexion du simulateur
et à la demande (« Réaligner le cockpit »). Si le simulateur affiche une autre valeur
(avion qui se recharge, levier bougé à la souris), le cran est réécrit, au plus
MAX_TRIES fois de suite, puis Pepit laisse faire et le signale.

L'axe doit être désaffecté dans les réglages joystick d'X-Plane : sinon X-Plane et Pepit
écrivent tous deux le levier.
"""

from .controls import Control

HYSTERESIS = 0.03     # écart de position au-delà de la mi-distance pour changer de cran
TOLERANCE = 0.01      # écart entre la valeur du simulateur et le cran, sans réécrire
RETRY_AFTER = 1.0     # s : attente avant de réécrire un cran que le simulateur n'a pas pris
MAX_TRIES = 3         # réécritures de suite, au plus
REPORT_EVERY = 0.25   # s : rafraîchissement de l'état affiché


class LeverAxis(Control):
    type = "lever_axis"
    quiet = True          # l'axe change en continu : le journal ne note que les crans

    def __init__(self, name, axis, dataref, crans, **kw):
        super().__init__(name, [], **kw)
        self.axis = int(axis)
        if not dataref:
            raise ValueError(f"{name} : le dataref du levier manque (dataref)")
        self.dataref = dataref
        if not isinstance(crans, dict) or len(crans) < 2:
            raise ValueError(f"{name} : au moins deux crans (crans: {{nom: [position, valeur]}})")
        self.crans = []                 # [(nom, position, valeur)], par position croissante
        for nom, pv in crans.items():
            if not isinstance(pv, (list, tuple)) or len(pv) != 2:
                raise ValueError(f"{name} : cran « {nom} » : [position de l'axe, valeur écrite]")
            self.crans.append((str(nom), float(pv[0]), float(pv[1])))
        self.crans.sort(key=lambda c: c[1])
        positions = [c[1] for c in self.crans]
        if len(set(positions)) != len(positions):
            raise ValueError(f"{name} : deux crans à la même position")
        self.position = None            # position de l'axe, 0..1
        self.cran = None                # indice du cran actuel dans self.crans
        self.sim_value = None           # valeur lue dans le simulateur
        self._changed = False
        self._tries = 0
        self._last_write = -1e9
        self._reported = None

    # --- l'axe
    def choisir(self, position, actuel=None):
        """Cran pour cette position : le plus proche, mais on garde `actuel` tant qu'on
        n'a pas dépassé la mi-distance de plus d'HYSTERESIS."""
        best = min(range(len(self.crans)), key=lambda i: abs(position - self.crans[i][1]))
        if actuel is None or best == actuel:
            return best
        d_actuel = abs(position - self.crans[actuel][1])
        d_best = abs(position - self.crans[best][1])
        return actuel if d_actuel - d_best < 2 * HYSTERESIS else best

    def on_axis(self, axis, value, t):
        if axis != self.axis:
            return
        self.position = value
        cran = self.choisir(value, self.cran)
        if cran != self.cran:
            self.cran = cran
            self.value = self.crans[cran][0]
            self._tries = 0
            self._write(t)
        self._changed = True

    def update(self, active, t):
        pass

    # --- le simulateur
    @property
    def valeur(self):
        """Valeur à écrire pour le cran actuel (None avant la 1re lecture de l'axe)."""
        return None if self.cran is None else self.crans[self.cran][2]

    def _write(self, t):
        if self.valeur is None or not self.sim_connected:
            return
        self._last_write = t
        self._sim("dref", self.dataref, self.valeur)

    def sim_datarefs(self):
        return super().sim_datarefs() + [self.dataref]

    def on_sim(self, name, value, t):
        super().on_sim(name, value, t)
        if name == self.dataref:
            self.sim_value = value
            self._changed = True

    def aligne(self):
        """Le simulateur a-t-il le levier sur le cran du matériel ? None si on ne sait pas."""
        if self.valeur is None or self.sim_value is None:
            return None
        return abs(self.sim_value - self.valeur) <= TOLERANCE

    def sim_sync(self):
        """Connexion du simulateur, ou « Réaligner le cockpit » : écrire le cran actuel."""
        self._tries = 0
        self._write(0)

    def poll(self, t):
        if self.sim_connected and self.aligne() is False:
            if self._tries < MAX_TRIES and t - self._last_write >= RETRY_AFTER:
                self._tries += 1
                self._write(t)
        elif self.aligne():
            self._tries = 0
        if not self._changed or (self._reported is not None and t - self._reported < REPORT_EVERY):
            return None
        self._changed, self._reported = False, t
        return self.value

    # --- l'affichage
    def nom_valeur(self, valeur):
        """Nom du cran dont la valeur écrite est la plus proche (pour le simulateur)."""
        return min(self.crans, key=lambda c: abs(c[2] - valeur))[0]

    def summary(self):
        if self.cran is None:
            return "levier pas encore lu"
        texte = f"cran {self.value} (position {self.position:.3f})"
        if self.aligne() is False:
            texte += f", X-Plane sur {self.nom_valeur(self.sim_value)}"
        return texte

    def affichage(self):
        """(grand affichage, ligne de détail) du panneau ; None avant la 1re lecture."""
        if self.cran is None:
            return None
        detail = f"position {self.position:.3f}"
        etat = self.aligne()
        if etat is True:
            detail += "  X-Plane : même cran"
        elif etat is False:
            detail += f"  X-Plane : {self.nom_valeur(self.sim_value)}"
            if self._tries >= MAX_TRIES:
                detail += " (ne prend pas le cran : axe encore affecté dans X-Plane ?)"
        return self.value, detail

    def describe(self):
        crans = ", ".join(f"{n} ({p:g} → {v:g})" for n, p, v in self.crans)
        return f"levier à crans : axe {self.axis} → {self.dataref}, crans {crans}"
