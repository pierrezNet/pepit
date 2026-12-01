"""Écrire la configuration d'une commande assignée avec l'assistant (page Cartes), pour
qu'il n'y ait pas de YAML à écrire à la main.

La commande va dans `assignations.yaml` du dossier de l'avion, dans un instrument par
carte (« assignations_io32 ») ; le fichier reste un YAML ordinaire, qu'on peut ouvrir et
compléter. Une carte absente de config/materiel.yaml y est ajoutée.

Correspondance entre la commande reconnue (logic/learn.py) et le type de commande :

- poussoir → `commands` (une commande X-Plane à chaque appui) ;
- interrupteur → `switch` (commandes on / off, ou fonction du dictionnaire), ou
  `selector` à une position quand il écrit une valeur (dataref) ;
- sélecteur → `selector` (une valeur par position) ;
- encodeur → `encoder` (une valeur qui monte ou descend).
"""

import os
import re

import yaml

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


def construire(detection, cible, options=None, card_active_level=1):
    """(nom proposé, paramètres YAML) de la commande. `cible` : catalogue.Element ;
    `options` : commande_off, valeur_on, valeur_off (interrupteur sur un dataref),
    libelles, defaut, valeurs (sélecteur), min, max, pas, boucle (encodeur)."""
    o = dict(options or {})
    kind, inputs = detection.kind, list(detection.inputs)
    nom = o.get("nom") or nom_court(cible.name)
    invert = detection.active_level != card_active_level   # actionné = entrée au repos électrique
    if kind == "poussoir":
        if not cible.is_command:
            raise AssignError("un poussoir envoie une commande : choisir une commande")
        return nom, {"type": "commands", "inputs": {inputs[0]: cible.name}}
    if kind == "interrupteur":
        if cible.is_switch_function:
            spec = {"type": "switch", "input": inputs[0], "fonction": cible.name}
        elif cible.is_command:
            spec = {"type": "switch", "input": inputs[0], "command_on": cible.name}
            if o.get("commande_off"):
                spec["command_off"] = o["commande_off"]
        elif cible.is_writable_value:
            spec = {"type": "selector", "positions": {"ON": inputs[0]}, "default": "OFF",
                    "dataref": cible.name,
                    "dataref_values": {"ON": o.get("valeur_on", 1), "OFF": o.get("valeur_off", 0)}}
        else:
            raise AssignError("rien à écrire pour cet élément")
        if invert and spec["type"] == "switch":
            spec["invert"] = True
        return nom, spec
    if kind == "selecteur":
        if not cible.is_writable_value:
            raise AssignError("un sélecteur écrit une valeur : choisir un dataref")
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
        if not cible.is_writable_value:
            raise AssignError("un encodeur fait varier une valeur : choisir un dataref")
        spec = {"type": "encoder", "inputs": inputs[:2], "dataref": cible.name,
                "min": o.get("min", 0), "max": o.get("max", 100), "step": o.get("pas", 1)}
        if o.get("boucle"):
            spec["wrap"] = True
        return nom, spec
    raise AssignError(f"type de commande inconnu : {kind}")


# ---------------------------------------------------------------- cartes du profil
def carte_du_profil(cockpit, product, usb_port):
    """Nom de la carte de config/materiel.yaml qui correspond à la carte physique, ou None."""
    for cid, spec in cockpit.cards.items():
        if spec.product == product and (spec.usb_port is None or spec.usb_port == usb_port):
            return cid
    return None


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


def ajouter_carte(materiel, product, usb_port, existantes):
    """Ajoute la carte à config/materiel.yaml (texte ajouté à la fin, commentaires gardés).
    Retourne son nom."""
    base = re.sub(r"[^a-z0-9]+", "_", product.lower()).strip("_") or "carte"
    cid, n = base, 2
    while cid in existantes:
        cid, n = f"{base}_{n}", n + 1
    with open(materiel, encoding="utf-8") as f:
        texte = f.read()
    if not texte.endswith("\n"):
        texte += "\n"
    texte += (f"  {cid}:\n    product: {yaml.safe_dump(product).strip().splitlines()[0]}"
              f"          # ajoutée par l'assistant de la page Cartes\n"
              f"    usb_port: \"{usb_port}\"\n")
    with open(materiel + ".tmp", "w", encoding="utf-8") as f:
        f.write(texte)
    os.replace(materiel + ".tmp", materiel)
    return cid


def enregistrer(dossier, cid, nom, spec):
    """Ajoute (ou remplace) la commande `nom` de la carte `cid` dans assignations.yaml.
    Retourne le nom final (un suffixe est ajouté s'il est déjà pris par autre chose)."""
    chemin = os.path.join(dossier, FICHIER)
    data = {}
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    instruments = data.setdefault("instruments", {})
    iid = f"assignations_{cid}"
    inst = instruments.setdefault(iid, {"label": f"Assignations ({cid})", "card": cid,
                                        "controls": {}})
    controls = inst.setdefault("controls", {})
    final, n = nom, 2
    while final in controls and controls[final] != spec:
        final, n = f"{nom}_{n}", n + 1
    controls[final] = spec
    with open(chemin + ".tmp", "w", encoding="utf-8") as f:
        f.write(ENTETE)
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, default_flow_style=False)
    os.replace(chemin + ".tmp", chemin)
    return final


def apercu(nom, spec):
    """Le YAML de la commande, tel qu'il sera écrit (pour le montrer avant)."""
    return yaml.safe_dump({nom: spec}, allow_unicode=True, sort_keys=False,
                          default_flow_style=False)


__all__ = ["construire", "carte_du_profil", "entrees_utilisees", "ajouter_carte",
           "enregistrer", "apercu", "AssignError", "COMMANDE", "DATAREF", "FONCTION"]
