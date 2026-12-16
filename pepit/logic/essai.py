"""« Essayer » de l'assistant « Assigner une commande » : ce que ferait la commande qu'on
vient de régler, traduit en actions pour X-Plane. C'est l'utilisateur qui le demande
(bouton « Essayer ») ; la fenêtre ne fait qu'envoyer les actions.

Une action : ("cmd", commande) ou ("dref", dataref, valeur). `spec` est la commande telle
qu'elle sera écrite dans le profil, fonctions du dictionnaire déjà résolues.
"""

import time

from ..langues import tr, trn
from .sim_controls import cadence


def commandes(v):
    """Une commande ou une liste de commandes → liste (vide si rien)."""
    if not v:
        return []
    return [v] if isinstance(v, str) else [c for c in v if c]


def _envoyees(cmds):
    return trn("Commande envoyée : {commandes}", "Commandes envoyées : {commandes}",
               len(cmds)).format(commandes=", ".join(cmds))


def position(spec, label):
    """Écrire la valeur d'une position (« APPUYE », « ON »…) : (actions, message)."""
    v = spec["dataref_values"][label]
    return [("dref", spec["dataref"], v)], tr("Écrit : {dataref} = {valeur}").format(
        dataref=spec["dataref"], valeur=v)


def essayer(spec, on):
    """Ce que fait la commande, interrupteur sur ON (`on`) ou OFF : (actions, message)."""
    if spec["type"] == "commands":
        cmds = commandes(next(iter(spec["inputs"].values())))
        return [("cmd", c) for c in cmds], _envoyees(cmds)
    if spec["type"] == "switch":
        cmds = commandes(spec.get("command_on" if on else "command_off")
                         or spec.get("toggle_command"))
        if not cmds:
            return [], tr("Pas de commande pour cette position.")
        return [("cmd", c) for c in cmds], _envoyees(cmds)
    if spec["type"] == "selector":
        return position(spec, "ON" if on else "OFF")
    return [], tr("Rien à essayer pour un « {type} ».").format(type=spec["type"])


class Repetition:
    """Poussoir tenu enfoncé (`repeter:`) : la commande repart comme sur le vrai bouton,
    de plus en plus vite si `accelerer`. `prochaines(t)` dit ce qu'il faut envoyer."""

    def __init__(self, spec, debut=None):
        self.cmds = commandes(next(iter(spec["inputs"].values())))
        self.repeter = float(spec["repeter"])
        self.accelerer = spec.get("accelerer", True)
        self.debut = self.derniere = time.monotonic() if debut is None else debut
        self.envois = 1                         # l'appui lui-même

    def prochaines(self, t):
        pas = cadence(self.repeter, t - self.debut, self.accelerer)
        if pas is None or t - self.derniere < pas:
            return []
        self.derniere = t
        self.envois += 1
        return [("cmd", c) for c in self.cmds]
