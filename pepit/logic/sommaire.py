"""Sommaire de la page Simulateur : les instruments du profil, rangés par groupe, chacun avec
l'état de sa carte (une pastille) et une ligne qui dit sur quel matériel il s'affiche.

Rien à déclarer dans le YAML : le groupe se déduit des types de commandes de l'instrument,
le matériel du produit de sa carte. Sans Qt : la page ne fait qu'afficher ces lignes.
"""

import re
from dataclasses import dataclass, replace

from .. import langues
from ..hw import cards
from ..langues import N_, tr

# groupes, dans l'ordre de la liste ; un instrument va dans le premier qui le concerne
ECRANS = N_("Écrans")             # le texte brut sert de clé : traduit à l'affichage
COMMANDES = N_("Commandes")
AFFICHEURS = N_("Jauges et afficheurs")
GROUPES = (ECRANS, COMMANDES, AFFICHEURS)
TYPES = {
    ECRANS: {"annunciator_panel", "weather_radar", "cdu_screen", "ufmc_screen",
             "gns430", "planche"},
    AFFICHEURS: {"gauge", "iocp_outputs", "iocp_lookup", "dme_indicator"},
}

# état de la carte -> pastille
OK, ATTENTE, ABSENTE = "ok", "attente", "absente"

# matériel décrit par son protocole quand le nom du produit ne dit rien (« WEB », « SERIE »)
PAR_PROTOCOLE = {
    "web": N_("tablette wifi"),
    "ecran": N_("écran du PC"),
    "ecran_reseau": N_("écran wifi (ESP32)"),
    "iocp": N_("carte wifi"),
    "serie": N_("carte USB série"),
    "iocp_serie": N_("carte IOCP par USB"),
}
# premier mot de l'état d'une carte (texte du moteur, logic/engine.py), montré tel quel
RAISONS = (N_("non trouvée"), N_("erreur"), N_("perdue"))


@dataclass(frozen=True)
class Ligne:
    id: str              # instrument
    groupe: str
    nom: str             # libellé sans sa précision entre parenthèses
    detail: str          # matériel, et ce qui ne va pas
    etat: str            # OK, ATTENTE ou ABSENTE
    infobulle: str


def groupe(instrument):
    types = {c.type for c in instrument.controls.values()}
    for g in (ECRANS, AFFICHEURS):
        if types & TYPES[g]:
            return g
    return COMMANDES


def nom_court(label):
    """« Carburant (afficheur wifi) » → « Carburant » ; le reste du libellé est gardé tel quel."""
    court = re.sub(r"\s*\([^()]*\)\s*$", "", label).strip()
    return court or label


def materiel(product):
    t = cards.classify(product)
    if t.protocol in PAR_PROTOCOLE:
        return langues.tr(PAR_PROTOCOLE[t.protocol])
    if t is cards.UNKNOWN:
        return product
    return t.label.split(" (")[0]


def etat(statut):
    """Texte d'état d'une carte (moteur) → OK, ATTENTE ou ABSENTE."""
    s = statut or "non trouvée"
    if s.startswith("connectée"):
        return ATTENTE if "échouée" in s else OK
    if s.startswith("en attente"):
        return ATTENTE
    return ABSENTE


def _raison(statut, e):
    """Ce qui ne va pas, en quelques mots (le détail est dans l'infobulle)."""
    if e == OK:
        return ""
    s = statut or "non trouvée"
    if s.startswith("en attente"):
        return tr("en attente")
    if "échouée" in s:
        return tr("bus en erreur")
    return langues.tr(s.split(" :")[0].split(" (")[0])    # « non trouvée », « erreur », « perdue »


def lignes(cockpit, statuts, affiche=None):
    """Les instruments du profil, groupe par groupe (ordre du profil dans un groupe).
    `affiche(statut)` : l'état dans la langue de l'interface (Engine.etat_affiche)."""
    affiche = affiche or langues.tr
    out = []
    for inst in cockpit.instruments.values():
        spec = cockpit.cards[inst.card]
        statut = statuts.get(inst.card, "non trouvée")
        e = etat(statut)
        detail = " · ".join(x for x in (_raison(statut, e), materiel(spec.product)) if x)   # le problème d'abord
        infobulle = tr("{libelle}\ncarte « {carte} » ({produit}) : {etat}").format(
            libelle=inst.label, carte=inst.card, produit=spec.product, etat=affiche(statut))
        out.append(Ligne(inst.id, groupe(inst), nom_court(inst.label), detail, e, infobulle))
    # deux noms courts pareils (« Assignations (d1) », « Assignations (tq) ») : le nom entier
    courts = [l.nom for l in out]
    labels = {i.id: i.label for i in cockpit.instruments.values()}
    out = [l if courts.count(l.nom) == 1 else replace(l, nom=labels[l.id]) for l in out]
    rang = {g: n for n, g in enumerate(GROUPES)}
    return sorted(out, key=lambda l: rang[l.groupe])     # tri stable : l'ordre du profil reste


@dataclass(frozen=True)
class Entete:
    """En-tête de la vue d'un instrument : l'état en mots n'est écrit qu'ici (la liste n'a
    que la pastille)."""
    titre: str
    etat: str            # OK, ATTENTE ou ABSENTE
    mot: str             # « connectée », « en attente », « non trouvée »… (traduit)
    carte: str           # carte « tq » (Thrustmaster TCA Q-Eng 1&2)
    details: str         # carte, produit, état complet : « Détails techniques », replié
    probleme: tuple = None   # (titre court, détail) : l'encadré rouge ; None si rien


# état du moteur (en français, logic/engine.py) d'un port réseau qu'on n'a pas pu ouvrir
PORT_PRIS = re.compile(r"^erreur : port (\d+) indisponible \((.*)\)$", re.S)


def entete(inst, cockpit, statut, affiche=None):
    """L'en-tête de l'instrument `inst` dont la carte est dans l'état `statut` (moteur).
    `affiche(statut)` : l'état dans la langue de l'interface (Engine.etat_affiche)."""
    affiche = affiche or langues.tr
    statut = statut or "non trouvée"
    spec = cockpit.cards[inst.card]
    e = etat(statut)
    mot = tr("connectée") if e == OK else _raison(statut, e)
    mat = materiel(spec.product)
    carte = tr("carte « {carte} » ({materiel})").format(carte=inst.card, materiel=mat)
    details = tr("carte « {carte} », produit {produit} : {etat}").format(
        carte=inst.card, produit=spec.product, etat=affiche(statut))
    return Entete(inst.label, e, mot, carte, details,
                  probleme(statut, inst.card, mat, affiche) if e == ABSENTE else None)


def probleme(statut, carte, mat, affiche=None):
    """(titre court, détail) d'une carte qui ne marche pas, pour l'encadré rouge."""
    affiche = affiche or langues.tr
    m = PORT_PRIS.match(statut)
    if m:
        port, erreur = m.groups()
        pris = "Errno 98" in erreur
        titre = (tr("Port {port} déjà utilisé") if pris
                 else tr("Port {port} indisponible")).format(port=port)
        return titre, tr("La carte « {carte} » ({materiel}) ne peut pas se connecter."
                         " Détails : {erreur}").format(carte=carte, materiel=mat, erreur=erreur)
    if statut.startswith("non trouvée"):
        return (tr("Carte non trouvée"),
                tr("Branchez la carte « {carte} » ({materiel}) ; la page Périphériques montre"
                   " ce qui est branché.").format(carte=carte, materiel=mat))
    if statut.startswith("perdue"):
        return tr("Carte perdue"), affiche(statut)
    return tr("Carte en erreur"), affiche(statut)


def resume_cartes(statuts):
    """(connectées, total) : les cartes du profil reliées."""
    return sum(1 for s in statuts.values() if etat(s) == OK), len(statuts)
