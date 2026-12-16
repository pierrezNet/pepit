"""Versions publiées de Pepit : savoir s'il y en a une nouvelle, et l'installer.

Une installation faite par installer-pepit.sh (pas un clone git) :

    ~/.local/share/pepit/
        versions/0.1.0/      le programme d'une version (archive publiée, firmware/ compris)
        versions/0.2.0/
        courante -> versions/0.2.0
        venv/                l'environnement Python (PySide6, PyYAML, esptool)
    ~/.local/bin/pepit, pepit-cartes, pepit-simulateur, pepit-peripheriques
    ~/.local/share/applications/pepit-*.desktop    (menu d'Ubuntu)

Les réglages de l'utilisateur sont ailleurs (~/Pepit, voir chemins.py) : une mise à jour
n'y touche jamais. Mettre à jour = télécharger l'archive de la nouvelle version, la
vérifier (empreinte SHA-256 donnée par GitHub), l'extraire à côté, installer ses
dépendances, puis basculer « courante ». La version précédente est gardée (retour arrière :
refaire pointer « courante » dessus).

Vérifier : une seule requête à l'API de GitHub (la dernière version publiée), sans rien
envoyer sur l'utilisateur ; Pepit ne le fait que si l'utilisateur l'a accepté.

Ligne de commande (utilisée par Pepit et par installer-pepit.sh) :
    python -m pepit.maj verifier           dernière version publiée
    python -m pepit.maj installer          télécharge et installe la dernière version
    python -m pepit.maj finir DOSSIER      finit l'installation d'une version extraite
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .chemins import PROGRAMME
from .langues import tr

DEPOT_GITHUB = "pierrezNet/pepit"
API_DERNIERE = f"https://api.github.com/repos/{DEPOT_GITHUB}/releases/latest"
AGENT = f"Pepit/{__version__}"          # rien d'autre sur l'utilisateur
GARDER = 2                               # versions gardées : la courante et la précédente
LANCEURS = {                             # ~/.local/bin : nom → (arguments, titre du menu)
    "pepit-simulateur": (["-m", "pepit.app", "--page", "simulateur"], "Pepit — Simulateur"),
    "pepit-cartes": (["-m", "pepit.app", "--page", "cartes"], "Pepit — Cartes"),
    "pepit-peripheriques": (["-m", "pepit.app", "--page", "peripheriques"],
                            "Pepit — Périphériques"),
    "pepit": (["-m", "pepit"], None),    # ligne de commande : pas dans le menu
}


@dataclass(frozen=True)
class Publication:
    version: str          # « 0.2.0 »
    notes: str            # texte de la publication (nouveautés)
    archive: str          # adresse de pepit-0.2.0.tar.gz
    empreinte: str        # SHA-256 de l'archive (hexadécimal), « » si GitHub ne la donne pas
    page: str             # page de la publication sur GitHub


def cle(version):
    """« v0.10.2 » → (0, 10, 2) : pour comparer des versions."""
    return tuple(int(x) for x in re.findall(r"\d+", str(version or "0"))[:3])


def plus_recente(publiee, actuelle=__version__):
    return cle(publiee) > cle(actuelle)


def installation(programme=PROGRAMME):
    """Dossier d'une installation faite par installer-pepit.sh, ou None (clone git…)."""
    programme = Path(programme).resolve()
    racine = programme.parent.parent
    if programme.parent.name == "versions" and (racine / "venv").is_dir():
        return racine
    return None


# ---------------------------------------------------------------- nouveautés
def nouveautes(depuis, jusqu_a=__version__, journal=None):
    """Les sections de CHANGELOG.md des versions publiées après `depuis`, jusqu'à
    `jusqu_a` comprise (texte Markdown, la plus récente d'abord) ; « » s'il n'y en a pas."""
    chemin = Path(journal) if journal else PROGRAMME / "CHANGELOG.md"
    try:
        texte = chemin.read_text(encoding="utf-8")
    except OSError:
        return ""
    sections, courante = [], None
    for ligne in texte.splitlines():
        if ligne.startswith("## "):
            version = ligne[3:].strip()
            courante = [ligne] if re.fullmatch(r"\d+\.\d+\.\d+", version) and \
                cle(depuis) < cle(version) <= cle(jusqu_a) else None
            if courante is not None:
                sections.append(courante)
        elif courante is not None:
            courante.append(ligne)
    return "\n".join("\n".join(s).rstrip() + "\n" for s in sections)


# ---------------------------------------------------------------- vérifier
def lire_publication(donnees):
    """Réponse de l'API de GitHub (dernière publication) → Publication, ou None s'il lui
    manque l'archive."""
    version = str(donnees.get("tag_name", "")).lstrip("v")
    for asset in donnees.get("assets") or []:
        if asset.get("name") == f"pepit-{version}.tar.gz":
            empreinte = str(asset.get("digest") or "")
            empreinte = empreinte.split(":", 1)[1] if empreinte.startswith("sha256:") else ""
            return Publication(version, str(donnees.get("body") or ""),
                               asset.get("browser_download_url", ""), empreinte,
                               str(donnees.get("html_url") or ""))
    return None


def derniere(timeout=5.0, url=API_DERNIERE):
    """La dernière version publiée (Publication), None s'il n'y en a pas ; OSError si
    GitHub ne répond pas."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENT,
                                               "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            donnees = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:                      # rien de publié pour l'instant
            return None
        raise OSError(f"GitHub : {e}") from None
    except (ValueError, urllib.error.URLError) as e:
        raise OSError(f"GitHub : {e}") from None
    return lire_publication(donnees)


# ---------------------------------------------------------------- installer
def telecharger(url, dest, empreinte="", timeout=60.0, ecrire=print):
    """Télécharge `url` dans `dest` ; vérifie son SHA-256 si `empreinte` est donnée."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        taille = int(r.headers.get("Content-Length") or 0)
        recu = 0
        while bloc := r.read(1 << 16):
            f.write(bloc)
            h.update(bloc)
            recu += len(bloc)
        ecrire(tr("téléchargé : {recu} Ko sur {taille}").format(recu=recu // 1024,
                                                                  taille=taille // 1024)
               if taille else tr("téléchargé : {recu} Ko").format(recu=recu // 1024))
    if empreinte and h.hexdigest() != empreinte.lower():
        os.unlink(dest)
        raise OSError(tr("archive abîmée : son empreinte SHA-256 ne correspond pas"))
    return dest


def extraire(archive, versions, version):
    """Extrait l'archive (un dossier pepit-<version>/) dans versions/<version>/ ; rend ce
    dossier. Les chemins hors du dossier, liens et fichiers spéciaux sont refusés."""
    versions = Path(versions)
    versions.mkdir(parents=True, exist_ok=True)
    cible = versions / version
    tmp = Path(tempfile.mkdtemp(prefix=f".{version}-", dir=versions))
    try:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(tmp, filter="data")
        racines = [p for p in tmp.iterdir()]
        if len(racines) != 1 or not (racines[0] / "pepit" / "__init__.py").is_file():
            raise OSError(tr("archive inattendue : il faut un seul dossier pepit-<version>/"))
        if cible.exists():
            shutil.rmtree(cible)
        racines[0].rename(cible)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return cible


def _lanceur(racine, args):
    python = racine / "venv" / "bin" / "python"
    code = racine / "courante"
    return ("#!/bin/sh\n"
            "# Pepit (installé par installer-pepit.sh) : version de " f"{code}\n"
            f'PYTHONPATH="{code}" exec "{python}" {" ".join(args)} "$@"\n')


def _menu(racine, nom, titre):
    return ("[Desktop Entry]\nType=Application\n"
            f"Name={titre}\nComment=Pepit : cockpit de simulateur sous Linux\n"
            f"Exec={Path.home() / '.local' / 'bin' / nom}\n"
            f"Icon={racine / 'courante' / 'docs' / 'assets' / 'favicon.svg'}\n"
            "Terminal=false\nCategories=Game;Simulation;\nStartupWMClass=Pepit\n"
            # pas de curseur d'attente : quand Pepit tourne déjà, le lanceur lui passe la main
            # sans ouvrir de fenêtre, et GNOME attendrait celle-ci en vain (sablier)
            "StartupNotify=false\n")


def finir(version_dir, racine=None, bin_dir=None, menu_dir=None, pip=True, ecrire=print):
    """Finit l'installation de la version extraite dans `version_dir` : ses dépendances
    dans le venv commun, les lanceurs, le menu, puis bascule « courante » ; retire les
    versions au-delà des GARDER plus récentes. Lancé avec le Python du venv."""
    version_dir = Path(version_dir).resolve()
    racine = Path(racine) if racine else version_dir.parent.parent
    bin_dir = Path(bin_dir) if bin_dir else Path.home() / ".local" / "bin"
    menu_dir = Path(menu_dir) if menu_dir else Path.home() / ".local" / "share" / "applications"
    if pip:
        ecrire(tr("dépendances (PySide6, PyYAML, esptool)…"))
        subprocess.run([str(racine / "venv" / "bin" / "python"), "-m", "pip", "install",
                        "--quiet", "--disable-pip-version-check", "-r",
                        str(version_dir / "requirements.txt")], check=True)
    lien, tmp = racine / "courante", racine / ".courante"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(Path("versions") / version_dir.name)
    os.replace(tmp, lien)                                   # bascule d'un coup
    bin_dir.mkdir(parents=True, exist_ok=True)
    menu_dir.mkdir(parents=True, exist_ok=True)
    for nom, (args, titre) in LANCEURS.items():
        f = bin_dir / nom
        f.write_text(_lanceur(racine, args), encoding="utf-8")
        f.chmod(0o755)
        if titre:
            (menu_dir / f"{nom}.desktop").write_text(_menu(racine, nom, titre), encoding="utf-8")
    versions = sorted((p for p in (racine / "versions").iterdir()
                       if p.is_dir() and not p.name.startswith(".")),
                      key=lambda p: cle(p.name), reverse=True)
    for ancienne in versions[GARDER:]:
        if ancienne != version_dir:
            shutil.rmtree(ancienne, ignore_errors=True)
    ecrire(tr("Pepit {version} installé.").format(version=version_dir.name))
    return lien


def installer(publication=None, racine=None, ecrire=print):
    """Télécharge et installe la dernière version publiée ; rend sa version, ou None si
    Pepit est déjà à jour. La fin (dépendances, lanceurs) est faite par le code de la
    NOUVELLE version : elle sait ce dont elle a besoin."""
    racine = Path(racine) if racine else installation()
    if racine is None:
        raise OSError(tr("Pepit n'a pas été installé par installer-pepit.sh (clone git :"
                         " git pull)"))
    publication = publication or derniere()
    if publication is None or not plus_recente(publication.version):
        ecrire(tr("Pepit {version} est à jour.").format(version=__version__))
        return None
    ecrire(tr("Pepit {version} : téléchargement…").format(version=publication.version))
    with tempfile.TemporaryDirectory() as d:
        archive = telecharger(publication.archive, Path(d) / "pepit.tar.gz",
                              publication.empreinte, ecrire=ecrire)
        dossier = extraire(archive, racine / "versions", publication.version)
    python = racine / "venv" / "bin" / "python"
    subprocess.run([str(python), "-m", "pepit.maj", "finir", str(dossier)], check=True,
                   env=dict(os.environ, PYTHONPATH=str(dossier)))
    return publication.version


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    ecrire = lambda texte: print(texte, flush=True)     # noqa: E731
    try:
        if argv[:1] == ["verifier"]:
            p = derniere()
            if p is None:
                print(tr("aucune version publiée"))
            else:
                etat = tr("nouvelle") if plus_recente(p.version) else tr("à jour")
                print(tr("dernière version publiée : {version} ({etat} ; installée :"
                         " {installee})").format(version=p.version, etat=etat,
                                                 installee=__version__))
            return 0
        if argv[:1] == ["installer"]:
            installer(ecrire=ecrire)
            return 0
        if argv[:1] == ["finir"] and len(argv) == 2:
            finir(argv[1], ecrire=ecrire)
            return 0
    except (OSError, subprocess.CalledProcessError) as e:
        print(tr("échec : {erreur}").format(erreur=e), file=sys.stderr)
        return 1
    print(__doc__.split("Ligne de commande")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    from .cli import choisir_langue        # la fenêtre de mise à jour montre ces messages
    choisir_langue()
    sys.exit(main())
