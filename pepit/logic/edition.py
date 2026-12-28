"""Écrire un fichier de profil : ce que l'éditeur de Pepit sait en dire (sans Qt).

- `problemes` : toutes les fautes d'un texte, chacune à sa place (gui/editeur les souligne) ;
- `completer` : ce qu'on peut écrire à l'endroit du curseur, même dans un fichier encore
  incomplet : clés, types, cartes, produits, fonctions, commandes et datarefs d'X-Plane.

Les lignes et colonnes sont comptées à partir de 0.
"""

import os
import re
from dataclasses import dataclass

import yaml

from ..langues import tr
from . import config
from . import format as fmt
from .cadrans import CadranError
from .catalogue import COMMANDE, DATAREF, FONCTION
from .dictionary import DATAREF_LIST_PARAMS, DATAREF_PARAMS

LIMITE = 60                       # propositions montrées


@dataclass(frozen=True)
class Probleme:
    ligne: int
    colonne: int
    longueur: int                 # 0 : toute la ligne
    message: str
    grave: bool = True            # faux : un avertissement, le profil se charge quand même


@dataclass(frozen=True)
class Choix:
    texte: str                    # ce qui s'écrit
    detail: str = ""              # à droite, en gris
    suite: str = ""               # écrit après le nom (« : » pour une clé)


# ---------------------------------------------------------------- problèmes
def problemes(texte, chemin=None, dossier=None):
    """Les fautes de `texte`, dans l'ordre des lignes. Avec `chemin` (le fichier) et `dossier`
    (le profil), le profil entier est aussi vérifié avec ce texte (carte inconnue, entrée
    prise deux fois…) dès que le fichier lui-même est bien écrit."""
    lignes = texte.splitlines()
    for n, ligne in enumerate(lignes):
        if "\t" in ligne[:len(ligne) - len(ligne.lstrip())]:
            return [Probleme(n, 0, len(ligne) - len(ligne.lstrip()),
                             tr("tabulation dans l'indentation ; YAML n'accepte que des espaces"))]
    try:
        racine = yaml.compose(texte, Loader=yaml.SafeLoader)
        data = yaml.safe_load(texte)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        n, c = (mark.line, mark.column) if mark else (0, 0)
        if n >= len(lignes):                             # fin du fichier : la dernière ligne
            n, c = max(len(lignes) - 1, 0), 0
        return [Probleme(n, c, 0, tr("YAML invalide ({probleme})").format(
            probleme=getattr(e, "problem", None) or e))]
    if data is None:
        return []
    if not isinstance(data, dict):
        return [Probleme(0, 0, 0, tr("le fichier doit contenir des sections (cartes,"
                                     " instruments…)"))]
    releve = fmt.Releve()
    fmt.lire(data, strict=releve)
    out = [Probleme(*_place(racine, e.noms), str(e)) for e in releve] + _doublons(racine)
    if not out and chemin and dossier:
        out = _du_profil(texte, chemin, dossier, racine)
    return sorted(out, key=lambda p: (p.ligne, p.colonne))


# types dont les réglages d'écran (config/ecrans.yaml) sont rangés sous le nom de la commande
A_ECRAN = ("annunciator_panel", "planche")


def renommages(avant, texte, regles):
    """Avertissements : une commande dont l'écran est réglé (`regles` : leurs noms) a changé
    de nom depuis `avant`, le texte enregistré. Ses réglages restent sous l'ancien nom."""
    anciennes, nouvelles = _a_ecran(avant), _a_ecran(texte)
    out, prises = [], set()
    for nom, (type_, _p) in anciennes.items():
        if nom in nouvelles or nom not in regles:
            continue
        neuve = next((n for n, (t, _p) in nouvelles.items()
                      if t == type_ and n not in anciennes and n not in prises), None)
        if neuve is None:                                # supprimée, pas renommée
            continue
        prises.add(neuve)
        out.append(Probleme(*nouvelles[neuve][1], tr(
            "« {ancien} » a des réglages d'écran (sortie vidéo, cadrage) : ils restent sous ce"
            " nom et ne suivront pas « {nouveau} »").format(ancien=nom, nouveau=neuve), False))
    return out


def _a_ecran(texte):
    """{nom: (type, place)} des commandes d'un fichier dessinées sur un écran réglable."""
    try:
        racine = yaml.compose(texte, Loader=yaml.SafeLoader)
        data = fmt.lire(yaml.safe_load(texte) or {}, strict=False)
        out = {}
        for iid, inst in (data.get("instruments") or {}).items():
            for nom, c in (inst.get("controls") or {}).items():
                if c.get("type") in A_ECRAN:
                    out[str(nom)] = (c["type"], _place(
                        racine, ("instruments", iid, "commandes", nom)))
        return out
    except (yaml.YAMLError, AttributeError, TypeError):  # fichier incomplet
        return {}


def _place(racine, noms):
    """(ligne, colonne, longueur) de la clé au bout de `noms` ; sa valeur pour `type` et
    `source`, où c'est elle qui est fausse."""
    noeud, place = racine, (0, 0, 0)
    for nom in noms:
        paire = next(((k, v) for k, v in getattr(noeud, "value", ())
                      if isinstance(k, yaml.ScalarNode) and k.value == str(nom)),
                     None) if isinstance(noeud, yaml.MappingNode) else None
        if paire is None:
            break
        cle, noeud = paire
        place = _etendue(noeud if nom in ("type", "source") and
                         isinstance(noeud, yaml.ScalarNode) else cle)
    return place


def _etendue(noeud):
    a, b = noeud.start_mark, noeud.end_mark
    return a.line, a.column, b.column - a.column if a.line == b.line else 0


def _doublons(racine):
    """Une clé écrite deux fois au même endroit : YAML garde la dernière sans rien dire."""
    out, a_voir, vus = [], [racine], set()
    while a_voir:
        noeud = a_voir.pop()
        if id(noeud) in vus:                             # ancre YAML : le même nœud
            continue
        vus.add(id(noeud))
        if isinstance(noeud, yaml.SequenceNode):
            a_voir += noeud.value
        elif isinstance(noeud, yaml.MappingNode):
            cles = set()
            for k, v in noeud.value:
                a_voir.append(v)
                if not isinstance(k, yaml.ScalarNode):
                    continue
                if k.value in cles:
                    out.append(Probleme(*_etendue(k), tr(
                        "« {cle} » est écrit deux fois ici : seul le dernier compte").format(
                            cle=k.value)))
                cles.add(k.value)
    return out


def _du_profil(texte, chemin, dossier, racine):
    chemin = os.path.abspath(chemin)
    try:
        config.load(dossier, {chemin: texte})
    except config.ConfigError as e:
        if e.fichier and os.path.abspath(e.fichier) != chemin:
            return []                                    # la faute est dans un autre fichier
        return [Probleme(*_place(racine, e.noms), str(e))]
    except (OSError, CadranError):
        return []
    return []


# ---------------------------------------------------------------- où est le curseur ?
CLE = re.compile(r"^(\s*)(?:- +)?([\"']?)([^\s#\"'{\[][^:#\"']*?)\2\s*:(?=\s|$)")


@dataclass(frozen=True)
class Endroit:
    chemin: tuple                 # clés au-dessus du curseur
    cle: str                      # la clé dont on écrit la valeur ; None : on écrit une clé
    debut: int                    # colonne où commence le mot en cours
    mot: str
    voisines: tuple               # clés déjà là, à côté


def _commentaire(ligne):
    """La colonne du « # » d'un commentaire, ou -1."""
    m = re.search(r"(?:^|\s)#", ligne)
    return -1 if m is None else m.end() - 1


def endroit(texte, ligne, colonne):
    """Où l'on écrit, d'après l'indentation : le fichier n'a pas besoin d'être complet.
    None dans un commentaire."""
    lignes = texte.splitlines() or [""]
    while len(lignes) <= ligne:
        lignes.append("")
    avant = lignes[ligne][:colonne]
    if 0 <= _commentaire(avant):
        return None
    ouvert = _accolade(avant)
    if ouvert is not None:                               # « {type: enc| » sur la ligne
        parents = _parents(lignes, ligne, _marge(lignes[ligne]))
        tete = avant[:ouvert]
        for m in re.finditer(r"([\w.%°-]+)\s*:\s*(?=\{|$)", tete):
            parents.append(m[1])
        reste = lignes[ligne][ouvert + 1:]
        voisines = tuple(re.findall(r"([\w.]+)\s*:", reste))
        morceau = re.split(r"[,{\[]", avant[ouvert + 1:])[-1]
        cle = re.search(r"([\w.]+)\s*:\s*(?:\[[^\]]*)?$", avant[ouvert + 1:len(avant)
                                                               - len(_mot(morceau))])
        return Endroit(tuple(parents), cle[1] if cle else None, colonne - len(_mot(morceau)),
                       _mot(morceau), voisines)
    m = CLE.match(avant + (" " if avant.endswith(":") else ""))
    mot = _mot(avant)
    if m and not re.search(r"[\[{,\"']", avant[m.end():]):     # « heading up » : deux mots cherchés
        mot = avant[m.end():].lstrip()
    marge = _marge(avant) if avant.strip() else len(avant)
    if m:                                                # « cle: val| »
        return Endroit(tuple(_parents(lignes, ligne, marge)), m[3], colonne - len(mot), mot, ())
    if avant.lstrip().startswith("- "):                  # élément d'une liste
        parents = _parents(lignes, ligne, marge + 1)
        return Endroit(tuple(parents[:-1]), parents[-1] if parents else None,
                       colonne - len(mot), mot, ())
    return Endroit(tuple(_parents(lignes, ligne, marge)), None, colonne - len(mot), mot,
                   _voisines(lignes, ligne, marge))


def _mot(avant):
    return re.search(r"[^\s,:\[\]{}\"']*$", avant)[0]


def _marge(ligne):
    return len(ligne) - len(ligne.lstrip())


def _accolade(avant):
    """Colonne de la dernière « { » encore ouverte, ou None."""
    ouvertes = []
    for i, c in enumerate(avant):
        if c == "{":
            ouvertes.append(i)
        elif c == "}" and ouvertes:
            ouvertes.pop()
    return ouvertes[-1] if ouvertes else None


def _parents(lignes, ligne, marge):
    """Les clés sous lesquelles se trouve une ligne de cette marge, de la racine au plus près."""
    out = []
    for n in range(ligne - 1, -1, -1):
        m = CLE.match(lignes[n])
        if m and len(m[1]) < marge:
            out.append(m[3])
            marge = len(m[1])
            if marge == 0:
                break
    return out[::-1]


def _voisines(lignes, ligne, marge):
    out = []
    for suite in (range(ligne - 1, -1, -1), range(ligne + 1, len(lignes))):
        for n in suite:
            if not lignes[n].strip() or lignes[n].lstrip().startswith("#"):
                continue
            if _marge(lignes[n]) < marge:
                break
            m = CLE.match(lignes[n])
            if m and len(m[1]) == marge:
                out.append(m[3])
    return tuple(out)


# ---------------------------------------------------------------- compléter
BOOLEENS = {"invert", "wrap", "leading_zeros", "accel", "bandeau", "accelerer"}
COMMANDES = {"command_on", "command_off", "command_up", "command_down", "toggle_command",
             "push"}
# dans ces tableaux « nom: valeur », la valeur est une commande ou un dataref
TABLES = {("commands", "inputs"): COMMANDE, ("keypad", "keys"): COMMANDE,
          ("iocp_inputs", "entrees"): COMMANDE, ("sim_leds", "leds"): DATAREF,
          ("iocp_outputs", "variables"): DATAREF, ("lcd_text", "valeurs"): DATAREF,
          ("boitier", "valeurs"): DATAREF}


@dataclass
class Contexte:
    """Ce que le profil et X-Plane connaissent, pour compléter les valeurs."""
    cartes: tuple = ()            # noms déclarés dans materiel.yaml
    catalogue: object = None      # logic.catalogue.Catalogue : fonctions, commandes, datarefs
    cadrans: tuple = ()           # noms du catalogue des cadrans


def completer(texte, ligne, colonne, contexte=None):
    """(colonne où commence le mot, [Choix]) à l'endroit du curseur."""
    ctx = contexte or Contexte()
    e = endroit(texte, ligne, colonne)
    if e is None:
        return colonne, []
    type_ = _type_autour(texte, ligne, e)
    choix = _cles_possibles(e, type_) if e.cle is None else _valeurs(e, type_, ctx, texte)
    return e.debut, choix[:LIMITE]


def _type_autour(texte, ligne, e):
    """Le type (nom du code) de la commande où se trouve le curseur, ou None."""
    if len(e.chemin) < 4 or e.chemin[0] != "instruments" or e.chemin[2] != "commandes":
        if not (len(e.chemin) >= 3 and e.chemin[0] == "instruments" and e.chemin[2] == "commandes"
                and e.cle is not None):
            return None
    lignes = texte.splitlines()
    nom = e.chemin[3] if len(e.chemin) > 3 else e.cle
    debut = next((n for n in range(min(ligne, len(lignes) - 1), -1, -1)
                  if (m := CLE.match(lignes[n])) and m[3] == nom), None)
    if debut is None:
        return None
    marge = _marge(lignes[debut])
    for n in range(debut, len(lignes)):
        if n > debut and lignes[n].strip() and _marge(lignes[n]) <= marge:
            break
        m = re.search(r"(?:^\s*|[{,]\s*)type:\s*[\"']?(\w+)", lignes[n]) if n > debut else \
            re.search(r"[{,]\s*type:\s*[\"']?(\w+)", lignes[n])
        if m:
            ecrit = m[1]
            if ecrit == "ecran_cdu":
                return "cdu_screen"
            return next((c for c, f in fmt.TYPES.items() if f == ecrit), ecrit)
    return None


def _cles_possibles(e, type_):
    p = e.chemin
    if not p:
        noms = ("format",) + tuple(fmt.SECTIONS.get(s, s) for s in fmt.SECTIONS_CONNUES)
    elif p == ("sim",):
        noms = tuple(fmt.SIM.get(n, n) for n in fmt.SIM_CONNUES)
    elif p == ("partage",):
        noms = fmt.PARTAGE
    elif len(p) == 2 and p[0] == "cartes":
        noms = tuple(fmt.CARTE.get(n, n) for n in fmt.CARTE_CONNUES)
    elif len(p) == 2 and p[0] == "instruments":
        noms = tuple(fmt.INSTRUMENT.get(n, n) for n in fmt.INSTRUMENT_CONNUES)
    elif len(p) == 4 and p[0] == "instruments" and p[2] == "commandes":
        if type_ is None:
            noms = ("type",)
        else:
            table = fmt.BOITIER if type_ == "boitier" else fmt.REGLAGES
            noms = ("type",) + tuple(table.get(n, n) for n in fmt.reglages_de(type_) or ())
            if type_ == "cdu_screen":
                noms += ("source",)
    elif len(p) == 6 and p[4] == "sources" and type_ == "radio_panel":
        noms = tuple(fmt.SOURCE_RADIO.get(n, n) for n in fmt._reglages_source())
    elif len(p) == 7 and p[4] == "modes" and type_ == "boitier":
        noms = tuple(fmt.BOITIER.values())
    elif len(p) == 6 and p[4] == "cadrans" and type_ == "planche":
        noms = ("cadran", "position", "entrees")
    else:
        return []
    return [Choix(n, suite=": ") for n in _filtrer(noms, e) if n not in e.voisines]


def _filtrer(noms, e):
    """Ceux qui commencent par le mot, puis ceux qui le contiennent."""
    mot = e.mot.casefold()
    return ([n for n in noms if n.casefold().startswith(mot)]
            + [n for n in noms if mot in n.casefold() and not n.casefold().startswith(mot)])


def _valeurs(e, type_, ctx, texte):
    p, cle = e.chemin, e.cle
    if not p and cle == "format":
        return [Choix(str(fmt.FORMAT))]
    if len(p) == 2 and p[0] == "instruments" and cle == "carte":
        return _simples(ctx.cartes, e)
    if len(p) == 2 and p[0] == "cartes" and cle == "produit":
        from ..hw.cards import KNOWN
        return [Choix(produit, c.label) for c in KNOWN for produit in c.products
                if e.mot.casefold() in produit.casefold()]
    if p == ("sim",) and cle == "type":
        return _simples(("xplane",), e)
    if p == ("fonctions",) or (len(p) == 2 and p[0] == "fonctions"):
        if cle == "dataref" or cle == "etat":
            return _xplane(ctx, e, DATAREF, fonctions=False)
        return _xplane(ctx, e, COMMANDE, fonctions=False) if cle.startswith(
            ("commande", "bascule")) else []
    if len(p) < 4 or p[0] != "instruments" or p[2] != "commandes":
        return []
    if len(p) == 4 and cle == "type":
        return _simples(fmt.types_connus(), e)
    if cle == "fonction":
        return _fonctions(ctx, e)
    if cle == "mode":
        return _simples(_modes(texte), e)
    if cle == "source" and type_ in ("cdu_screen", "ufmc_screen"):
        return _simples(tuple(fmt.SOURCES_CDU), e)
    if cle == "cadran":
        return _simples(ctx.cadrans, e)
    if len(p) >= 5 and (type_, _du_code(p[4])) in TABLES:
        return _xplane(ctx, e, TABLES[type_, _du_code(p[4])])
    code = _du_code(cle, fmt.BOITIER if type_ == "boitier" else None)
    if code in BOOLEENS:
        return _simples(("true", "false"), e)
    if code == "turn":                                   # une molette : ses deux sens
        return _fonctions(ctx, e, "commande_plus")
    if code in COMMANDES:
        return _xplane(ctx, e, COMMANDE)
    if code in DATAREF_PARAMS or code in DATAREF_LIST_PARAMS:
        return _xplane(ctx, e, DATAREF)
    return []


def _du_code(nom, table=None):
    """Le nom du code d'un réglage écrit dans un fichier."""
    return next((c for c, f in (table or fmt.REGLAGES).items() if f == nom), nom)


def _simples(noms, e):
    return [Choix(str(n)) for n in _filtrer([str(n) for n in noms], e)]


def _modes(texte):
    """Les modes nommés dans le fichier : « modes: [radio, pilote] »."""
    return tuple(dict.fromkeys(m.strip() for liste in re.findall(r"^\s*modes:\s*\[([^\]]*)\]",
                                                                 texte, re.M)
                               for m in liste.split(",") if m.strip()))


def _fonctions(ctx, e, champ=None):
    """Les fonctions du dictionnaire (celles qui ont ce champ)."""
    if ctx.catalogue is None:
        return []

    def accepte(x):
        return x.kind == FONCTION and (champ is None or champ in x.fields)
    return _elements(ctx, e, [x for x in ctx.catalogue.elements if accepte(x)], accepte)


def _xplane(ctx, e, sorte, fonctions=True):
    """Fonctions du dictionnaire qui ont une commande (ou un dataref), puis noms d'X-Plane."""
    if ctx.catalogue is None:
        return []

    def accepte(x):
        if x.kind == FONCTION:
            return fonctions and ("dataref" if sorte == DATAREF else "commande") in x.fields
        return x.kind == sorte
    return _elements(ctx, e, [x for x in ctx.catalogue.elements if accepte(x)], accepte)


def _elements(ctx, e, tous, accepte):
    """Le début du nom d'abord, puis la recherche par mots (nom et description)."""
    mot = e.mot
    debut = [x for x in tous if x.name.startswith(mot)] if mot else tous[:LIMITE]
    vus = {x.name for x in debut[:LIMITE]}
    if mot and len(debut) < LIMITE:
        debut += [x for x in ctx.catalogue.rechercher(mot.replace(".", " "), accepte,
                                                      limite=LIMITE) if x.name not in vus]
    return [Choix(x.name, x.description) for x in debut]
