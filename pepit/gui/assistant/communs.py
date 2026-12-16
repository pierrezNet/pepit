"""Constantes et petits outils partagés par les étapes de l'assistant."""

from PySide6.QtCore import QObject, Signal

from ... import langues
from ...langues import N_
from ...logic.catalogue import AVION, COMMANDE, DATAREF, FONCTION, PEPIT, XPLANE

REPERAGE_MAX = 60        # datarefs suivis au plus pendant un repérage (jamais tout l'avion)

CONSIGNES = {
    None: N_("Actionnez la commande du cockpit à assigner."),
    "interrupteur": N_("Interrupteur : basculez-le, puis dites dans quelle position il est"
                       " (ON ou OFF)."),
    "poussoir": N_("Poussoir : un appui bref suffit."),
    "encodeur": N_("Encodeur : tournez de quelques crans vers la droite (sens horaire)."),
    "selecteur": N_("Sélecteur : passez par toutes ses positions, dans l'ordre."),
}
ETIQUETTES = {FONCTION: N_("fonction"), COMMANDE: N_("commande"), DATAREF: N_("dataref")}
FILTRES = {PEPIT: N_("Pepit (dictionnaire, vérifié)"), AVION: N_("Avion"),
           XPLANE: N_("X-Plane (sim/…)")}
# clés de la logique (sorte reconnue : logic/learn ; origine : logic/catalogue), affichées
# telles quelles en français
SORTES = {"interrupteur": N_("interrupteur"), "poussoir": N_("poussoir"),
          "encodeur": N_("encodeur"), "selecteur": N_("selecteur")}
ORIGINES_AFFICHEES = {PEPIT: N_("Pepit"), AVION: N_("avion"), XPLANE: N_("X-Plane")}
AFFICHES = 60            # résultats montrés au plus



def _affiche(noms, cle):
    """Le nom affiché d'une clé (sorte, origine…) : traduit s'il est connu, sinon la clé."""
    return langues.tr(noms[cle]) if cle in noms else cle


def _usb(detected):
    """VID:PID d'une manette USB (toutes « JOYSTICK » : c'est sa puce qui la reconnaît),
    None pour une carte reconnue par son nom."""
    return detected.info.vid_pid if detected.type.key == "joystick" else None


class _Arrivee(QObject):
    """Résultats des lectures faites dans un fil (liste d'X-Plane, valeur en direct)."""
    catalogue = Signal(object, str)        # Catalogue, message d'erreur
    valeur = Signal(str, object)           # nom, valeur (ou texte d'erreur)
    releve = Signal(object, object)        # champ à remplir, valeur relevée (ou texte d'erreur)


def _court(v):
    """Valeur en peu de caractères (un tableau : ses premiers éléments)."""
    if isinstance(v, list):
        return "[" + ", ".join(_court(x) for x in v[:4]) + (", …]" if len(v) > 4 else "]")
    if isinstance(v, float):
        return f"{v:.3g}"
    return str(v)


def _nombre(v):
    return int(v) if float(v).is_integer() else float(v)
