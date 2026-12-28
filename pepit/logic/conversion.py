"""Convertir au format actuel (logic/format.py) les profils écrits avant lui.

Le texte est modifié clé par clé, à sa place : commentaires, ordre et mise en page restent.
Chaque fichier converti est relu et comparé à l'original ; s'il ne donne pas exactement le
même profil, rien n'est écrit. L'original est gardé dans config/sauvegardes/.

Format 1 (0.10) : les noms des YAML passent en français. Un fichier d'avant n'a pas de
ligne « format: ».
"""

import logging
import os
import re
import shutil
from pathlib import Path

import yaml

from . import format as fmt
from ..chemins import CONFIG

log = logging.getLogger(__name__)
SAUVEGARDES = "sauvegardes"


class ConversionError(ValueError):
    pass


class _Chargeur(yaml.SafeLoader):
    pass


def a_convertir(texte):
    """Ce fichier date-t-il d'avant le format 1 ? (pas de « format: » en tête de ligne)"""
    return re.search(r"^[\"']?format[\"']?\s*:", texte, re.M) is None


def convertir_texte(texte):
    """Le même fichier au format actuel ; ConversionError si on ne sait pas le faire sans
    rien changer au profil."""
    try:
        racine = yaml.compose(texte, Loader=_Chargeur)
        avant = yaml.load(texte, Loader=_Chargeur)
    except yaml.YAMLError as e:
        raise ConversionError(str(e)) from None
    if racine is None:                                   # vide, ou que des commentaires
        return texte
    if not isinstance(racine, yaml.MappingNode):
        raise ConversionError("pas des sections")
    changes = {}                                         # (début, fin) → texte
    _sections(racine, changes, texte)
    debut = racine.start_mark.index
    if racine.flow_style:
        changes[(debut + 1, debut + 1)] = f"format: {fmt.FORMAT}, "
    else:
        changes[(debut, debut)] = f"format: {fmt.FORMAT}\n\n"
    apres = texte
    for (a, b), t in sorted(changes.items(), reverse=True):
        apres = apres[:a] + t + apres[b:]
    try:
        relu = yaml.load(apres, Loader=_Chargeur)
    except yaml.YAMLError as e:
        raise ConversionError(str(e)) from None
    if fmt.lire(relu, strict=False) != fmt.lire(avant, strict=False):
        raise ConversionError("le fichier converti ne donne pas le même profil")
    return apres


def _paires(noeud):
    if isinstance(noeud, yaml.MappingNode):
        for k, v in noeud.value:
            if isinstance(k, yaml.ScalarNode):
                yield k, v


def _changer(changes, noeud, nouveau):
    changes[(noeud.start_mark.index, noeud.end_mark.index)] = nouveau


def _cles(noeud, table, changes, seulement=None):
    for k, _v in _paires(noeud):
        if k.value in table and (seulement is None or k.value in seulement):
            _changer(changes, k, table[k.value])


def _valeur(noeud, nom):
    return next((v for k, v in _paires(noeud) if k.value == nom), None)


def _sections(racine, changes, texte):
    _cles(racine, fmt.SECTIONS, changes)
    for _k, carte in _paires(_valeur(racine, "cards")):
        _cles(carte, fmt.CARTE, changes)
    _cles(_valeur(racine, "sim"), fmt.SIM, changes)
    for _k, inst in _paires(_valeur(racine, "instruments")):
        _cles(inst, fmt.INSTRUMENT, changes)
        for _n, spec in _paires(_valeur(inst, "controls")):
            _commande(spec, changes, texte)


def _commande(spec, changes, texte):
    genre = _valeur(spec, "type")
    if not isinstance(genre, yaml.ScalarNode):
        return
    type_ = genre.value
    if type_ in fmt.TYPES:
        _changer(changes, genre, fmt.TYPES[type_])
    if type_ == "ufmc_screen":
        a = genre.end_mark.index
        if spec.flow_style:
            changes[(a, a)] = ", source: ufmc"
        else:                                            # sur sa propre ligne, dessous
            fin = texte.find("\n", a)
            fin = len(texte) if fin < 0 else fin
            changes[(fin, fin)] = "\n" + " " * spec.start_mark.column + "source: ufmc"
    if type_ == "boitier":
        for _m, encodeurs in _paires(_valeur(spec, "modes")):
            for _e, actions in _paires(encodeurs):
                _cles(actions, fmt.BOITIER, changes)
        return
    _cles(spec, fmt.REGLAGES, changes, fmt.reglages_de(type_) or ())
    if type_ == "radio_panel":
        for _s, source in _paires(_valeur(spec, "sources")):
            _cles(source, fmt.SOURCE_RADIO, changes)


# ---------------------------------------------------------------- fichiers
def convertir_fichier(chemin, config=CONFIG):
    """Convertit ce fichier s'il date d'avant le format actuel, après en avoir gardé une
    copie. Rend la copie, ou None s'il n'y avait rien à faire."""
    chemin, config = Path(chemin).resolve(), Path(config).resolve()
    with open(chemin, encoding="utf-8", newline="") as f:      # fins de ligne gardées
        texte = f.read()
    if not a_convertir(texte):
        return None
    apres = convertir_texte(texte)
    if apres == texte:
        return None
    copie = sauver(chemin, config, f"avant-format-{fmt.FORMAT}")
    provisoire = chemin.with_name(chemin.name + ".tmp")
    with open(provisoire, "w", encoding="utf-8", newline="") as f:
        f.write(apres)
    shutil.copymode(chemin, provisoire)
    os.replace(provisoire, chemin)
    log.info("profil converti au format %s : %s (original : %s)", fmt.FORMAT, chemin, copie)
    return copie


def sauver(chemin, config, motif):
    """Copie l'original dans config/sauvegardes/<motif>/…, sans rien y remplacer. Chemins
    absolus et résolus."""
    if chemin.is_relative_to(config):
        base = config / SAUVEGARDES / motif
        copie = base / chemin.relative_to(config)
    else:                                                # profil rangé ailleurs : à côté
        copie = chemin.parent / SAUVEGARDES / motif / chemin.name
    n, libre = 2, copie
    while libre.exists():
        libre, n = copie.with_name(f"{copie.name}.{n}"), n + 1
    libre.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(chemin, libre)
    return libre


def _fichiers(dossier):
    return sorted(p for p in Path(dossier).glob("*.y*ml") if p.suffix in (".yaml", ".yml"))


def convertir(fichiers, config=CONFIG):
    """Convertit ces fichiers ; rend (convertis, [(fichier, raison)] laissés tels quels)."""
    faits, echecs = [], []
    for f in fichiers:
        try:
            if convertir_fichier(f, config) is not None:
                faits.append(Path(f))
        except (ConversionError, OSError, UnicodeError) as e:
            log.warning("profil non converti : %s (%s)", f, e)
            echecs.append((Path(f), str(e)))
    return faits, echecs


def convertir_profil(chemin, config=CONFIG):
    """Le profil `chemin` (dossier d'avion ou fichier) et le materiel.yaml qu'il utilise."""
    from .config import find_materiel
    if not os.path.isdir(chemin):
        return convertir([chemin] if os.path.isfile(chemin) else [], config)
    fichiers = _fichiers(chemin)
    materiel = find_materiel(chemin)
    if materiel and Path(materiel) not in fichiers:
        fichiers.append(Path(materiel))
    return convertir(fichiers, config)


def convertir_reglages(config=CONFIG):
    """Tous les profils de l'utilisateur et leur materiel.yaml, au lancement de Pepit."""
    config = Path(config)
    fichiers = [config / "materiel.yaml"] if (config / "materiel.yaml").is_file() else []
    for dossier in sorted((config / "avions").glob("*/")):
        fichiers += _fichiers(dossier)
    return convertir(fichiers, config)
