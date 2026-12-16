"""Langue de l'interface : les textes de Pepit sont écrits en français dans le code, et
traduits à l'affichage (gettext, sans Qt : la logique s'en sert aussi).

Dans le code :
- `tr("Carte introuvable")` : le texte dans la langue choisie ;
- `tr("{nom} : port {port}").format(nom=…, port=…)` : jamais de f-string dans tr(), le
  texte à traduire doit être le même à chaque appel ;
- `trn("{n} carte", "{n} cartes", n).format(n=n)` : singulier ou pluriel ;
- `N_("Clair")` : marque un texte à traduire défini au chargement d'un module (constante,
  dictionnaire) ; on le traduit là où on l'affiche, avec tr(). Un tr() exécuté au
  chargement d'un module serait toujours en français : la langue n'est choisie qu'au
  lancement de l'interface (app/main.py), et ne change qu'au redémarrage.

Les traductions sont dans pepit/langues/<langue>.po (format gettext, à ouvrir avec Poedit
ou un éditeur de texte), tenus à jour par `python -m pepit.langues.extraire`.
Le journal technique (pepit.log) reste en français : c'est ce que lit le mainteneur.
"""

import os
import re
import string
from contextlib import contextmanager
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
SOURCE = "fr"                         # la langue des textes du code
LANGUES = {"fr": "Français", "en": "English"}     # chacune dans sa propre langue
SYSTEME = "systeme"
CLE = "apparence/langue"              # QSettings("pepit", "app") : SYSTEME ou un code

_langue = SOURCE
_textes = {}                          # texte français → traduction
_pluriels = {}                        # (singulier, pluriel) → [singulier, pluriel] traduits


def tr(texte):
    """Le texte dans la langue choisie (le texte lui-même s'il n'est pas traduit)."""
    return _textes.get(texte) or texte


def trn(singulier, pluriel, n):
    """Singulier ou pluriel selon n, dans la langue choisie. En français, 0 et 1 sont au
    singulier ; en anglais, 1 seulement."""
    traduits = _pluriels.get((singulier, pluriel))
    if traduits and all(traduits):
        return traduits[0] if n == 1 else traduits[1]
    return singulier if abs(n) < 2 else pluriel


@contextmanager
def en_francais():
    """Le temps du bloc, tr() et trn() rendent le français : pour ce qui est gardé dans un
    fichier (l'historique des périphériques), puis retraduit à l'affichage (retraduire)."""
    global _textes, _pluriels
    textes, pluriels = _textes, _pluriels
    _textes, _pluriels = {}, {}
    try:
        yield
    finally:
        _textes, _pluriels = textes, pluriels


def retraduire(texte, modeles=()):
    """Un texte gardé en français dans la langue choisie : traduit tel quel s'il est connu,
    sinon selon le premier modèle à champs qu'il suit (« {debut} à {fin} »), ses champs
    retraduits eux aussi. Un texte qui ne suit rien reste tel quel."""
    if not texte or texte in _textes:
        return _textes.get(texte) or texte
    for modele in modeles:
        motif, noms = "", []
        for avant, champ, _spec, _conv in string.Formatter().parse(modele):
            motif += re.escape(avant)
            if champ is not None:
                motif += f"(?P<{champ}>.+?)"
                noms.append(champ)
        m = re.fullmatch(motif, texte, re.S)
        if m and noms:
            traduit = _textes.get(modele) or modele
            return traduit.format(**{k: retraduire(v, modeles) for k, v in m.groupdict().items()})
    return texte


def N_(texte):
    """Marque un texte à traduire plus tard (tr() à l'affichage) ; le rend tel quel."""
    return texte


def langue():
    """Code de la langue choisie (« fr », « en »)."""
    return _langue


def langue_systeme(env=None):
    """La langue du bureau (LANGUAGE, LC_ALL, LC_MESSAGES, LANG) : le français s'il est
    demandé, l'anglais pour toute autre langue."""
    env = os.environ if env is None else env
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        valeur = env.get(var, "")
        for morceau in valeur.split(":"):
            code = morceau.split("_")[0].split(".")[0].lower()
            if code in ("", "c", "posix"):
                continue
            return code if code in LANGUES else "en"
    return "en"


def choisir(code=SYSTEME, dossier=DOSSIER):
    """Choisit la langue (un code de LANGUES, ou SYSTEME) et charge ses traductions.
    Rend le code retenu."""
    global _langue
    if code not in LANGUES:
        code = langue_systeme()
    _textes.clear()
    _pluriels.clear()
    if code != SOURCE:
        chemin = Path(dossier) / f"{code}.po"
        if chemin.exists():
            textes, pluriels = lire_po(chemin.read_text(encoding="utf-8"))
            _textes.update(textes)
            _pluriels.update(pluriels)
    _langue = code
    return code


# ---------------------------------------------------------------- fichiers .po
def _chaine(ligne):
    """« "texte avec \\"guillemets\\"\\n" » → le texte."""
    s = ligne.strip()
    if not (s.startswith('"') and s.endswith('"')):
        raise ValueError(f"chaîne attendue : {ligne!r}")
    s = s[1:-1]
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(s[i + 1], s[i + 1]))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def entrees_po(contenu):
    """Les entrées d'un fichier .po : [{"msgid": …, "msgid_plural": …, "msgstr": …,
    "msgstr[0]": …, "#:": [références], "#,": drapeaux}], en-tête compris (msgid vide)."""
    entrees, courante, champ = [], {}, None

    def fermer():
        nonlocal courante, champ
        if "msgid" in courante:
            entrees.append(courante)
        courante, champ = {}, None

    for ligne in contenu.splitlines():
        s = ligne.strip()
        if not s:
            fermer()
            continue
        if s.startswith("#"):
            if "msgid" in courante:
                fermer()
            if s.startswith("#:"):
                courante.setdefault("#:", []).extend(s[2:].split())
            elif s.startswith("#,"):
                courante.setdefault("#,", []).extend(f.strip() for f in s[2:].split(","))
            continue
        if s.startswith('"'):
            courante[champ] += _chaine(s)
            continue
        champ, _, reste = s.partition(" ")
        if champ == "msgid" and "msgid" in courante:
            fermer()
            champ = "msgid"
        courante[champ] = _chaine(reste)
    fermer()
    return entrees


def lire_po(contenu):
    """Contenu d'un .po → ({texte: traduction}, {(singulier, pluriel): [traductions]}).
    Les traductions vides et celles marquées « fuzzy » (à revoir) sont ignorées."""
    textes, pluriels = {}, {}
    for e in entrees_po(contenu):
        if not e["msgid"] or "fuzzy" in e.get("#,", []):
            continue
        if "msgid_plural" in e:
            pluriels[(e["msgid"], e["msgid_plural"])] = [e.get("msgstr[0]", ""),
                                                         e.get("msgstr[1]", "")]
        elif e.get("msgstr"):
            textes[e["msgid"]] = e["msgstr"]
    return textes, pluriels
