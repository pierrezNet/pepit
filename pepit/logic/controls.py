"""Types de commandes : transforment un groupe d'entrées en une valeur métier.

Chaque commande lit un groupe d'entrées « actives » (0/1, polarité de la carte déjà
appliquée) avec un anti-rebond de GROUPE : pas de valeur intermédiaire fausse quand
plusieurs bits basculent à quelques ms d'écart.
"""

from ..hw.debounce import GroupDebouncer
from ..langues import tr
from .atmosphere import cas_to_mach, mach_to_cas
from .format import nom_type


class Control:
    type = "?"
    # Mire d'essai : tout écran et toute jauge en a une (règle vérifiée par
    # tests/test_mires.py). Cochée dans la page Simulateur, `essai` passe à True et la
    # commande envoie sa mire au vrai matériel, X-Plane connecté ou non, à la place de ce
    # qu'elle affiche. ESSAI : libellé de la case (N_) ; SANS_ESSAI : la raison pour
    # laquelle cette commande-ci n'en a pas (None : elle en a une).
    ESSAI = None
    essai = False

    @property
    def sans_essai(self):
        return None

    def __init__(self, name, indexes, delay=0.05, display=None, led=None, leading_zeros=False,
                 min_digits=None, blank_when=None, blank_unless=None):
        self.name = name
        self.leading_zeros = leading_zeros   # afficher « 045 » plutôt que « 45 » (cap, route)
        self.min_digits = min_digits         # au moins n chiffres : 0 → « 000 » (altitude 737)
        self.blank_when = blank_when         # afficheur éteint pour cette valeur
        self.blank_unless = blank_unless     # dataref : afficheur éteint tant qu'il vaut 0
        self.indexes = list(indexes)
        self._deb = GroupDebouncer(self.indexes, delay)
        self.value = None
        self.display = display    # afficheur de sortie (ex. « HDG » sur le MCP)
        self.led = led            # voyant de sortie (ex. « A/T ARM »)

    # --- simulateur (X-Plane) : rien par défaut ; les sous-classes surchargent
    sim_connected = False

    def sim_datarefs(self):
        """Datarefs à suivre."""
        return [self.blank_unless] if self.blank_unless else []

    def web_datarefs(self):
        """Datarefs à suivre par l'API web d'X-Plane (texte d'un plugin, ex. écran de l'UFMC)."""
        return []

    def on_sim(self, name, value, t):
        """Nouvelle valeur d'un dataref suivi."""
        self.__dict__.setdefault("_last_sim", {})[name] = value
        if name == self.blank_unless:
            self._changed = True              # réafficher (allumé ou éteint)

    def sim_sync(self):
        """X-Plane vient d'apparaître : renvoyer l'état du matériel (interrupteurs…)."""

    def _sim(self, *action):
        actions = self.__dict__.setdefault("_sim_actions", [])
        if action[0] == "cmd" and isinstance(action[1], (list, tuple)):
            # plusieurs commandes pour une même position (« command_on: [a, b] ») : dans
            # l'ordre (essuie-glaces ou phares gauche et droit sur un seul interrupteur)
            actions.extend(("cmd", c) for c in action[1] if c)
        else:
            actions.append(action)

    def take_sim_actions(self):
        """Actions à transmettre : ("cmd", nom) ou ("dref", nom, valeur)."""
        out = self.__dict__.get("_sim_actions", [])
        self._sim_actions = []
        return out

    def update(self, active, t):
        """`active` : liste complète des entrées (1 = actionnée). Retourne la nouvelle valeur ou None."""
        self._deb.update(active, t)

    # --- modes (logic/modes.py) : une commande qui ne sert que dans certains modes de la
    #     carte dort ailleurs ; le moteur ne lui transmet pas les entrées
    modes_actifs = None   # None : tous les modes ; sinon ("pilote",)
    mode_source = None    # la commande « modes » de la carte

    def en_service(self):
        return self.modes_actifs is None or self.mode_source is None or \
            self.mode_source.value in self.modes_actifs

    def resync(self, active, t):
        """Réveil après un sommeil (autre mode) : reprendre l'état présent des entrées sans
        rien déclencher pour ce qui a bougé pendant le sommeil. Par défaut, l'état stable
        est simplement relu (un interrupteur renvoie sa position)."""
        self.update(active, t)

    def poll(self, t):
        bits = self._deb.poll(t)
        if bits is None:
            return None
        new = self.decode(dict(zip(self.indexes, bits)))
        if new != self.value:
            self.value = new
            return new
        return None

    def decode(self, bits):
        raise NotImplementedError

    def display_value(self, value):
        """Ce qu'il faut afficher pour `value` : (valeur ou texte, point décimal allumé ?)."""
        return value, False

    def display_blank(self, value):
        """Afficheur à éteindre ? (`blank_when`, ou `blank_unless` à 0 avec X-Plane connecté)."""
        if self.blank_when is not None and value == self.blank_when:
            return True
        if self.blank_unless and self.sim_connected:
            return not self.__dict__.get("_last_sim", {}).get(self.blank_unless, 1)
        return False

    def shown(self, value):
        """Texte ou nombre à afficher, compte tenu de `blank_*` et `min_digits` ; None = éteint."""
        if self.display_blank(value):
            return None, False
        shown, dot = self.display_value(value)
        if self.min_digits and isinstance(shown, int):
            n = self.min_digits
            shown = f"{shown:0{n}d}" if shown >= 0 else "-" + f"{-shown:0{n}d}"
        return shown, dot

    def describe(self):
        return tr("{type} sur {entrees}").format(type=nom_type(self.type), entrees=self.indexes)


class PushToSim:
    """Valeur absolue tenue par le matériel (molettes, sélecteur) et poussée vers X-Plane :
    à chaque changement et à la connexion. `dataref_values` traduit la valeur (libellé →
    nombre) ; sans lui, la valeur doit être numérique (ex. code transpondeur « 2000 »)."""

    def _init_push(self, dataref, dataref_values):
        self.push_dataref = dataref
        self.push_values = dict(dataref_values) if dataref_values else None

    def poll(self, t):
        v = super().poll(t)
        if v is not None:
            self._push()
        return v

    def _push(self):
        if not (self.push_dataref and self.sim_connected) or self.value is None:
            return
        value = self.push_values.get(self.value) if self.push_values else self.value
        if value is not None:
            self._sim("dref", self.push_dataref, float(value))

    def sim_sync(self):
        self._push()


class OctalDigits(PushToSim, Control):
    """Chiffres codés en binaire sur 3 entrées chacun (bit 0 en premier) : ex. code transpondeur.
    Avec `dataref`, le code est écrit dans X-Plane (« 2000 » → 2000)."""
    type = "octal_digits"

    def __init__(self, name, inputs, dataref=None, **kw):
        self._init_push(dataref, None)
        self.groups = [list(g) for g in inputs]
        for g in self.groups:
            if len(g) != 3:
                raise ValueError(tr("{nom} : chaque chiffre doit avoir 3 entrées, reçu {entrees}")
                                 .format(nom=name, entrees=g))
        super().__init__(name, [i for g in self.groups for i in g], **kw)

    def decode(self, bits):
        return "".join(str(bits[a] | bits[b] << 1 | bits[c] << 2) for a, b, c in self.groups)


class Selector(PushToSim, Control):
    """Sélecteur à positions : la 1re position active de la liste l'emporte, sinon `default`.
    Avec `dataref` et `dataref_values` (libellé → nombre), la position est écrite dans X-Plane."""
    type = "selector"

    def __init__(self, name, positions, default="OFF", dataref=None, dataref_values=None, **kw):
        self._init_push(dataref, dataref_values)
        self.positions = dict(positions)   # libellé -> entrée, dans l'ordre de priorité
        self.default = default
        super().__init__(name, self.positions.values(), **kw)

    def decode(self, bits):
        for label, index in self.positions.items():
            if bits[index]:
                return label
        return self.default

    def ordre(self):
        """Les positions dans l'ordre du bouton : celui des valeurs écrites dans X-Plane
        (1, 2, OFF, 3, 4 du démarreur du 146), puis celles qui n'en ont pas. Sans
        `dataref_values` : la position de repos, puis la liste à l'envers (elle est écrite
        par priorité : ON avant STBY, et le bouton va OFF, STBY, ON)."""
        if not self.push_values:
            return [self.default] + [n for n in reversed(list(self.positions))
                                     if n != self.default]
        noms = [self.default] + [n for n in self.positions if n != self.default]
        rang = {n: i for i, n in enumerate(sorted(self.push_values,
                                                  key=lambda n: float(self.push_values[n])))}
        return sorted(noms, key=lambda n: (n not in rang, rang.get(n, 0)))

    def describe(self):
        return tr("sélecteur : {positions}").format(positions=", ".join(
            tr("{nom} (sans entrée)").format(nom=n) if n == self.default
            else tr("{nom} (entrée {entree})").format(nom=n, entree=self.positions[n])
            for n in self.ordre()))


class Switch(Control):
    """Interrupteur ou poussoir sur une entrée : True quand actionné.

    Avec X-Plane : `command_on` / `command_off` sont envoyées à chaque changement de
    position (et à la connexion) ; ou bien `toggle_command` est envoyée tant que
    `state_dataref` (valeur `state_on` = position « on ») ne suit pas l'interrupteur.
    `command_on` / `command_off` avec `state_dataref` : la commande n'est envoyée que si
    l'avion n'est pas déjà dans la bonne position, et répétée (au plus MAX_TRIES fois)
    tant qu'il n'y est pas (interrupteur à commandes haut / bas, ex. FD BARS du BAe 146).
    `invert` : la position « on » est l'entrée au repos (ex. barre DISENGAGE baissée = 0).
    """
    type = "switch"
    MAX_TRIES = 3

    def __init__(self, name, input, invert=False, command_on=None, command_off=None,
                 toggle_command=None, state_dataref=None, state_on=1, **kw):
        super().__init__(name, [input], **kw)
        self.invert = invert
        self.command_on, self.command_off = command_on, command_off
        self.toggle_command, self.state_dataref, self.state_on = toggle_command, state_dataref, state_on
        self._sim_state = None
        self._last_toggle = -1e9
        self._tries = 0

    def decode(self, bits):
        return bool(bits[self.indexes[0]]) != self.invert

    def poll(self, t):
        v = super().poll(t)
        if v is not None:
            self._push(t)
        return v

    def _stateful(self):
        """Commandes haut / bas pilotées par l'état de l'avion (pas de bascule)."""
        return bool(self.state_dataref and not self.toggle_command
                    and (self.command_on or self.command_off))

    def _push(self, t=None):
        if self.value is None or not self.sim_connected:
            return
        if self._stateful():
            self._tries = 0
        else:
            cmd = self.command_on if self.value else self.command_off
            if cmd:
                self._sim("cmd", cmd)
        self._check_toggle(t)

    def _check_toggle(self, t):
        if not self.state_dataref or self._sim_state is None or self.value is None:
            return
        if not (self.toggle_command or self._stateful()):
            return
        sim_on = round(self._sim_state) == self.state_on
        if sim_on == bool(self.value):
            self._tries = 0
            return
        if t is not None and t - self._last_toggle <= 0.5:
            return
        if self.toggle_command:
            cmd = self.toggle_command
        else:
            if not self.sim_connected or self._tries >= self.MAX_TRIES:
                return
            self._tries += 1
            cmd = self.command_on if self.value else self.command_off
            if not cmd:
                return
        self._last_toggle = t if t is not None else 0
        self._sim("cmd", cmd)

    def sim_datarefs(self):
        return super().sim_datarefs() + ([self.state_dataref] if self.state_dataref else [])

    def on_sim(self, name, value, t):
        super().on_sim(name, value, t)
        if name == self.state_dataref:
            self._sim_state = value
            self._check_toggle(t)

    def sim_sync(self):
        self._push()


# Ordre du code Gray d'un encodeur (a = 1re entrée, b = 2e) : 00 → 01 → 11 → 10.
_GRAY = {(0, 0): 0, (1, 0): 1, (1, 1): 2, (0, 1): 3}
# Accélération par défaut : (intervalle max entre deux crans en s, multiplicateur)
DEFAULT_ACCEL = ((0.06, 10), (0.15, 3))


class Encoder(Control):
    """Encodeur rotatif (2 entrées en code Gray) qui fait varier une valeur.

    Un changement d'état = un cran (vérifié sur le MCP). `wrap` : boucle (cap 359 → 0) ;
    sinon la valeur est bornée. `invert` : inverse le sens. `accel` : multiplie le pas
    quand les crans s'enchaînent vite (liste [[intervalle_s, multiplicateur], ...]).
    Pas d'anti-rebond : chaque cran compte, sinon une rotation rapide serait perdue.

    `transitions` : changements d'état par cran (1 sur le MCP ; 4 pour un module KY-040,
    qui fait un cycle complet par cran ; 2 pour certains encodeurs). `command_up`,
    `command_down` : au lieu d'une valeur, une commande du simulateur par cran (fréquences
    radio : sim/radios/stby_com1_fine_up_833…) ; la valeur ne fait alors que compter. Avec
    `accel`, des crans rapides envoient la commande plusieurs fois (cap, altitude) ; sans
    `accel` (d'office pour les commandes), un cran = une commande (fréquences).
    """
    MAX_COMMANDES = 30  # commandes envoyées au plus pour une rafale de crans
    type = "encoder"

    LOCAL_HOLD = 0.4    # s : après un cran, la valeur locale prime sur celle d'X-Plane

    def __init__(self, name, inputs, min=0, max=359, step=1, initial=None, wrap=False,
                 invert=False, accel=None, dataref=None, transitions=1, command_up=None,
                 command_down=None, **kw):
        if len(inputs) != 2:
            raise ValueError(tr("{nom} : un encodeur a 2 entrées, reçu {entrees}")
                             .format(nom=name, entrees=inputs))
        super().__init__(name, inputs, **kw)
        self.dataref = dataref          # valeur suivie et écrite dans X-Plane
        self.transitions = int(transitions)
        if self.transitions not in (1, 2, 4):
            raise ValueError(tr("{nom} : transitions = 1, 2 ou 4 (changements par cran)")
                             .format(nom=name))
        if bool(command_up) != bool(command_down):
            raise ValueError(tr("{nom} : commande_plus et commande_moins vont ensemble").format(nom=name))
        self.commands = (command_up, command_down) if command_up else None
        if accel is None:               # d'office : valeur accélérée, commande non (un cran,
            accel = not self.commands   # une commande : une fréquence ne saute pas)
        if self.commands:               # la valeur compte les crans : sans bornes
            min, max, wrap = -10**9, 10**9, False
        self._quarts = 0                # changements accumulés vers le prochain cran
        self._local_until = -1e9
        self.min, self.max, self.step = min, max, step
        self.wrap, self.sign = wrap, (-1 if invert else 1)
        self.accel = sorted(DEFAULT_ACCEL if accel is True else (accel or ()))
        if initial is None:                  # 0 si possible (V/S), sinon le minimum
            initial = 0 if min <= 0 <= max else min
        self.value = self._clamp(initial)
        self._state = None
        self._last_t = None
        self._changed = True          # publier la valeur initiale

    def _clamp(self, v):
        if self.wrap:
            span = self.max - self.min + self.step
            return self.min + (v - self.min) % span
        return max(self.min, min(self.max, v))

    def _multiplier(self, t):
        if self._last_t is None:
            return 1
        dt = t - self._last_t
        for limit, mult in self.accel:
            if dt <= limit:
                return mult
        return 1

    def turn(self, clicks, t):
        """Applique `clicks` crans (signés) à l'instant t."""
        if self.commands:                    # une commande par cran (accélérée : plusieurs)
            mult = self._multiplier(t)
            self._last_t = t
            n = self.sign * clicks * mult
            if self.sim_connected:
                for _ in range(min(abs(n), self.MAX_COMMANDES)):
                    self._sim("cmd", self.commands[0] if n > 0 else self.commands[1])
            self.value, self._changed = self.value + n, True
            return
        mult = self._multiplier(t)
        self._last_t = t
        new = self._clamp(self.value + self.sign * clicks * self.step * mult)
        if new != self.value:
            self.value, self._changed = new, True
            if self.dataref and self.sim_connected:
                self._sim("dref", self.dataref, self.to_sim(new))
                self._local_until = t + self.LOCAL_HOLD

    def to_sim(self, value):
        return value

    def from_sim(self, value):
        return self._clamp(round(value))

    def sim_datarefs(self):
        return super().sim_datarefs() + ([self.dataref] if self.dataref else [])

    def on_sim(self, name, value, t):
        super().on_sim(name, value, t)
        if name != self.dataref or t < self._local_until:
            return                      # on vient de tourner : X-Plane n'a pas encore suivi
        v = self.from_sim(value)
        if v != self.value:
            self.value, self._changed = v, True

    def resync(self, active, t):
        self._state = _GRAY[(active[self.indexes[0]], active[self.indexes[1]])]
        self._quarts = 0

    def update(self, active, t):
        state = _GRAY[(active[self.indexes[0]], active[self.indexes[1]])]
        if self._state is not None and state != self._state:
            d = (state - self._state) % 4
            # d == 2 : un état sauté (rotation plus rapide qu'une trame) → 2 crans dans le dernier sens
            clicks = {1: 1, 3: -1}.get(d, 2 * getattr(self, "_last_dir", 1))
            self._last_dir = 1 if clicks > 0 else -1
            if self.transitions > 1:             # un cran = plusieurs changements d'état
                self._quarts += clicks
                clicks = int(self._quarts / self.transitions)       # vers zéro
                self._quarts -= clicks * self.transitions
            if clicks:
                self.turn(clicks, t)
        self._state = state

    def poll(self, t):
        if self._changed:
            self._changed = False
            return self.value
        return None

    def describe(self):
        if self.commands:
            def court(c):
                return " + ".join(x.rsplit("/", 1)[-1] for x in ([c] if isinstance(c, str) else c))
            return tr("encodeur {entrees} → {plus} / {moins}").format(
                entrees=self.indexes, plus=court(self.commands[0]), moins=court(self.commands[1]))
        texte = (tr("encodeur {entrees}, {min}..{max} par {pas}, en boucle") if self.wrap
                 else tr("encodeur {entrees}, {min}..{max} par {pas}, borné"))
        return texte.format(entrees=self.indexes, min=self.min, max=self.max, pas=self.step)


class SpeedEncoder(Encoder):
    """Encodeur de vitesse avec bouton de bascule IAS / Mach (C/O).

    En IAS, la valeur est en nœuds ; en Mach, en centièmes (78 = Mach 0,78).
    Si `altitude_from` désigne l'encodeur d'altitude du même instrument, la bascule
    convertit la vitesse à cette altitude (ISA, QNH 1013, vent nul) au lieu de reprendre
    la dernière valeur de l'autre mode.
    """
    type = "speed_encoder"

    def __init__(self, name, inputs, toggle_input, toggle_level=1, ias=(100, 340, 1),
                 mach=(40, 89, 1), initial_ias=250, initial_mach=78, altitude_from=None,
                 mach_dataref=None, toggle_command=None, **kw):
        super().__init__(name, inputs, min=ias[0], max=ias[1], step=ias[2], initial=initial_ias,
                         **kw)
        self.indexes.append(toggle_input)
        self._ranges = {"IAS": tuple(ias), "MACH": tuple(mach)}
        self._values = {"IAS": initial_ias, "MACH": initial_mach}
        self.mode = "IAS"
        self.altitude_from = altitude_from    # nom de l'encodeur d'altitude (relié par config)
        self.altitude_control = None
        self._toggle = toggle_input
        self._toggle_level = toggle_level     # valeur « actionnée » du bouton C/O (MCP : 0)
        self._was_pressed = None
        self._last_toggle_t = -1e9
        self.mach_dataref = mach_dataref       # X-Plane : 1 = Mach
        self.toggle_command = toggle_command   # X-Plane : commande C/O

    def update(self, active, t):
        super().update(active, t)
        pressed = active[self._toggle] == self._toggle_level
        if self._was_pressed is None:                  # état initial : pas de bascule
            self._was_pressed = pressed
            return
        # appui pris au premier front ; rebonds ignorés pendant 0,3 s
        if pressed and not self._was_pressed and t - self._last_toggle_t >= 0.3:
            self._last_toggle_t = t
            if self.sim_connected and self.toggle_command:
                self._sim("cmd", self.toggle_command)     # X-Plane convertit lui-même
            else:
                self._switch_mode()
        self._was_pressed = pressed

    def _switch_mode(self):
        self._values[self.mode] = self.value
        new_mode = "MACH" if self.mode == "IAS" else "IAS"
        lo, hi, _ = self._ranges[new_mode]
        if self.altitude_control is not None:
            back = getattr(self, "_converted", None)
            if back and back[1] == self.value and back[2] == self.altitude_control.value:
                # valeur non retouchée depuis la conversion : on retrouve la valeur exacte
                self._values[new_mode] = back[0]
            else:
                alt = self.altitude_control.value
                if new_mode == "MACH":
                    v = round(100 * cas_to_mach(self.value, alt))
                else:
                    v = round(mach_to_cas(self.value / 100, alt))
                self._values[new_mode] = max(lo, min(hi, v))
            self._converted = (self.value, self._values[new_mode], self.altitude_control.value)
        self.mode = new_mode
        self.min, self.max, self.step = self._ranges[new_mode]
        self.value, self._changed = self._values[new_mode], True

    def to_sim(self, value):
        return value / 100 if self.mode == "MACH" else value

    def from_sim(self, value):
        return self._clamp(round(value * 100) if self.mode == "MACH" else round(value))

    def sim_datarefs(self):
        return super().sim_datarefs() + ([self.mach_dataref] if self.mach_dataref else [])

    def on_sim(self, name, value, t):
        if name == self.mach_dataref:
            self.__dict__.setdefault("_last_sim", {})[name] = value
            mode = "MACH" if value >= 0.5 else "IAS"
            if mode != self.mode:
                self._values[self.mode] = self.value
                self.mode = mode
                self.min, self.max, self.step = self._ranges[mode]
                self._local_until = -1e9          # la valeur d'X-Plane fait foi
                dial = self.dataref and self._sim_value(self.dataref)
                if dial is not None:
                    self.value = self.from_sim(dial)
                self._changed = True
            return
        super().on_sim(name, value, t)

    def _sim_value(self, name):
        return getattr(self, "_last_sim", {}).get(name)

    def display_value(self, value):
        if self.mode == "MACH":                       # « .78 » : chiffre de gauche éteint + point
            return f"{value:02d}" if value < 100 else str(value), True
        return value, False

    def describe(self):
        return tr("vitesse {entrees} + bascule IAS/MACH sur {bascule} ; "
                  "IAS {ias}, Mach {mach} (centièmes)").format(
            entrees=self.indexes[:2], bascule=self._toggle, ias=self._ranges["IAS"],
            mach=self._ranges["MACH"])


TYPES = {c.type: c for c in (OctalDigits, Selector, Switch, Encoder, SpeedEncoder)}


def types():
    """Tous les types de commandes : {type du YAML: classe}."""
    from .dme_indicator import DmeIndicator   # ici : ces modules importent Control
    from .rj_autopilot import RjAutopilot
    from .sim_controls import Commands, Keypad, SimLeds
    from .radio_panel import RadioPanel
    from .cdu_screen import CduScreen
    from .gauges import Gauge
    from .ufmc_screen import UfmcScreen
    from .throttle import ThrottleAxis
    from .lever import LeverAxis
    from .iocp_outputs import IocpOutputs
    from .iocp_lookup import IocpLookup
    from .iocp_inputs import IocpInputs
    from .lcd_text import LcdText
    from .weather_radar import WeatherRadar
    from .annunciator_panel import AnnunciatorPanel
    from .modes import Modes
    from .page_gns430 import Gns430Page
    from .planche import Planche
    for cls in (DmeIndicator, RjAutopilot, Commands, Keypad, SimLeds, RadioPanel, CduScreen, Gauge,
                UfmcScreen, ThrottleAxis, IocpOutputs, IocpLookup, IocpInputs, WeatherRadar,
                AnnunciatorPanel, LcdText, Modes, Gns430Page, Planche, LeverAxis):
        TYPES.setdefault(cls.type, cls)
    return TYPES


def make(name, spec):
    types()
    spec = dict(spec)
    kind = spec.pop("type", None)
    mode = spec.pop("mode", None)              # commande d'un mode de la carte (modes.py)
    if kind not in TYPES:
        raise ValueError(tr("{nom} : type inconnu {type} (connus : {connus})").format(
            nom=name, type=repr(kind), connus=", ".join(TYPES)))
    ctrl = TYPES[kind](name, **spec)
    if mode is not None:
        if kind == "modes":
            raise ValueError(tr("{nom} : la commande des modes sert dans tous les modes")
                             .format(nom=name))
        ctrl.modes_actifs = tuple(str(m) for m in ([mode] if isinstance(mode, str) else mode))
    return ctrl
