"""Ce qu'X-Plane expose, par son API web locale (X-Plane 12.1 et suivants, port 8086) :
la liste des commandes (nom, description) et des datarefs (nom, type, modifiable), et la
valeur d'un dataref choisi.

Les listes ne lisent que des noms : aucun code de l'avion n'est exécuté (lire la valeur
d'un dataref d'un avion appelle son plugin, et un relevé en masse a pu faire planter le
BAe 146, le 2026-12-01). On ne lit donc la valeur que d'un dataref à la fois, à la demande.
"""

import json
import urllib.parse
import urllib.request

from ..langues import tr

TIMEOUT = 5.0


def _get(host, port, path):
    with urllib.request.urlopen(f"http://{host}:{port}/api{path}", timeout=TIMEOUT) as r:
        return json.load(r)


def lister(host="127.0.0.1", port=8086):
    """(commandes, datarefs) : [{name, description}], [{name, value_type, is_writable}].
    Lève OSError si X-Plane ne répond pas."""
    try:
        commandes = _get(host, port, "/v2/commands")["data"]
        datarefs = _get(host, port, "/v2/datarefs")["data"]
    except (ValueError, KeyError) as e:
        raise OSError(tr("réponse inattendue d'X-Plane : {erreur}").format(erreur=e)) from None
    return commandes, datarefs


def valeur(name, host="127.0.0.1", port=8086):
    """Valeur actuelle d'un seul dataref (« nom » ou « nom[i] »). Lève OSError."""
    base, index = name, None
    if name.endswith("]") and "[" in name:
        base, index = name[:-1].split("[", 1)
        index = int(index)
    try:
        found = _get(host, port, "/v2/datarefs?filter[name]=" + urllib.parse.quote(base))["data"]
        if not found:
            raise OSError(tr("dataref inconnu : {nom}").format(nom=base))
        v = _get(host, port, f"/v2/datarefs/{found[0]['id']}/value")["data"]
    except (ValueError, KeyError) as e:
        raise OSError(tr("réponse inattendue d'X-Plane : {erreur}").format(erreur=e)) from None
    if index is not None and isinstance(v, list):
        return v[index] if index < len(v) else None
    return v
