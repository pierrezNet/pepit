"""Variables IOCP alimentées par le simulateur, pour une carte réseau écrite pour SIOC
(ex. afficheur carburant ESP8266 : variables 201, 202, 203).

    variables:
      201: carburant.aile_gauche     # nom logique (dictionnaire) ou dataref
      202: carburant.aile_droite
    echelle: 1                       # valeur envoyée = valeur du simulateur × echelle
    alimentation: electricite.barre  # facultatif : 0 envoyé tant que cette tension (V)
    seuil: 18                        # reste sous le seuil (lampe d'un avion hors tension)

Les valeurs sont arrondies à l'entier (IOCP ne transporte que des entiers) ; le serveur
(hw/iocp.py) ne les renvoie à une carte que si elles changent.
"""

from ..langues import tr
from .controls import Control

REPORT_EVERY = 1.0       # s : rafraîchissement de l'état affiché


class IocpOutputs(Control):
    type = "iocp_outputs"
    quiet = True

    def __init__(self, name, variables, echelle=1.0, alimentation=None, seuil=18.0, **kw):
        super().__init__(name, [], **kw)
        self.variables = {int(var): ref for var, ref in dict(variables).items()}
        if not self.variables:
            raise ValueError(tr("{nom} : au moins une variable IOCP").format(nom=name))
        self.scale = float(echelle)
        self.supply, self.threshold = alimentation, float(seuil)
        self.powered = alimentation is None          # sans alimentation déclarée : toujours
        self._raw = {}               # variable → dernière valeur du simulateur
        self.values = {}             # variable → valeur entière à envoyer
        self._pending = {}
        self._changed = False
        self._reported = None

    def update(self, active, t):
        pass

    def sim_datarefs(self):
        refs = list(self.variables.values()) + ([self.supply] if self.supply else [])
        return list(dict.fromkeys(refs))

    def on_sim(self, name, value, t):
        if self.supply is not None and name == self.supply:
            self.powered = float(value) >= self.threshold
            for var in self._raw:
                self._send(var)
        for var, ref in self.variables.items():
            if ref == name:
                self._raw[var] = float(value)
                self._send(var)

    def _send(self, var):
        v = int(round(self._raw[var] * self.scale)) if self.powered else 0
        if self.values.get(var) != v:
            self.values[var] = v
            self._pending[var] = v
            self._changed = True

    def take_values(self):
        """Variables changées depuis l'appel précédent : {variable: entier}."""
        out, self._pending = self._pending, {}
        return out

    def poll(self, t):
        if not self._changed or (self._reported is not None and t - self._reported < REPORT_EVERY):
            return None
        self._changed, self._reported = False, t
        self.value = self.summary()
        return self.value

    def summary(self):
        if not self.values:
            return tr("en attente des valeurs du simulateur")
        return "  ".join(f"{var} = {v}" for var, v in sorted(self.values.items()))

    def describe(self):
        return tr("variables IOCP {variables}").format(
            variables=", ".join(map(str, sorted(self.variables))))
