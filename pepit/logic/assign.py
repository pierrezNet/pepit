"""Écrire la configuration d'une commande assignée avec l'assistant (page Cartes), pour
qu'il n'y ait pas de YAML à écrire à la main.

La commande va dans `assignations.yaml` du dossier de l'avion, dans un instrument par
carte (« assignations_io32 ») ; le fichier reste un YAML ordinaire, qu'on peut ouvrir et
compléter. Une carte absente de config/materiel.yaml y est ajoutée.

Correspondance entre la commande reconnue (logic/learn.py) et le type de commande :

- poussoir → `poussoirs` (une commande X-Plane à chaque appui), ou `selecteur` à une
  position quand il écrit une valeur tant qu'on appuie (ENGINES START du 146) ;
- interrupteur → `interrupteur` (commandes on / off, ou fonction du dictionnaire), ou
  `selecteur` à une position quand il écrit une valeur (dataref) ;
- sélecteur → `selecteur` (une valeur par position) ;
- encodeur → `encodeur` (une valeur qui monte ou descend).

En mémoire, les commandes gardent les noms du code ; logic/format.py les traduit en
lisant et en écrivant les fichiers.
"""

import os
import re

import yaml

from ..hw.cards import canonique
from . import format as fmt
from ..langues import tr
from .catalogue import COMMANDE, DATAREF, FONCTION

FICHIER = "assignations.yaml"
ENTETE = ("# Commandes assignées avec l'assistant de la page Cartes (Pepit). Fichier ordinaire :\n"
          "# on peut le modifier à la main (les commentaires ne sont pas conservés).\n")


class AssignError(ValueError):
    pass


def nom_court(text):
    """« sim/lights/landing_lights_on » → « landing_lights » ; nom de commande YAML."""
    base = text.rsplit("/", 1)[-1]
    base = re.sub(r"_(on|off|toggle|up|dn|down)$", "", base)
    base = re.sub(r"[^a-z0-9_]+", "_", base.lower()).strip("_")      # fd.gauche → fd_gauche
    return base or "commande"


def valeurs_reperees(avant, vus):
    """Valeurs prises par un dataref pendant le repérage, dans l'ordre (sans doublons) :
    celle du départ, puis celles vues en cliquant dans le cockpit 3D."""
    seq = []
    for v in ([avant] if avant is not None else []) + list(vus or ()):
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v not in seq:
            seq.append(v)
    return seq


def proposer_valeurs(kind, seq, positions=0):
    """Valeurs à proposer d'après le repérage (`seq` : valeurs_reperees), plutôt que 0 et 1 :
    les datarefs des avions ne valent pas toujours 0 / 1 (StarterSw du 146 : 1 au repos,
    2 actionné).

    - poussoir, interrupteur : {"valeur_on": la première valeur prise, "valeur_off": celle
      du départ} ;
    - sélecteur : une valeur par position, dans l'ordre où le cockpit 3D les a prises, si
      on en a vu assez ; sinon None.
    """
    if kind in ("poussoir", "interrupteur"):
        return {"valeur_on": seq[1] if len(seq) > 1 else 1, "valeur_off": seq[0] if seq else 0}
    if kind == "selecteur":
        return list(seq[:positions]) if positions and len(seq) >= positions else None
    return None


def construire(detection, cible, options=None, card_active_level=1):
    """(nom proposé, paramètres YAML) de la commande. `cible` : catalogue.Element ;
    `options` : commande_on, commande_off (interrupteur), etat, etat_on (bascule sans
    paire : état lu dans X-Plane), valeur_on, valeur_off (interrupteur sur un dataref),
    libelles, defaut, valeurs (sélecteur), min, max, pas, boucle (encodeur) ; en_plus :
    commandes choisies avant celle-ci, envoyées avec elle dans l'ordre ([{commande}] pour un
    poussoir, [{commande_on, commande_off}] pour un interrupteur, [{commande_plus,
    commande_moins}] pour un encodeur) : les deux phares sur un seul interrupteur."""
    o = dict(options or {})
    en_plus = list(o.pop("en_plus", None) or [])
    mode = o.pop("mode", None)                 # carte à modes : la commande de ce mode
    nom, spec = _construire(detection, cible, o, card_active_level)
    if mode:
        spec["mode"] = mode
    if not en_plus:
        return nom, spec
    if spec["type"] == "commands":
        i = next(iter(spec["inputs"]))
        spec["inputs"][i] = _liste([p.get("commande") for p in en_plus], spec["inputs"][i])
    elif spec["type"] == "switch" and "fonction" not in spec and "toggle_command" not in spec:
        spec["command_on"] = _liste([p.get("commande_on") for p in en_plus], spec.get("command_on"))
        off = _liste([p.get("commande_off") for p in en_plus], spec.get("command_off"))
        if off:
            spec["command_off"] = off
    elif spec["type"] == "encoder" and "command_up" in spec:
        spec["command_up"] = _liste([p.get("commande_plus") for p in en_plus], spec["command_up"])
        spec["command_down"] = _liste([p.get("commande_moins") for p in en_plus],
                                      spec["command_down"])
    else:
        raise AssignError(tr("plusieurs commandes : seulement des commandes X-Plane envoyées"
                             " telles quelles (pas une bascule suivie par un état, une fonction"
                             " du dictionnaire ou une valeur écrite)"))
    return nom, spec


def _liste(avant, derniere):
    """Les commandes dans l'ordre (celles d'avant, puis la dernière), sans les vides : une
    seule → son nom, plusieurs → une liste."""
    noms = [n for n in avant if n] + ([derniere] if derniere else [])
    return None if not noms else noms[0] if len(noms) == 1 else noms


def _construire(detection, cible, o, card_active_level):
    kind, inputs = detection.kind, list(detection.inputs)
    nom = o.get("nom") or nom_court(cible.name)
    invert = detection.active_level != card_active_level   # actionné = entrée au repos électrique
    if kind == "poussoir":
        if cible.is_writable_value and not cible.is_command:   # une valeur tant qu'on appuie
            return nom, {"type": "selector", "positions": {"APPUYE": inputs[0]},
                         "default": "RELACHE", "dataref": cible.name,
                         "dataref_values": {"APPUYE": o.get("valeur_on", 1),
                                            "RELACHE": o.get("valeur_off", 0)}}
        if not cible.is_command:
            raise AssignError(tr("un poussoir envoie une commande ou écrit une valeur"))
        spec = {"type": "commands", "inputs": {inputs[0]: cible.name}}
        if o.get("repeter"):                     # trim : répétée tant qu'on appuie
            spec["repeter"] = 0.1
        return nom, spec
    if kind == "interrupteur":
        if cible.is_switch_function:
            spec = {"type": "switch", "input": inputs[0], "fonction": cible.name}
        elif cible.is_command and o.get("etat") and not o.get("commande_off"):
            # bascule sans paire : envoyée tant que l'avion n'est pas dans la position
            spec = {"type": "switch", "input": inputs[0],
                    "toggle_command": o.get("commande_on") or cible.name,
                    "state_dataref": o["etat"], "state_on": o.get("etat_on", 1)}
        elif cible.is_command:
            spec = {"type": "switch", "input": inputs[0],
                    "command_on": o.get("commande_on") or cible.name}
            if o.get("commande_off"):
                spec["command_off"] = o["commande_off"]
        elif cible.is_writable_value:
            spec = {"type": "selector", "positions": {"ON": inputs[0]}, "default": "OFF",
                    "dataref": cible.name,
                    "dataref_values": {"ON": o.get("valeur_on", 1), "OFF": o.get("valeur_off", 0)}}
        else:
            raise AssignError(tr("rien à écrire pour cet élément"))
        if invert and spec["type"] == "switch":
            spec["invert"] = True
        return nom, spec
    if kind == "selecteur":
        if not cible.is_writable_value:
            raise AssignError(tr("un sélecteur écrit une valeur : choisir un dataref"))
        positions = list(detection.positions or inputs)
        libelles = list(o.get("libelles") or [f"POS{k + 1}" for k in range(len(positions))])
        defaut = o.get("defaut", "OFF")
        valeurs = dict(o.get("valeurs") or {})
        if not valeurs:
            valeurs = {defaut: 0, **{lib: k + 1 for k, lib in enumerate(libelles)}}
        return nom, {"type": "selector",
                     "positions": {lib: i for lib, i in zip(libelles, positions)},
                     "default": defaut, "dataref": cible.name, "dataref_values": valeurs}
    if kind == "encodeur":
        if cible.is_command and not cible.is_writable_value:     # une commande par cran
            plus = o.get("commande_plus") or cible.name
            moins = o.get("commande_moins")
            if not moins:
                raise AssignError(tr("un encodeur à commandes demande aussi la commande du"
                                     " sens inverse"))
            spec = {"type": "encoder", "inputs": inputs[:2], "command_up": plus,
                    "command_down": moins}
        elif cible.is_writable_value:
            spec = {"type": "encoder", "inputs": inputs[:2], "dataref": cible.name,
                    "min": o.get("min", 0), "max": o.get("max", 100), "step": o.get("pas", 1)}
            if o.get("boucle"):
                spec["wrap"] = True
        else:
            raise AssignError(tr("un encodeur fait varier une valeur (dataref) ou envoie une"
                                 " commande par cran"))
        if o.get("transitions", 1) != 1:            # module KY-040 : 4 changements par cran
            spec["transitions"] = o["transitions"]
        return nom, spec
    raise AssignError(tr("type de commande inconnu : {sorte}").format(sorte=kind))


# ---------------------------------------------------------------- cartes du profil
def carte_du_profil(cockpit, product, usb_port, usb=None):
    """Nom de la carte de config/materiel.yaml qui correspond à la carte physique, ou None.
    `usb` (VID:PID) départage les manettes USB, toutes « JOYSTICK »."""
    for cid, spec in cockpit.cards.items():
        if spec.product == product and (spec.usb_port is None or spec.usb_port == usb_port) \
                and (usb is None or spec.usb is None or spec.usb == usb):
            return cid
    return None


def carte_du_materiel(materiel, product, usb_port, usb=None):
    """Nom de la carte dans config/materiel.yaml (toutes les cartes, même celles que l'avion
    chargé n'utilise pas), ou None."""
    try:
        with open(materiel, encoding="utf-8") as f:
            cards = fmt.lire(yaml.safe_load(f) or {}, strict=False).get("cards") or {}
    except OSError:
        return None
    for cid, spec in cards.items():
        if isinstance(spec, dict) and canonique(spec.get("product")) == product and \
                (spec.get("usb_port") is None or str(spec.get("usb_port")) == usb_port) and \
                (usb is None or spec.get("usb") is None or str(spec.get("usb")).lower() == usb):
            return cid
    return None


def modes_de_la_carte(cockpit, cid):
    """La commande « modes » de la carte `cid` (logic/modes.py), ou None."""
    for inst in cockpit.instruments.values():
        if inst.card == cid:
            for c in inst.controls.values():
                if c.type == "modes":
                    return c
    return None


def occupants(cockpit, cid):
    """{entrée: [(« instrument.commande », modes)]} : qui lit chaque entrée de la carte, et
    dans quels modes (None : dans tous)."""
    from .config import _modes_de
    out = {}
    for inst in cockpit.instruments.values():
        if inst.card != cid:
            continue
        for name, ctrl in inst.controls.items():
            for i in getattr(ctrl, "indexes", ()):
                out.setdefault(i, []).append((f"{inst.id}.{name}", _modes_de(ctrl, i)))
    return out


def se_chevauchent(a, b):
    """Deux ensembles de modes (None : tous) ont-ils un mode en commun ?"""
    return a is None or b is None or bool(set(a) & set(b))


def _modes_spec(spec):
    m = spec.get("mode")
    return None if m is None else {m} if isinstance(m, str) else set(m)


def entrees_utilisees(cockpit, cid):
    """{entrée: « instrument.commande »} des entrées de la carte déjà assignées."""
    out = {}
    for inst in cockpit.instruments.values():
        if inst.card != cid:
            continue
        for name, ctrl in inst.controls.items():
            for i in getattr(ctrl, "indexes", ()):
                out.setdefault(i, f"{inst.id}.{name}")
    return out


def conflits(cockpit, cid, entrees, mode=None, etape_commande=False):
    """Commandes écrites à la main qui lisent déjà ces entrées : [(entrée, « instr.cmd »)].
    À l'étape de la commande (`etape_commande`), seules comptent celles qui les lisent dans
    tous les modes de la carte : une entrée prise dans certains modes seulement peut encore
    servir dans un autre, que l'on choisira ensuite. Puis, `mode` : le mode choisi (None :
    tous). Les commandes de l'assistant (assignations_*) ne comptent pas : il les remplace."""
    voulus = None if mode is None else {mode}
    modes = modes_de_la_carte(cockpit, cid)
    tous = set(modes.modes) if modes is not None else set()
    prises = occupants(cockpit, cid)
    out = []
    for i in entrees:
        for qui, quand in prises.get(i, []):
            if qui.startswith("assignations_"):
                continue
            if etape_commande and quand is not None and set(quand) != tous:
                continue
            if se_chevauchent(quand, voulus):
                out.append((i, qui))
    return out


def entrees_prises(cockpit, cid, entrees):
    """{entrée: « instrument.commande »} pour celles de ces entrées que le profil lit déjà."""
    utilisees = entrees_utilisees(cockpit, cid)
    return {i: utilisees[i] for i in entrees if i in utilisees}


def ajouter_carte(materiel, product, usb_port, existantes, nom=None, usb=None):
    """Ajoute la carte à config/materiel.yaml (texte ajouté à la fin, commentaires gardés).
    Manette USB : `nom` (son vrai nom) donne le nom de la carte, `usb` (VID:PID) la
    reconnaît. Retourne son nom."""
    base = re.sub(r"[^a-z0-9]+", "_", (nom or product).lower()).strip("_") or "carte"
    with open(materiel, encoding="utf-8") as f:                 # toutes les cartes du fichier
        existantes = set(existantes) | set(
            fmt.lire(yaml.safe_load(f) or {}, strict=False).get("cards") or {})
    cid, n = base, 2
    while cid in existantes:
        cid, n = f"{base}_{n}", n + 1
    with open(materiel, encoding="utf-8") as f:
        texte = f.read()
    if not texte.endswith("\n"):
        texte += "\n"
    texte += (f"  {cid}:\n    produit: {yaml.safe_dump(product).strip().splitlines()[0]}"
              f"          # ajoutée par l'assistant de la page Cartes\n"
              + (f"    usb: {usb}          # {nom or 'manette USB'}\n" if usb else "")
              + f"    port_usb: \"{usb_port}\"\n")
    with open(materiel + ".tmp", "w", encoding="utf-8") as f:
        f.write(texte)
    os.replace(materiel + ".tmp", materiel)
    return cid


def enregistrer(dossier, cid, nom, spec):
    """Ajoute la commande `nom` de la carte `cid` à assignations.yaml. Une commande que
    l'assistant y avait mise sur les mêmes entrées est remplacée (une entrée ne sert qu'à
    une commande). Retourne (nom final, noms remplacés)."""
    chemin, data = _lire(dossier)
    final, remplacees = _ajouter(data, cid, nom, spec)
    _ecrire(chemin, data)
    return final, remplacees


def avant_apres(dossier, cid, nom, spec):
    """Ce qu'enregistrer() ferait, sans rien écrire : (texte du fichier avant, ou None
    s'il n'existe pas ; texte après ; nom final ; noms remplacés)."""
    chemin, data = _lire(dossier)
    avant = None
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            avant = f.read()
    final, remplacees = _ajouter(data, cid, nom, spec)
    return avant, _texte(data), final, remplacees


def _ajouter(data, cid, nom, spec):
    instruments = data.setdefault("instruments", {})
    iid = f"assignations_{cid}"
    inst = instruments.setdefault(iid, {"label": f"Assignations ({cid})", "card": cid,
                                        "controls": {}})
    controls = inst.setdefault("controls", {})
    remplacees = [n for n, s_ in controls.items() if _entrees_de(s_) & _entrees_de(spec)
                  and se_chevauchent(_modes_spec(s_), _modes_spec(spec))]   # même mode
    for n in remplacees:
        del controls[n]
    final, k = nom, 2
    while final in controls:
        final, k = f"{nom}_{k}", k + 1
    controls[final] = spec
    return final, remplacees


def _entrees_de(spec):
    """Entrées utilisées par une commande (paramètres input, inputs, positions)."""
    out = set()
    if "input" in spec:
        out.add(int(spec["input"]))
    v = spec.get("inputs")
    out |= {int(k) for k in (v.keys() if isinstance(v, dict) else v or [])}
    out |= {int(x) for x in (spec.get("positions") or {}).values()}
    return out


def _lire(dossier):
    chemin = os.path.join(dossier, FICHIER)
    if not os.path.exists(chemin):
        return chemin, {}
    with open(chemin, encoding="utf-8") as f:
        return chemin, fmt.lire(yaml.safe_load(f) or {}, strict=False)


def _texte(data):
    return ENTETE + yaml.safe_dump(fmt.ecrire(data), allow_unicode=True, sort_keys=False,
                                   default_flow_style=False)


def _ecrire(chemin, data):
    with open(chemin + ".tmp", "w", encoding="utf-8") as f:
        f.write(_texte(data))
    os.replace(chemin + ".tmp", chemin)


def assignations(dossier, entrees, cid):
    """Commandes de assignations.yaml (écrites par l'assistant) qui utilisent ces entrées
    de la carte `cid` : [(instrument, nom)]. Les autres fichiers ne sont pas concernés."""
    _chemin, data = _lire(dossier)
    out = []
    for iid, inst in (data.get("instruments") or {}).items():
        if inst.get("card") != cid:
            continue
        for nom, spec in (inst.get("controls") or {}).items():
            if _entrees_de(spec) & set(entrees):
                out.append((iid, nom))
    return out


def supprimer(dossier, iid, nom):
    """Retire la commande `nom` de l'instrument `iid` de assignations.yaml (et l'instrument
    s'il n'a plus de commande). Retourne vrai si elle y était."""
    chemin, data = _lire(dossier)
    inst = (data.get("instruments") or {}).get(iid)
    if not inst or nom not in (inst.get("controls") or {}):
        return False
    del inst["controls"][nom]
    if not inst["controls"]:
        del data["instruments"][iid]
    _ecrire(chemin, data)
    return True


class Ligne:
    """Une commande d'une carte, dans un fichier du profil (liste des assignations)."""
    __slots__ = ("fichier", "instrument", "nom", "type", "entrees", "resume", "assistant", "axe",
                 "mode")

    def __init__(self, fichier, instrument, nom, type_, entrees, resume, assistant, axe=None):
        self.fichier, self.instrument, self.nom, self.type = fichier, instrument, nom, type_
        self.entrees, self.resume, self.assistant = entrees, resume, assistant
        self.axe = axe                    # manette (throttle_axis) : son axe, pas une entrée
        self.mode = None                  # carte à modes : « pilote », ou « radio, nav1 »


def _cibles(spec):
    """Ce que fait une commande, en clair : commandes X-Plane, datarefs, fonctions."""
    out = []

    def parcourir(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k in ("type", "label", "card"):
                    continue
                parcourir(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                parcourir(x)
        elif isinstance(v, str) and ("/" in v or "." in v) and " " not in v:
            if v not in out:
                out.append(v)
    parcourir(spec)
    return out


def resume(spec):
    """« commands : sim/radios/com1_standy_flip » : le type et ce que la commande fait."""
    if spec.get("type") == "modes" and isinstance(spec.get("changer"), dict):
        parts = []                           # « en radio : 7 → pilote, 4 → nav1 »
        for mode, table in spec["changer"].items():
            if isinstance(table, dict):
                parts.append(tr("en {mode} : {changements}").format(
                    mode=mode, changements=", ".join(f"{i} → {c}" for i, c in table.items())))
            else:
                parts.append(f"{mode} → {table}")
        return "; ".join(parts)
    cibles = _cibles(spec)
    texte = ", ".join(cibles[:3]) + (f" (+{len(cibles) - 3})" if len(cibles) > 3 else "")
    return texte or tr("(voir le fichier)")


def liste(dossier, cid, cockpit=None):
    """Toutes les commandes de la carte `cid` dans les fichiers du profil, triées par
    entrée : [Ligne]. `assistant` : écrite par l'assistant (assignations.yaml), donc
    modifiable ou supprimable depuis Pepit ; les autres sont écrites à la main. Avec le
    cockpit chargé, les entrées sont celles qu'il lit vraiment (tous les types)."""
    out = []
    try:
        fichiers = sorted(f for f in os.listdir(dossier) if f.endswith((".yaml", ".yml"))
                          and f != "materiel.yaml")
    except OSError:
        return out
    for f in fichiers:
        try:
            with open(os.path.join(dossier, f), encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
                data = fmt.lire(data, strict=False) if isinstance(data, dict) else {}
        except (OSError, yaml.YAMLError):
            continue
        for iid, inst in ((data.get("instruments") or {}) if isinstance(data, dict)
                          else {}).items():
            if not isinstance(inst, dict) or inst.get("card") != cid:
                continue
            controles = {}
            for nom, spec in (inst.get("controls") or {}).items():
                if isinstance(spec, dict) and spec.get("type") == "boitier":
                    from .boitier import BoitierError, developper
                    try:                         # le boîtier : chacune de ses commandes
                        controles.update({f"{nom}.{s}": v for s, v in developper(nom, spec).items()})
                    except BoitierError:
                        controles[nom] = spec
                else:
                    controles[nom] = spec
            for nom, spec in controles.items():
                if not isinstance(spec, dict):
                    continue
                ctrl = None
                if cockpit is not None and iid in cockpit.instruments:
                    ctrl = cockpit.instruments[iid].controls.get(nom)
                try:
                    entrees = sorted(getattr(ctrl, "indexes", None) or _entrees_de(spec))
                except (TypeError, ValueError):
                    entrees = []
                axe = spec.get("axis")
                ligne = Ligne(f, iid, nom, str(spec.get("type", "?")), entrees,
                              resume(spec), f == FICHIER, int(axe) if isinstance(axe, int) else None)
                m = _modes_spec(spec)
                ligne.mode = ", ".join(sorted(m)) if m else None
                out.append(ligne)
    out.sort(key=lambda l: (l.entrees[0] if l.entrees else 1 << 30, l.fichier, l.nom))
    return out


def apercu(nom, spec):
    """Le YAML de la commande, tel qu'il sera écrit (pour le montrer avant)."""
    return yaml.safe_dump({nom: fmt.ecrire_commande(spec)}, allow_unicode=True, sort_keys=False,
                          default_flow_style=False)


__all__ = ["construire", "carte_du_profil", "entrees_utilisees", "ajouter_carte",
           "enregistrer", "avant_apres", "apercu", "liste", "resume", "supprimer", "AssignError",
           "COMMANDE", "DATAREF", "FONCTION"]
