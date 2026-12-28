"""Le format des profils : les noms écrits dans les YAML, en un seul endroit.

Les fichiers parlent français (« type: encodeur », « commande_plus: … »), avec les noms du
dictionnaire des fonctions ; le code garde les siens (Encoder, command_up). Les tables
d'ici font le passage, et servent à trois choses :

- `lire` : un fichier → les noms du code, en refusant toute clé inconnue, avec le nom à
  écrire (« command_on » s'écrit « commande_on ») ou le plus proche (faute de frappe) ;
- `ecrire` : l'inverse, pour ce que l'assistant enregistre ;
- logic/conversion.py : les profils d'avant le format 1. Leurs noms étaient ceux du code.

Changer un nom écrit dans les profils, c'est changer FORMAT, et dire dans conversion.py
comment passer de l'ancien au nouveau.
"""

import difflib
import inspect

from ..langues import tr

FORMAT = 1               # « format: 1 » en tête de chaque fichier d'un profil

# nom du code → nom dans les fichiers (seulement ceux qui diffèrent)
SECTIONS = {"cards": "cartes"}
CARTE = {"product": "produit", "usb_port": "port_usb"}
INSTRUMENT = {"card": "carte", "controls": "commandes", "label": "libelle"}
SIM = {"host": "adresse", "web_port": "port_web"}
TYPES = {
    "switch": "interrupteur", "selector": "selecteur", "encoder": "encodeur",
    "speed_encoder": "encodeur_vitesse", "commands": "poussoir", "keypad": "clavier",
    "octal_digits": "roue_codeuse", "sim_leds": "voyant", "gauge": "jauge",
    "lever_axis": "levier", "throttle_axis": "manette_gaz", "radio_panel": "panneau_radio",
    "annunciator_panel": "panneau_annonces", "cdu_screen": "ecran_cdu",
    "ufmc_screen": "ecran_cdu", "lcd_text": "ecran_lcd", "weather_radar": "radar_meteo",
    "dme_indicator": "dme", "rj_autopilot": "pilote_auto_rj", "iocp_outputs": "iocp_sortie",
    "iocp_inputs": "iocp_entree", "iocp_lookup": "iocp_page",
}
# l'écran d'un CDU : un seul type dans les fichiers, `source` dit qui publie l'écran
SOURCES_CDU = {"xplane": "cdu_screen", "ufmc": "ufmc_screen"}
REGLAGES = {
    # noms du dictionnaire des fonctions
    "command_on": "commande_on", "command_off": "commande_off", "command_up": "commande_plus",
    "command_down": "commande_moins", "toggle_command": "bascule", "accel": "acceleration",
    "state_dataref": "etat", "state_on": "etat_on", "dataref_values": "valeurs",
    "scale": "echelle",
    # entrées et boutons
    "input": "entree", "inputs": "entrees", "keys": "touches", "buttons": "boutons",
    "level": "niveau", "button_level": "niveau", "accelerer": "acceleration",
    "toggle_input": "entree_bascule",
    "toggle_level": "niveau_bascule", "invert": "inverse", "delay": "delai",
    "default": "defaut",
    # encodeurs, axes, jauges
    "step": "pas", "wrap": "boucle", "initial": "depart", "initial_ias": "ias_depart",
    "initial_mach": "mach_depart", "altitude_from": "altitude_de", "axis": "axe",
    "gauge": "jauge", "rest": "repos",
    # afficheurs et voyants
    "display": "afficheur", "led": "voyant", "leading_zeros": "zeros_devant",
    "min_digits": "chiffres_min", "blank_when": "eteint_si", "blank_unless": "allume_si",
    # panneau radio
    "outer": "molette_externe", "inner": "molette_interne", "transfer": "echange",
    "power": "alimentation", "power_on": "alimentation_on",
    # pilote automatique du RJ, DME, CDU
    "fd_left": "fd_gauche", "fd_right": "fd_droit", "at_arm": "at_arme",
    "disengage": "desengager", "channel": "canal", "self_test": "autotest",
    "backlight": "retroeclairage", "side": "cote",
}
SOURCE_RADIO = {"inputs": "entrees", "standby": "attente", "flip": "echange",
                "scale": "echelle", "coarse": "grossier", "fine": "fin", "decimals": "decimales"}
BOITIER = {"turn": "tourner", "push": "pousser", "accel": "acceleration"}

SECTIONS_CONNUES = ("cards", "instruments", "sim", "fonctions", "cadrans", "partage")
# « partage: » (facultatif) : d'où vient le profil. Pepit ne s'en sert pas encore ; une clé
# de plus y est acceptée, pour qu'un profil publié par un Pepit plus récent s'ouvre ici.
PARTAGE = ("auteur", "licence", "origine", "version")
CARTE_CONNUES = ("product", "usb_port", "port", "usb", "vitesse", "ecran", "programme")
INSTRUMENT_CONNUES = ("card", "controls", "label")
SIM_CONNUES = ("type", "host", "port", "web_port", "avion")
BOITIER_CONNUES = ("encodeurs", "modes", "ecran", "valeurs", "echelles", "leds", "transitions")


class FormatError(ValueError):
    """`noms` : les clés emboîtées qui mènent à la faute, pour en retrouver la ligne."""

    def __init__(self, message, noms=()):
        super().__init__(message)
        self.noms = tuple(noms)


class Releve(list):
    """À la place de `strict=True` : les fautes (FormatError) y sont gardées, la lecture
    continue. L'éditeur les montre toutes d'un coup."""

    def __bool__(self):
        return True


def _refuser(strict, message, noms):
    if not isinstance(strict, Releve):
        raise FormatError(message, noms)
    strict.append(FormatError(message, noms))


# ---------------------------------------------------------------- ce que chaque type accepte
def _parametres(classe):
    vus = []
    for c in classe.__mro__:
        if "__init__" in vars(c) and c is not object:
            vus += [n for n, p in inspect.signature(c.__init__).parameters.items()
                    if p.kind is not p.VAR_KEYWORD and n not in vus]
    return tuple(n for n in vus if n not in ("self", "name", "indexes"))


_REGLAGES_DE = {}


def reglages_de(type_):
    """Les réglages (noms du code) d'un type de commande, ou None si le type est inconnu."""
    if type_ == "boitier":
        return BOITIER_CONNUES
    if type_ not in _REGLAGES_DE:
        from .controls import types
        classe = types().get(type_)
        if classe is None:
            return None
        _REGLAGES_DE[type_] = _parametres(classe) + ("fonction", "mode")
    return _REGLAGES_DE[type_]


def _reglages_source():
    from .radio_panel import Source
    return tuple(n for n in _parametres(Source))


def nom_type(type_):
    """Un type du code, tel qu'il s'écrit dans les fichiers."""
    return TYPES.get(type_, type_)


def nom_reglage(nom):
    return REGLAGES.get(nom, nom)


def types_connus():
    from .controls import types
    return sorted({nom_type(t) for t in types()} | {"boitier"})


# ---------------------------------------------------------------- fichier → code
def _cles(table, connues):
    """{nom dans les fichiers: nom du code}"""
    return {table.get(n, n): n for n in connues}


def _traduire(d, table, connues, ou, noms, strict):
    cles = _cles(table, connues)
    out = {}
    for k, v in d.items():
        if k in cles:
            out[cles[k]] = v
        elif strict:
            _refuser(strict, _inconnue(k, table, cles, ou), noms + (k,))
        else:
            out[k] = v
    return out


def _inconnue(cle, table, cles, ou):
    proches = difflib.get_close_matches(str(cle), cles, n=1, cutoff=0.6)
    if cle in table and table[cle] in cles:
        texte = tr("« {ancien} » s'écrit « {nouveau} »").format(ancien=cle, nouveau=table[cle])
    elif proches:
        texte = tr("« {cle} » inconnu ; vouliez-vous dire « {proche} » ?").format(
            cle=cle, proche=proches[0])
    else:
        texte = tr("« {cle} » inconnu (connus : {connus})").format(
            cle=cle, connus=", ".join(sorted(cles)))
    return tr("{ou} : {texte}").format(ou=ou, texte=texte) if ou else texte


def lire(data, strict=True):
    """Le contenu d'un fichier, avec les noms du code et sans `format`. `strict` : refuse
    (FormatError) un format plus récent, une clé ou un type inconnus ; sinon les laisse
    passer (lecture légère, ou fichier que config.load signalera)."""
    if strict:
        try:
            verifier_format(data.get("format", FORMAT))
        except FormatError as e:
            _refuser(strict, str(e), e.noms)
    data = {k: v for k, v in data.items() if k != "format"}
    data = _traduire(data, SECTIONS, SECTIONS_CONNUES, "", (), strict)
    if strict and not isinstance(data.get("partage") or {}, dict):
        _refuser(strict, tr("partage : des clés sont attendues ({connues})").format(
            connues=", ".join(PARTAGE)), ("partage",))
    if isinstance(data.get("cards"), dict):
        data["cards"] = {
            cid: _traduire(c, CARTE, CARTE_CONNUES, tr("carte {carte}").format(carte=cid),
                           ("cartes", cid), strict) if isinstance(c, dict) else c
            for cid, c in data["cards"].items()}
    if isinstance(data.get("sim"), dict):
        data["sim"] = _traduire(data["sim"], SIM, SIM_CONNUES, "sim", ("sim",), strict)
    if isinstance(data.get("instruments"), dict):
        data["instruments"] = {iid: _lire_instrument(iid, inst, strict)
                               for iid, inst in data["instruments"].items()}
    return data


def verifier_format(n):
    if type(n) is not int or n < 1:
        raise FormatError(tr("format : un nombre est attendu (format: {format})").format(
            format=FORMAT), ("format",))
    if n > FORMAT:
        raise FormatError(tr("ce fichier est au format {n}, plus récent que ce Pepit (format"
                             " {format}) : mettez Pepit à jour").format(n=n, format=FORMAT),
                          ("format",))


def _lire_instrument(iid, inst, strict):
    if not isinstance(inst, dict):
        return inst
    inst = _traduire(inst, INSTRUMENT, INSTRUMENT_CONNUES, iid, ("instruments", iid), strict)
    if isinstance(inst.get("controls"), dict):
        inst["controls"] = {
            nom: lire_commande(spec, f"{iid}.{nom}", ("instruments", iid, "commandes", nom),
                               strict)
            for nom, spec in inst["controls"].items()}
    return inst


def lire_commande(spec, ou="", noms=(), strict=True):
    """Une commande d'un fichier (« type: encodeur »…) avec les noms du code."""
    if not isinstance(spec, dict):
        return spec
    spec = dict(spec)
    ecrit = spec.get("type")
    type_ = _type_du_code(spec, ou, noms, strict)
    connus = reglages_de(type_)
    if connus is None:
        return spec
    spec["type"] = type_
    table = BOITIER if type_ == "boitier" else REGLAGES
    if strict and ecrit == "ecran_cdu":
        connus += ("source",)
    spec = _traduire(spec, table, connus + ("type",), ou, noms, strict)
    if type_ == "radio_panel" and isinstance(spec.get("sources"), dict):
        spec["sources"] = {
            s: _traduire(v, SOURCE_RADIO, _reglages_source(), f"{ou}.sources.{s}",
                         noms + ("sources", s), strict) if isinstance(v, dict) else v
            for s, v in spec["sources"].items()}
    if type_ == "boitier" and isinstance(spec.get("modes"), dict):
        spec["modes"] = {
            m: {e: _traduire(a, BOITIER, tuple(BOITIER), f"{ou}.modes.{m}.{e}",
                             noms + ("modes", m, e), strict) if isinstance(a, dict) else a
                for e, a in encs.items()} if isinstance(encs, dict) else encs
            for m, encs in spec["modes"].items()}
    return spec


def _type_du_code(spec, ou, noms, strict):
    """Le type du code ; retire `source` d'un écran de CDU (elle est dans le type)."""
    ecrit = spec.get("type")
    if ecrit == "ecran_cdu":
        source = spec.pop("source", "xplane")
        if source not in SOURCES_CDU and strict:
            _refuser(strict, tr("{ou} : source « {source} » inconnue (connues : {connues})")
                     .format(ou=ou, source=source, connues=", ".join(SOURCES_CDU)),
                     noms + ("source",))
        return SOURCES_CDU.get(source, "cdu_screen")
    for code, fichier in TYPES.items():
        if ecrit == fichier:
            return code
    if ecrit in TYPES and strict:
        _refuser(strict, tr("{ou} : « type: {ancien} » s'écrit « type: {nouveau} »").format(
            ou=ou, ancien=ecrit, nouveau=TYPES[ecrit]), noms + ("type",))
        return ecrit
    if strict and reglages_de(ecrit) is None:
        connus = types_connus()
        proches = difflib.get_close_matches(str(ecrit), connus, n=1, cutoff=0.6)
        _refuser(
            strict,
            tr("{ou} : type « {type} » inconnu ; vouliez-vous dire « {proche} » ?").format(
                ou=ou, type=ecrit, proche=proches[0]) if proches else
            tr("{ou} : type « {type} » inconnu (connus : {connus})").format(
                ou=ou, type=ecrit, connus=", ".join(connus)), noms + ("type",))
    return ecrit


# ---------------------------------------------------------------- code → fichier
def _renommer(d, table):
    return {table.get(k, k): v for k, v in d.items()}


def ecrire_commande(spec):
    """Une commande avec les noms des fichiers (l'inverse de lire_commande)."""
    if not isinstance(spec, dict):
        return spec
    type_ = spec.get("type")
    connus = reglages_de(type_) or ()
    table = BOITIER if type_ == "boitier" else {k: v for k, v in REGLAGES.items() if k in connus}
    out = _renommer(spec, table)
    if "type" in out:
        out["type"] = nom_type(type_)
    if type_ == "ufmc_screen":
        out = {"type": out.pop("type"), "source": "ufmc", **out}
    if type_ == "radio_panel" and isinstance(out.get("sources"), dict):
        out["sources"] = {s: _renommer(v, SOURCE_RADIO) if isinstance(v, dict) else v
                          for s, v in out["sources"].items()}
    if type_ == "boitier" and isinstance(out.get("modes"), dict):
        out["modes"] = {m: {e: _renommer(a, BOITIER) if isinstance(a, dict) else a
                            for e, a in encs.items()} if isinstance(encs, dict) else encs
                        for m, encs in out["modes"].items()}
    return out


def ecrire(data):
    """Un fichier entier, `format` en tête (l'inverse de lire)."""
    data = _renommer(data, SECTIONS)
    if isinstance(data.get("cartes"), dict):
        data["cartes"] = {c: _renommer(v, CARTE) if isinstance(v, dict) else v
                          for c, v in data["cartes"].items()}
    if isinstance(data.get("sim"), dict):
        data["sim"] = _renommer(data["sim"], SIM)
    if isinstance(data.get("instruments"), dict):
        out = {}
        for iid, inst in data["instruments"].items():
            if isinstance(inst, dict):
                inst = _renommer(inst, INSTRUMENT)
                if isinstance(inst.get("commandes"), dict):
                    inst["commandes"] = {n: ecrire_commande(s)
                                         for n, s in inst["commandes"].items()}
            out[iid] = inst
        data["instruments"] = out
    return {"format": FORMAT, **data}
