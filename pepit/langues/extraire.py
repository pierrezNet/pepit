"""Tient à jour les fichiers de traduction (pepit/langues/<langue>.po) à partir du code.

    python -m pepit.langues.extraire          # met à jour en.po, dit ce qui manque
    python -m pepit.langues.extraire --verifier   # ne modifie rien ; échoue si en retard

Lit tout le code de pepit/ (sans l'exécuter) et relève les textes de tr(), trn() et N_().
Les traductions déjà faites sont gardées ; un texte nouveau arrive avec une traduction
vide ; un texte qui a disparu du code est retiré. Signale aussi les appels qui ne peuvent
pas être traduits : texte calculé (f-string, variable) au lieu d'un texte écrit, ou tr()
exécuté au chargement d'un module (il faut alors N_(), puis tr() à l'affichage).
"""

import ast
import re
import string
import sys
from pathlib import Path

from . import DOSSIER, LANGUES, SOURCE, entrees_po

RACINE = DOSSIER.parent                   # pepit/
FONCTIONS = {"tr": 1, "N_": 1, "trn": 2}  # nom → nombre de textes en tête des arguments
CHAMP = re.compile(r"\{(\w*)[^{}]*\}")    # {nom}, {nom:.1f}, {}


class Texte:
    __slots__ = ("msgid", "pluriel", "refs")

    def __init__(self, msgid, pluriel=None):
        self.msgid, self.pluriel, self.refs = msgid, pluriel, []


def _dans_une_fonction(pile):
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) for n in pile)


def relever(racine=RACINE):
    """→ (textes {(msgid, pluriel): Texte}, problèmes [« fichier:ligne : quoi »])."""
    textes, problemes = {}, []
    for chemin in sorted(Path(racine).rglob("*.py")):
        rel = chemin.relative_to(racine.parent).as_posix()
        arbre = ast.parse(chemin.read_text(encoding="utf-8"), filename=rel)

        def visiter(noeud, pile):
            if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name) \
                    and noeud.func.id in FONCTIONS:
                nom, n = noeud.func.id, FONCTIONS[noeud.func.id]
                args = noeud.args[:n]
                ou = f"{rel}:{noeud.lineno}"
                if len(args) < n or not all(isinstance(a, ast.Constant) and isinstance(a.value, str)
                                            for a in args):
                    problemes.append(f"{ou} : {nom}() attend un texte écrit tel quel "
                                     "(pas de f-string ni de variable ; .format() après)")
                else:
                    if nom != "N_" and not _dans_une_fonction(pile):
                        problemes.append(f"{ou} : {nom}() au chargement du module, toujours en "
                                         "français : N_() ici, tr() à l'affichage")
                    cle = (args[0].value, args[1].value if n == 2 else None)
                    textes.setdefault(cle, Texte(*cle)).refs.append(ou)
            for enfant in ast.iter_child_nodes(noeud):
                visiter(enfant, pile + [noeud])

        visiter(arbre, [])
    return textes, problemes


# ---------------------------------------------------------------- écriture du .po
def _po(texte):
    """Un texte → ses lignes .po (« "…" », coupé aux retours à la ligne)."""
    echappe = texte.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t")
    morceaux = echappe.split("\n")
    lignes = [m + "\\n" for m in morceaux[:-1]] + ([morceaux[-1]] if morceaux[-1] else [])
    if len(lignes) <= 1:
        return [f'"{lignes[0] if lignes else ""}"']
    return ['""'] + [f'"{l}"' for l in lignes]


def _champ(nom, texte):
    lignes = _po(texte)
    return [f"{nom} {lignes[0]}"] + lignes[1:]


def ecrire_po(textes, anciennes, langue):
    """Le contenu du .po : les textes du code, avec les traductions déjà faites."""
    out = [f"# Traduction de Pepit : {LANGUES[langue]}.",
           "# Fichier tenu par « python -m pepit.langues.extraire » : seules les lignes",
           "# msgstr sont à écrire (Poedit ou un éditeur de texte).",
           'msgid ""', 'msgstr ""',
           '"Content-Type: text/plain; charset=UTF-8\\n"',
           f'"Language: {langue}\\n"',
           '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"', ""]
    def ordre(cle):
        fichier, _, ligne = textes[cle].refs[0].rpartition(":")
        return fichier, int(ligne)

    for cle in sorted(textes, key=ordre):
        t = textes[cle]
        ancienne = anciennes.get(cle, {})
        fichiers = dict.fromkeys(r.rpartition(":")[0] for r in t.refs)   # sans les lignes :
        out.append("#: " + " ".join(fichiers))                         # moins de changements
        if "fuzzy" in ancienne.get("#,", []):
            out.append("#, fuzzy")
        out += _champ("msgid", t.msgid)
        if t.pluriel is None:
            out += _champ("msgstr", ancienne.get("msgstr", ""))
        else:
            out += _champ("msgid_plural", t.pluriel)
            out += _champ("msgstr[0]", ancienne.get("msgstr[0]", ""))
            out += _champ("msgstr[1]", ancienne.get("msgstr[1]", ""))
        out.append("")
    return "\n".join(out)


def champs(texte):
    """Les champs {…} d'un texte, triés (pour comparer un texte et sa traduction). Les
    accolades doublées ({{…}}) s'affichent telles quelles : ce ne sont pas des champs."""
    try:
        return sorted(nom for _, nom, _, _ in string.Formatter().parse(texte) if nom is not None)
    except ValueError:                  # texte jamais passé à format() : « {a: {b: …}} »
        return sorted(CHAMP.findall(texte))


def bilan(contenu):
    """→ (non traduits, champs qui diffèrent) : listes de « msgid »."""
    manquants, champs_faux = [], []
    for e in entrees_po(contenu):
        if not e["msgid"]:
            continue
        traductions = ([e.get("msgstr[0]", ""), e.get("msgstr[1]", "")]
                       if "msgid_plural" in e else [e.get("msgstr", "")])
        if not all(traductions) or "fuzzy" in e.get("#,", []):
            manquants.append(e["msgid"])
            continue
        sources = [e["msgid"], e.get("msgid_plural", e["msgid"])]
        for s, t in zip(sources, traductions):
            if champs(s) != champs(t) and not ("{n}" not in t and champs(s) == ["n"]):
                champs_faux.append(e["msgid"])
                break
    return manquants, champs_faux


def mettre_a_jour(langue, racine=RACINE, dossier=DOSSIER):
    """Réécrit <langue>.po ; → (contenu, changé, problèmes)."""
    textes, problemes = relever(racine)
    chemin = Path(dossier) / f"{langue}.po"
    avant = chemin.read_text(encoding="utf-8") if chemin.exists() else ""
    anciennes = {(e["msgid"], e.get("msgid_plural")): e for e in entrees_po(avant) if e["msgid"]}
    contenu = ecrire_po(textes, anciennes, langue)
    return contenu, contenu != avant, problemes


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    verifier = "--verifier" in argv
    code = 0
    for langue in LANGUES:
        if langue == SOURCE:
            continue
        contenu, change, problemes = mettre_a_jour(langue)
        for p in problemes:
            print(p)
        if problemes:
            code = 1
        chemin = DOSSIER / f"{langue}.po"
        if change:
            if verifier:
                print(f"{chemin.name} n'est pas à jour : python -m pepit.langues.extraire")
                code = 1
            else:
                chemin.write_text(contenu, encoding="utf-8")
                print(f"{chemin.name} mis à jour")
        manquants, faux = bilan(contenu)
        print(f"{chemin.name} : {len(manquants)} texte(s) sans traduction, "
              f"{len(faux)} aux champs {{…}} différents")
        for m in faux:
            print(f"  champs différents : {m!r}")
    return code


if __name__ == "__main__":
    sys.exit(main())
