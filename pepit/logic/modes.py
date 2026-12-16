"""Modes d'une carte : un même boîtier sert à plusieurs choses (radio, pilote automatique…),
comme une Octavi. L'appui sur un bouton change de mode ; les encodeurs et boutons font
autre chose dans chaque mode ; l'écran montre ce qu'ils règlent ; une LED par mode le
confirme.

    mode:
      type: modes
      modes: [radio, pilote]          # le premier est le mode au démarrage
      changer:                        # entrée → mode où aller, pour chaque mode
        radio: {4: pilote}            #   en mode radio, l'appui sur l'entrée 4 → pilote
        pilote: {7: radio}
      leds: {radio: D11, pilote: D12} # facultatif : une LED par mode (programme générique)

`changer: {4: suivant}` (sans mode autour) : la même entrée, dans tous les modes, passe au
mode suivant. Les autres commandes de la carte déclarent leur mode : `mode: pilote` (ou
une liste) ; hors de leur mode, elles dorment (le moteur ne leur transmet pas les
entrées), et se réveillent sans à-coup. Une commande sans `mode` sert dans tous les modes.

Le mode est un état de Pepit seul : rien n'est envoyé à X-Plane pour en changer.
"""

from ..langues import tr
from .controls import Control

SUIVANT = "suivant"
LOCKOUT = 0.3            # s : rebonds d'un appui ignorés


class Modes(Control):
    type = "modes"

    def __init__(self, name, modes, changer, leds=None, level=1, **kw):
        self.modes = [str(m) for m in (modes or [])]
        if len(self.modes) < 2:
            raise ValueError(tr("{nom} : au moins deux modes (modes: [radio, pilote])").format(nom=name))
        if len(set(self.modes)) != len(self.modes):
            raise ValueError(tr("{nom} : un mode est en double").format(nom=name))
        self.regles = _regles(name, self.modes, changer)     # mode → {entrée: mode visé}
        entrees = sorted({i for r in self.regles.values() for i in r})
        if not entrees:
            raise ValueError(tr("{nom} : aucune entrée pour changer de mode (changer:)")
                             .format(nom=name))
        super().__init__(name, entrees, **kw)
        self.leds = {str(m): p for m, p in (leds or {}).items()}
        for m in self.leds:
            if m not in self.modes:
                raise ValueError(tr("{nom}.leds : mode inconnu {mode} (modes : {modes})").format(
                    nom=name, mode=repr(m), modes=", ".join(self.modes)))
        self.level = level
        self.value = self.modes[0]
        self.carte = None             # « nano », « d1mini » : pour nommer les broches des LED
        self._down = None
        self._last = {}
        self._change = True           # LED et écran à (r)envoyer
        self._frames = []

    # --- entrées : un appui change de mode
    def update(self, active, t):
        down = {i: active[i] == self.level for i in self.indexes}
        if self._down is not None:
            for i, d in down.items():
                if d and not self._down[i] and t - self._last.get(i, -1e9) >= LOCKOUT:
                    self._last[i] = t
                    cible = self.regles.get(self.value, {}).get(i)
                    if cible is not None:
                        self.aller(cible)
        self._down = down

    def resync(self, active, t):
        self._down = {i: active[i] == self.level for i in self.indexes}

    def aller(self, mode):
        """Passe au mode `mode` (ou au suivant, « suivant »)."""
        if mode == SUIVANT:
            mode = self.modes[(self.modes.index(self.value) + 1) % len(self.modes)]
        if mode in self.modes and mode != self.value:
            self.value = mode
            self._change = True

    def entrees_du_mode(self, mode):
        """Entrées qui changent de mode quand on est dans `mode`."""
        return set(self.regles.get(mode, {}))

    def poll(self, t):
        if not self._change:
            return None
        self._change = False
        self._preparer_leds()
        return self.value

    # --- sorties : une LED par mode (programme générique Pepit, commande « O »)
    def _preparer_leds(self):
        from ..hw import nano
        if not self.leds or self.carte is None:
            return
        for mode, broche in self.leds.items():
            try:
                n = nano.numero_broche(broche, self.carte)
            except ValueError:
                continue
            self._frames.append((("led", mode), b"O %d %d\n" % (n, int(mode == self.value))))

    def take_frames(self):
        out, self._frames = self._frames, []
        return out

    def restart(self, cold=False):
        """La carte a (re)démarré : renvoyer les LED (le mode, lui, reste)."""
        self._change = True

    def describe(self):
        return tr("modes {modes} (actuel : {actuel})").format(
            modes=", ".join(self.modes), actuel=self.value)


def _regles(name, modes, changer):
    """`changer` → {mode: {entrée: mode visé}}. Deux formes : par mode ({radio: {4: pilote}}),
    ou pour tous les modes ({4: suivant})."""
    if not isinstance(changer, dict) or not changer:
        raise ValueError(tr("{nom}.changer : un tableau entrée → mode (ex. {{radio: {{4: pilote}}}})")
                         .format(nom=name))
    par_mode = all(str(k) in modes for k in changer)
    out = {m: {} for m in modes}
    tables = ({str(k): v for k, v in changer.items()} if par_mode
              else {m: changer for m in modes})
    for mode, table in tables.items():
        if not isinstance(table, dict):
            raise ValueError(tr("{nom}.changer.{mode} : un tableau entrée → mode")
                             .format(nom=name, mode=mode))
        for entree, cible in table.items():
            cible = str(cible)
            if cible != SUIVANT and cible not in modes:
                raise ValueError(tr("{nom}.changer : mode inconnu {mode}"
                                    " (modes : {modes}, ou « suivant »)").format(
                    nom=name, mode=repr(cible), modes=", ".join(modes)))
            out[mode][int(entree)] = cible
    return out
