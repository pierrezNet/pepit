"""Dictionnaire des fonctions : nom logique d'une fonction de l'avion → branchement simulateur.

Les profils d'avion désignent ce qu'ils pilotent par un nom logique (« transpondeur.code »,
« pa.mode.hdg », « volets.angle ») plutôt que par un dataref ou une commande. Le
dictionnaire dit comment chaque fonction s'obtient dans le simulateur :

- base : config/dictionnaire/<simulateur>.yaml (ex. xplane.yaml, datarefs et commandes
  standard d'X-Plane, valables pour tous les avions qui utilisent les systèmes standard) ;
- avion : section « fonctions: » d'un fichier du dossier de l'avion, qui ajoute ou
  remplace des fonctions (boutons propres à l'avion, ex. BAe 146 de Thranda).

Une entrée :

    transpondeur.mode:
      description: mode du transpondeur
      dataref: sim/cockpit2/radios/actuators/transponder_mode
      valeurs: {"OFF": 0, STBY: 1, "ON": 2, ALT: 3}
      verifie: 2026-11-14, Boeing 737-800 Laminar

Champs de branchement : dataref, valeurs, commande, commande_on, commande_off, bascule,
etat, etat_on, echelle, commande_plus, commande_moins (une molette : sens horaire, sens
inverse), acceleration (une molette qui accélère quand on tourne vite). Champs de
documentation (ignorés par le moteur) : description, unite, verifie.

Deux usages dans un profil :
- « fonction: transpondeur.mode » sur une commande : les champs de branchement de l'entrée
  deviennent ses paramètres (dataref, dataref_values…), sauf ceux que la commande donne
  elle-même ;
- un nom logique à la place d'un dataref ou d'une commande (« dataref: volets.angle »,
  « 25: pa.mode.hdg » dans les poussoirs, « HDG SEL: pa.mode.hdg.voyant » dans les
  voyants). Un nom qui contient « / » est un vrai dataref ou une vraie commande : il est
  gardé tel quel.
"""

import difflib
import os
from pathlib import Path

import yaml

from ..chemins import FOURNI
from ..langues import tr

DICTIONARY_DIR = FOURNI / "dictionnaire"            # fourni avec le programme

# champ du dictionnaire → paramètre de la commande, pour « fonction: »
FIELD_TO_PARAM = {
    "dataref": "dataref", "valeurs": "dataref_values", "commande_on": "command_on",
    "commande_off": "command_off", "bascule": "toggle_command", "etat": "state_dataref",
    "etat_on": "state_on", "echelle": "scale",
    "commande_plus": "command_up", "commande_moins": "command_down", "acceleration": "accel",
}
BINDING_FIELDS = set(FIELD_TO_PARAM) | {"commande"}
DOC_FIELDS = {"description", "unite", "verifie"}

# paramètres qui attendent un dataref ou une commande : un nom logique y est résolu
DATAREF_PARAMS = {"dataref", "state_dataref", "mach_dataref", "blank_unless", "source",
                  "alimentation", "bouton_mode", "bouton_portee", "bouton_tilt"}
DATAREF_LIST_PARAMS = {"datarefs"}          # liste de datarefs (manette des gaz → moteurs)
COMMAND_PARAMS = {"command_on", "command_off", "toggle_command", "command_up", "command_down"}
# commandes dont un paramètre est un tableau {nom: commande ou dataref}
TABLES = {"commands": ("inputs", "commande"), "keypad": ("keys", "commande"),
          "sim_leds": ("leds", "dataref"), "iocp_outputs": ("variables", "dataref"),
          "iocp_inputs": ("entrees", "commande"), "lcd_text": ("valeurs", "dataref")}


class DictionaryError(ValueError):
    pass


def is_logical(name):
    return isinstance(name, str) and "/" not in name


def load_base(simulator, folder=DICTIONARY_DIR):
    """Fonctions de base d'un simulateur ({} si son dictionnaire n'existe pas)."""
    path = Path(folder) / f"{simulator}.yaml"
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return check(data.get("fonctions") or {}, os.path.basename(path))


def check(functions, where):
    """Vérifie les entrées : {nom: {champ: valeur}} avec au moins un champ de branchement."""
    out = {}
    for name, entry in functions.items():
        if not isinstance(entry, dict):
            raise DictionaryError(tr("{ou} : fonction « {fonction} » : il faut des champs"
                                     " (dataref, commande…)").format(ou=where, fonction=name))
        unknown = set(entry) - BINDING_FIELDS - DOC_FIELDS
        if unknown:
            raise DictionaryError(tr("{ou} : fonction « {fonction} » : champs inconnus"
                                     " {inconnus} (connus : {connus})").format(
                ou=where, fonction=name, inconnus=sorted(unknown),
                connus=sorted(BINDING_FIELDS | DOC_FIELDS)))
        if not set(entry) & BINDING_FIELDS:
            raise DictionaryError(tr("{ou} : fonction « {fonction} » sans dataref ni commande")
                                  .format(ou=where, fonction=name))
        out[str(name)] = dict(entry)
    return out


class Dictionary:
    def __init__(self, functions=None, origin=None):
        self.functions = dict(functions or {})
        self.origin = dict(origin or {})       # nom → fichier d'où vient l'entrée

    def extend(self, functions, where):
        for name, entry in check(functions, where).items():
            self.functions[name] = entry
            self.origin[name] = where

    def entry(self, name, where):
        if name not in self.functions:
            close = difflib.get_close_matches(name, self.functions, n=3)
            if close:
                raise DictionaryError(tr("{ou} : fonction « {fonction} » absente du dictionnaire"
                                         " (vouliez-vous {proches} ?)").format(
                    ou=where, fonction=name, proches=", ".join(close)))
            raise DictionaryError(tr("{ou} : fonction « {fonction} » absente du dictionnaire")
                                  .format(ou=where, fonction=name))
        return self.functions[name]

    def field(self, name, field, where):
        """Dataref ou commande d'une fonction, pour un paramètre qui n'attend que cela."""
        entry = self.entry(name, where)
        if field not in entry:
            kinds = ", ".join(sorted(set(entry) & BINDING_FIELDS))
            raise DictionaryError(tr("{ou} : fonction « {fonction} » : pas de {champ} ici"
                                     " (elle a : {champs})").format(ou=where, fonction=name,
                                                                     champ=field, champs=kinds))
        return entry[field]

    # ------------------------------------------------------------ résolution d'un contrôle
    def resolve(self, spec, where):
        """Paramètres d'une commande du profil → mêmes paramètres, noms logiques résolus."""
        spec = dict(spec)
        function = spec.pop("fonction", None)
        if function is not None:
            entry = self.entry(function, where)
            if "commande" in entry and not set(entry) & set(FIELD_TO_PARAM):
                raise DictionaryError(tr("{ou} : fonction « {fonction} » est une simple"
                                         " commande : la citer dans un poussoir ou commande_on")
                                      .format(ou=where, fonction=function))
            for field, param in FIELD_TO_PARAM.items():
                if field in entry and param not in spec:
                    spec[param] = entry[field]
        for param in DATAREF_PARAMS:
            if is_logical(spec.get(param)):
                spec[param] = self.field(spec[param], "dataref", f"{where}.{param}")
        for param in DATAREF_LIST_PARAMS:
            if isinstance(spec.get(param), list):
                spec[param] = [self.field(v, "dataref", f"{where}.{param}") if is_logical(v) else v
                               for v in spec[param]]
        for param in COMMAND_PARAMS:
            if is_logical(spec.get(param)):
                spec[param] = self.field(spec[param], "commande", f"{where}.{param}")
            elif isinstance(spec.get(param), list):      # plusieurs commandes : chacune
                spec[param] = [self.field(v, "commande", f"{where}.{param}") if is_logical(v)
                               else v for v in spec[param]]
        table = TABLES.get(spec.get("type"))
        if table is not None and isinstance(spec.get(table[0]), dict):
            key, field = table
            def un(v, ou):
                return self.field(v, field, ou) if is_logical(v) else v
            if spec.get("type") == "lcd_text":     # l'échelle de la fonction, si la commande
                echelles = dict(spec.get("echelles") or {})   # n'en donne pas (kHz → MHz)
                for k, v in spec[key].items():
                    if is_logical(v) and k not in echelles and "echelle" in self.functions.get(v, {}):
                        echelles[k] = self.functions[v]["echelle"]
                if echelles:
                    spec["echelles"] = echelles
            spec[key] = {k: ([un(x, f"{where}.{key}.{k}") for x in v] if isinstance(v, list)
                             else un(v, f"{where}.{key}.{k}"))       # encodeur : deux commandes
                         for k, v in spec[key].items()}
        return spec

    # ------------------------------------------------------------ vérification
    def absents(self, commandes, datarefs, filter_text=""):
        """Les commandes et datarefs des fonctions qui n'existent pas dans le simulateur
        (`commandes`, `datarefs` : ensembles de noms qu'il connaît) : [(fonction, champ,
        nom)]. Les fonctions d'un avion manquent quand cet avion n'est pas chargé."""
        wanted = filter_text.casefold()
        out = []
        for name in sorted(self.functions):
            if wanted and wanted not in name.casefold():
                continue
            entry = self.functions[name]
            for field in ("commande", "commande_on", "commande_off", "bascule",
                          "commande_plus", "commande_moins"):
                if isinstance(entry.get(field), str) and entry[field] not in commandes:
                    out.append((name, field, entry[field]))
            for field in ("dataref", "etat"):
                ref = entry.get(field)
                if isinstance(ref, str) and ref.split("[", 1)[0] not in datarefs:
                    out.append((name, field, ref))
        return out

    # ------------------------------------------------------------ consultation
    def describe(self, filter_text=""):
        """Lignes lisibles, une fonction par bloc, triées par nom ; `filter_text` restreint
        aux fonctions dont le nom ou la description le contient."""
        wanted = filter_text.casefold()
        lines = []
        for name in sorted(self.functions):
            entry = self.functions[name]
            if wanted and wanted not in name.casefold() \
                    and wanted not in str(entry.get("description", "")).casefold():
                continue
            head = name + (f"  ({entry['unite']})" if entry.get("unite") else "")
            lines.append(head)
            if entry.get("description"):
                lines.append(f"    {entry['description']}")
            for field in ("dataref", "valeurs", "commande", "commande_on", "commande_off",
                          "bascule", "etat", "etat_on", "echelle", "commande_plus",
                          "commande_moins", "acceleration"):
                if field in entry:
                    lines.append(f"    {field:<14} {entry[field]}")
            origin = self.origin.get(name, "")
            lines.append(f"    source         {origin}"
                         + (tr(" ; vérifié {date}").format(date=entry['verifie'])
                            if entry.get("verifie") else ""))
        return lines
