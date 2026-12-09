"""Rapport de diagnostic : un texte à coller sur le forum quand quelque chose ne marche pas.

Il rassemble ce qu'il faut pour aider sans avoir accès au PC : version et installation de
Pepit, système, outils, profil et son erreur éventuelle, liaison X-Plane, cartes (état côté
cockpit, présentation des cartes Arduino), périphériques USB et leur accès, fin du
journal. Sans Qt : la fenêtre (gui/diagnostic_dialog.py) rassemble les données et montre le
texte avant qu'on le copie ; on peut y retirer ce qu'on veut.

Rien de personnel : le dossier personnel devient « ~ », ni numéro de série des
périphériques, ni nom d'utilisateur, ni adresse IP de la machine.
"""

import importlib.util
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .chemins import DEPOT, PROGRAMME, REGLAGES

LIGNES_JOURNAL = 30


@dataclass
class Donnees:
    """Ce que l'application sait au moment du rapport (rempli par la fenêtre)."""
    profil: str = ""                       # chemin du profil chargé
    erreur_profil: str = ""                # erreur de chargement, s'il y en a une
    etat_cartes: dict = field(default_factory=dict)      # carte du profil → état (moteur)
    sim_connecte: bool = None              # None : pas de profil chargé
    avion: str = ""                        # code OACI de l'avion chargé dans X-Plane
    detectees: list = field(default_factory=list)        # [(libellé, prise, nœud, présentation)]
    usb: list = field(default_factory=list)  # [(nom, vid:pid, prise, accès, nœuds)]
    journal: list = field(default_factory=list)          # lignes, la plus récente d'abord
    lenteurs: list = field(default_factory=list)         # blocages de l'interface notés
    pepit_log: str = ""                    # fin du journal de Pepit (pepit.log)


def anonyme(texte):
    """Le dossier personnel devient « ~ » (il contient le nom d'utilisateur)."""
    maison = str(Path.home())
    return str(texte).replace(maison, "~") if maison not in ("", "/") else str(texte)


def _commit():
    if not DEPOT:
        return ""
    try:
        r = subprocess.run(["git", "-C", str(PROGRAMME), "log", "-1", "--format=%h %cs"],
                           capture_output=True, text=True, timeout=3)
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _systeme():
    nom = platform.system()
    try:
        for ligne in Path("/etc/os-release").read_text().splitlines():
            if ligne.startswith("PRETTY_NAME="):
                nom = ligne.split("=", 1)[1].strip('"')
    except OSError:
        pass
    return nom


def _version_module(nom):
    if importlib.util.find_spec(nom) is None:
        return "absent"
    try:
        from importlib.metadata import version
        return version({"yaml": "PyYAML"}.get(nom, nom))
    except Exception:
        return "présent"


def _groupes():
    """Appartenance aux groupes qui ouvrent l'accès aux cartes (sans le nom de l'utilisateur)."""
    try:
        import grp
        noms = {grp.getgrgid(g).gr_name for g in os.getgroups()}
    except (ImportError, KeyError, OSError):
        return "?"
    return ", ".join(f"{g} {'oui' if g in noms else 'non'}" for g in ("plugdev", "dialout"))


def environnement():
    """Lignes « clé : valeur » sur Pepit, le système et les outils."""
    from . import maj
    from .hw import authorize, programmer
    installe = maj.installation()
    if installe is not None:
        mode = f"installé ({anonyme(installe)})"
    elif DEPOT:
        mode = f"clone git ({_commit() or '?'})"
    else:
        mode = f"dossier {anonyme(PROGRAMME)}"
    return [
        ("Pepit", f"{__version__}, {mode}"),
        ("Réglages", anonyme(REGLAGES)),
        ("Système", f"{_systeme()}, noyau {platform.release()},"
                    f" session {os.environ.get('XDG_SESSION_TYPE', '?')}"),
        ("Python", f"{platform.python_version()}, PySide6 {_version_module('PySide6')},"
                   f" PyYAML {_version_module('yaml')}, esptool {_version_module('esptool')}"),
        ("Outils", f"avrdude {'oui' if shutil.which('avrdude') else 'non (sert seulement à programmer un Arduino Nano)'},"
                   f" PlatformIO {'oui' if programmer.commande_compiler('nano') else 'non (inutile, sauf pour développer)'},"
                   f" programme des cartes fourni : version {programmer.version_fournie()}"),
        ("Accès", f"assistant « Autoriser » {'installé' if authorize.installed() else 'absent'},"
                  f" groupes : {_groupes()}"),
    ]


def rapport(d, env=None):
    """Le texte du rapport (Markdown simple, lisible tel quel sur un forum)."""
    env = environnement() if env is None else env
    out = ["Rapport Pepit", "=" * 13, ""]
    out += [f"- {cle} : {valeur}" for cle, valeur in env]

    out += ["", "Profil et simulateur", "-" * 20]
    if not d.profil:
        out.append("- aucun profil chargé")
    else:
        out.append(f"- profil : {anonyme(d.profil)}")
        if d.erreur_profil:
            out.append(f"- ERREUR de configuration : {anonyme(d.erreur_profil)}")
        if d.sim_connecte is not None:
            out.append("- X-Plane : " + ("connecté" + (f", avion {d.avion}" if d.avion else "")
                                         if d.sim_connecte else "pas de réponse"))
        for carte, etat in sorted(d.etat_cartes.items()):
            out.append(f"- carte « {carte} » : {anonyme(etat)}")

    out += ["", "Cartes détectées", "-" * 16]
    if not d.detectees:
        out.append("- aucune")
    for libelle, prise, noeud, accueil in d.detectees:
        ligne = f"- {libelle} [prise {prise}] {noeud}"
        if accueil:
            ligne += (f" — programme v{accueil.get('version', '?')},"
                      f" écran {accueil.get('ecran', '?')},"
                      f" entrées {_plages(accueil.get('entrees', []))}")
        out.append(ligne)

    out += ["", "Périphériques USB", "-" * 17]
    for nom, vid_pid, prise, acces, noeuds in d.usb:
        out.append(f"- {nom} ({vid_pid}) [prise {prise}] accès {acces}"
                   + (f" — {noeuds}" if noeuds else ""))

    if d.lenteurs:
        out += ["", f"Lenteurs de l'interface (les {len(d.lenteurs)} dernières)", "-" * 20]
        out += [anonyme(l) for l in d.lenteurs]
    if d.journal:
        out += ["", f"Journal (les {min(len(d.journal), LIGNES_JOURNAL)} dernières lignes)",
                "-" * 20]
        out += [anonyme(l) for l in reversed(d.journal[:LIGNES_JOURNAL])]
    if d.pepit_log:
        lignes = d.pepit_log.splitlines()
        out += ["", f"Journal de Pepit, pepit.log (les {len(lignes)} dernières lignes)", "-" * 20]
        out += [anonyme(l) for l in lignes]
    return "\n".join(out) + "\n"


def _plages(nombres):
    """[0, 2, 4, 5, 12, 13, 14] → « 0,2,4-5,12-14 »."""
    nombres, out, i = sorted(nombres), [], 0
    while i < len(nombres):
        j = i
        while j + 1 < len(nombres) and nombres[j + 1] == nombres[j] + 1:
            j += 1
        out.append(str(nombres[i]) if i == j else f"{nombres[i]}-{nombres[j]}")
        i = j + 1
    return ",".join(out) or "aucune"
