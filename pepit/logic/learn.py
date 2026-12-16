"""Reconnaître une commande du cockpit pendant qu'on l'actionne (assistant « Assigner »).

On note les entrées d'une carte qui s'écartent de leur repos, et quand. Le geste dit le
type de commande :

- une entrée qui bascule et reste basculée : **interrupteur** ;
- une entrée qui revient seule au repos en moins d'une seconde : **poussoir** ;
- deux entrées qui changent en alternance, par impulsions : **encodeur** (molette),
  dans le sens où on l'a tourné (la première entrée qui bouge part en premier) ;
- plusieurs entrées actives l'une après l'autre, jamais ensemble : **sélecteur**, dont
  les positions sont dans l'ordre où on les a parcourues.
"""

from dataclasses import dataclass, field

from ..langues import tr, trn

APPUI_MAX = 1.0          # s : au-delà, une entrée revenue au repos était un interrupteur
CRANS_MIN = 4            # changements, au moins, pour reconnaître un encodeur
CHEVAUCHEMENT = 0.15     # s : deux positions d'un sélecteur actives ensemble, au plus


@dataclass
class Detection:
    kind: str                       # « interrupteur », « poussoir », « encodeur », « selecteur »
    inputs: list                    # entrées concernées (encodeur : dans le sens horaire)
    active_level: int = 1           # valeur de l'entrée actionnée (polarité de la carte)
    positions: list = field(default_factory=list)   # sélecteur : entrées dans l'ordre parcouru
    message: str = ""

    def describe(self):
        if self.kind == "encodeur":
            return tr("encodeur sur les entrées {a} et {b}").format(a=self.inputs[0],
                                                                    b=self.inputs[1])
        if self.kind == "selecteur":
            n = len(self.positions)
            return trn("sélecteur à {n} position, entrées {entrees}",
                       "sélecteur à {n} positions, entrées {entrees}", n).format(
                n=n, entrees=self.positions)
        if self.kind == "poussoir":
            return tr("poussoir sur l'entrée {entree}").format(entree=self.inputs[0])
        if self.kind == "interrupteur":
            return tr("interrupteur sur l'entrée {entree}").format(entree=self.inputs[0])
        return tr("{sorte} sur l'entrée {entree}").format(sorte=self.kind, entree=self.inputs[0])


class Learner:
    """Note les changements d'entrées d'une carte, puis reconnaît la commande."""

    def __init__(self, rest):
        self.rest = list(rest)                   # état de repos de toutes les entrées
        self.events = []                         # (t, entrée, actionnée ?)
        self.state = {}                          # entrée → actionnée en ce moment

    def feed(self, index, value, t):
        if index >= len(self.rest) or self.rest[index] is None:
            return
        active = value != self.rest[index]
        if self.state.get(index, False) != active:
            self.state[index] = active
            self.events.append((t, index, active))

    def reset(self, rest=None):
        if rest is not None:
            self.rest = list(rest)
        self.events, self.state = [], {}

    def touched(self):
        """Entrées qui ont bougé, dans l'ordre où elles ont bougé la première fois."""
        out = []
        for _t, i, _a in self.events:
            if i not in out:
                out.append(i)
        return out

    def result(self):
        """La commande reconnue, ou None si rien d'exploitable n'a encore été fait."""
        inputs = self.touched()
        if not inputs:
            return None
        level = lambda i: 1 - self.rest[i] if self.rest[i] in (0, 1) else 1   # noqa: E731
        if len(inputs) == 1:
            i = inputs[0]
            if self.state.get(i):                                # resté basculé
                return Detection("interrupteur", [i], level(i))
            durees, debut = [], None
            for t, _i, a in self.events:
                if a:
                    debut = t
                elif debut is not None:
                    durees.append(t - debut)
            if durees and max(durees) <= APPUI_MAX:
                return Detection("poussoir", [i], level(i))
            return Detection("interrupteur", [i], level(i),
                             message=tr("basculé puis remis : interrupteur supposé"))
        if len(inputs) == 2 and self._alternance(inputs):
            return Detection("encodeur", inputs, level(inputs[0]))
        if self._exclusives(inputs):
            return Detection("selecteur", inputs, level(inputs[0]), positions=inputs)
        return Detection("selecteur", inputs, level(inputs[0]), positions=inputs,
                         message=tr("plusieurs entrées actives ensemble : à vérifier"))

    def _alternance(self, inputs):
        """Encodeur : impulsions nombreuses, les deux entrées changeant tour à tour."""
        seq = [i for _t, i, _a in self.events]
        if len(seq) < CRANS_MIN:
            return False
        changes_de_cote = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
        return changes_de_cote >= len(seq) // 2

    def _exclusives(self, inputs):
        """Sélecteur : deux entrées ne sont jamais actionnées ensemble plus d'un éclair
        (en tournant, la position suivante peut s'enclencher juste avant que l'autre lâche)."""
        actives, depuis = set(), None
        for t, i, a in self.events:
            if len(actives) >= 2 and depuis is not None and t - depuis > CHEVAUCHEMENT:
                return False
            (actives.add if a else actives.discard)(i)
            if len(actives) >= 2:
                depuis = depuis if depuis is not None else t
            else:
                depuis = None
        return True
