"""Profils d'avion (dossiers de config/avions/) et choix du profil selon l'avion chargé.

Un profil déclare son avion dans sa section sim (`avion: B462`, ou une liste). Quand
X-Plane charge un avion, Pepit prend le profil qui le déclare.
"""

import glob
import os
import re
from dataclasses import dataclass

import yaml

from ..chemins import REGLAGES
from ..langues import N_, tr
from .config import ConfigError, aircraft_codes
from .format import FORMAT

ROOT = str(REGLAGES)          # les chemins de profil se lisent depuis le dossier des réglages
PROFILES = "config/avions"


@dataclass(frozen=True)
class Profile:
    path: str            # « config/avions/bae146-jf », relatif au dossier des réglages
    name: str            # « bae146-jf »
    aircraft: tuple      # codes OACI déclarés : ("B461", "B462", "B463")
    simule: bool = False  # pas de liaison X-Plane : la logique tourne seule (RJ85 simulé)


def _declared(folder):
    """(codes OACI de la section sim, section sim présente) — lecture légère, sans tout
    charger."""
    for path in sorted(glob.glob(os.path.join(folder, "*.yaml"))):
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except (OSError, yaml.YAMLError):
            continue
        sim = data.get("sim") if isinstance(data, dict) else None
        if isinstance(sim, dict):
            try:
                return aircraft_codes(sim.get("avion")), True
            except ConfigError:
                return (), True
    return (), False


def list_profiles(root=ROOT, folder=PROFILES):
    out = []
    for d in sorted(glob.glob(os.path.join(root, folder, "*", ""))):
        d = d.rstrip(os.sep)
        if glob.glob(os.path.join(d, "*.yaml")):
            codes, sim = _declared(d)
            out.append(Profile(os.path.relpath(d, root), os.path.basename(d), codes, not sim))
    return out


def profile_for(icao, profiles):
    """Le profil qui déclare cet avion, ou None."""
    icao = (icao or "").upper()
    return next((p for p in profiles if icao and icao in p.aircraft), None)


def autre_avion(icao, codes):
    """L'avion chargé dans X-Plane n'est aucun de ceux du profil (`codes`, vide : il n'en
    déclare pas, rien à en dire)."""
    return bool(icao and codes) and icao.upper() not in codes


def same(a, b):
    """Deux chemins de profil désignent-ils le même dossier ? (« …/bae146-jf/ » compris)"""
    norm = lambda p: os.path.normpath(os.path.join(ROOT, p)) if p else ""   # noqa: E731
    return norm(a) == norm(b)


AVIONS, SIMULES, EXEMPLES = N_("Avions (X-Plane)"), N_("Avions simulés (sans X-Plane)"), N_("Exemples")
RUBRIQUES = (AVIONS, SIMULES, EXEMPLES)


def rubrique(profile):
    """Rubrique de la liste des profils : un avion d'X-Plane, un avion simulé par Pepit seul
    (pas de section sim : le RJ85 simulé), ou un exemple fourni (« exemple-nano »)."""
    if profile.name.startswith("exemple"):
        return EXEMPLES
    return SIMULES if profile.simule else AVIONS


def exemple(profile):
    """Profil fourni pour essayer ou apprendre (exemple, avion simulé) : rangé après."""
    return rubrique(profile) != AVIONS


def creer(icao, nom=None, root=ROOT, folder=PROFILES):
    """Crée le profil d'un avion (dossier config/avions/<nom>, avec un sim.yaml qui le
    déclare : « avion: C172 ») et rend son chemin relatif. Les cartes viennent du
    config/materiel.yaml commun ; l'assistant y ajoute ses commandes (assignations.yaml).
    ValueError si le code ou le nom ne conviennent pas, ou si le dossier existe."""
    icao = (icao or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{2,4}", icao):
        raise ValueError(tr("code OACI de l'avion attendu (ex. C172), pas {code}").format(
            code=repr(icao)))
    nom = (nom or icao.lower()).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", nom):
        raise ValueError(tr("nom du profil : lettres, chiffres, « - », « _ » ou « . », sans espace"))
    dossier = os.path.join(root, folder, nom)
    if os.path.exists(dossier):
        raise ValueError(tr("le profil « {nom} » existe déjà").format(nom=nom))
    os.makedirs(dossier)
    with open(os.path.join(dossier, "sim.yaml"), "w", encoding="utf-8") as f:
        f.write(f"# Profil créé par Pepit (page Simulateur) pour l'avion {icao} d'X-Plane.\n"
                "# Les commandes assignées avec l'assistant de la page Cartes vont dans\n"
                "# assignations.yaml, à côté ; les cartes sont celles de config/materiel.yaml.\n"
                f"\nformat: {FORMAT}\n\nsim:\n  type: xplane\n  avion: {icao}\n")
    return os.path.relpath(dossier, root)


def fichier_instrument(dossier, iid):
    """Le fichier du profil qui décrit l'instrument `iid`, ou None."""
    for path in sorted(glob.glob(os.path.join(dossier, "*.yaml"))):
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except (OSError, yaml.YAMLError):
            continue
        if isinstance(data, dict) and iid in (data.get("instruments") or {}):
            return path
    return None
