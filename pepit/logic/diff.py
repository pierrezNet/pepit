"""Avant / après d'un texte, ligne par ligne, pour montrer ce qu'une écriture va changer
dans un fichier avant de la faire (assistant d'assignation, propositions de l'assistant).

Sans Qt : gui/briques.VueDiff ne fait que dessiner ces lignes.
"""

import difflib

AJOUT, RETRAIT, PAREIL = "+", "-", " "


def lignes(avant, apres, contexte=None):
    """[(signe, texte)] : signe AJOUT, RETRAIT ou PAREIL. `avant` / `apres` : texte entier
    (ou None pour un fichier qui n'existe pas). `contexte` : nombre de lignes inchangées
    gardées autour de chaque changement (None : toutes) ; les coupures donnent (PAREIL, "…")."""
    a = (avant or "").splitlines()
    b = (apres or "").splitlines()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.extend((PAREIL, t) for t in a[i1:i2])
            continue
        out.extend((RETRAIT, t) for t in a[i1:i2])
        out.extend((AJOUT, t) for t in b[j1:j2])
    return out if contexte is None else _resserrer(out, contexte)


def _resserrer(out, contexte):
    """Ne garde que `contexte` lignes inchangées autour des changements."""
    change = [i for i, (s, _t) in enumerate(out) if s != PAREIL]
    if not change:
        return []
    garde = set()
    for i in change:
        garde.update(range(max(0, i - contexte), min(len(out), i + contexte + 1)))
    res, coupe = [], False
    for i, ligne in enumerate(out):
        if i in garde:
            res.append(ligne)
            coupe = False
        elif not coupe:
            res.append((PAREIL, "…"))
            coupe = True
    return res


def ajout(texte):
    """Tout `texte` en lignes ajoutées (nouvelle commande, nouveau fichier)."""
    return lignes(None, texte)
