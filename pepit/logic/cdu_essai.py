"""Page d'essai d'un MCDU de BAe 146, à montrer sur l'écran du CDU sans X-Plane : de quoi
vérifier la sortie vidéo, le cadrage dans la découpe de la façade et l'alignement des lignes
sur les touches LSK, les couleurs, les deux tailles de caractères et la vidéo inverse.

Même forme que CduScreen.lines() : [(texte, [style par caractère])] ; style : bit 7 gros
caractère, bit 6 vidéo inverse, bits 0-2 couleur (logic/cdu_screen.py).
"""

from .. import langues
from ..langues import N_, tr
from .cdu_screen import COLUMNS, LINES

CYAN, ROUGE, JAUNE, VERT, MAGENTA, AMBRE, BLANC = 1, 2, 3, 4, 5, 6, 7
GROS, INVERSE = 0x80, 0x40

# six paires étiquette / donnée, face aux touches LSK : (gauche, droite) ;
# chaque côté : (étiquette, donnée, style de la donnée)
PAIRES = (
    ((N_("ORIGINE"), "EGLC", GROS | CYAN), (N_("DESTINATION"), "EBBR", GROS | CYAN)),
    ((N_("NIVEAU"), "FL250", GROS | VERT), (N_("VITESSE"), "M.70", GROS | VERT)),
    ((N_("COULEURS"), N_("BLANC"), GROS | BLANC), ("", N_("JAUNE"), GROS | JAUNE)),
    (("", N_("CYAN"), GROS | CYAN), ("", N_("MAGENTA"), GROS | MAGENTA)),
    (("", N_("VERT"), GROS | VERT), ("", N_("AMBRE"), GROS | AMBRE)),
    ((N_("TAILLE"), N_("PETITS"), BLANC), ("", N_("ROUGE"), GROS | ROUGE)),
)
JEUX = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "0123456789 .,/-+*()[]<>#")


def _ligne(colonnes):
    return [" "] * colonnes, [0] * colonnes


def _poser(ligne, col, texte, style):
    caracteres, styles = ligne
    for k, ch in enumerate(texte):
        if 0 <= col + k < len(caracteres):
            caracteres[col + k] = ch
            styles[col + k] = style


def page(colonnes=COLUMNS, lignes=LINES):
    """La page d'essai, ajustée à l'écran (16 × 24 : FMS d'X-Plane ; 14 × 25 : UFMC)."""
    traduit = langues.tr                     # textes des PAIRES (N_)
    rangs = [_ligne(colonnes) for _ in range(lignes)]
    titre = tr("BAE 146 PAGE D'ESSAI")[:colonnes - 4]
    _poser(rangs[0], (colonnes - 3 - len(titre)) // 2, titre, GROS | BLANC)
    _poser(rangs[0], colonnes - 3, "1/1", BLANC)
    for k, (gauche, droite) in enumerate(PAIRES):
        etiquette, donnee = 1 + 2 * k, 2 + 2 * k
        if donnee >= lignes - 1:
            break
        (eg, dg, sg), (ed, dd, sd) = gauche, droite
        if eg:
            _poser(rangs[etiquette], 1, traduit(eg), BLANC)
        if ed:
            _poser(rangs[etiquette], colonnes - 1 - len(traduit(ed)), traduit(ed), BLANC)
        _poser(rangs[donnee], 0, "<" + traduit(dg), sg)
        texte = traduit(dd) + ">"
        _poser(rangs[donnee], colonnes - len(texte), texte, sd)
    for j, r in enumerate(range(2 + 2 * len(PAIRES) - 1, lignes - 1)):
        if r > 0:
            _poser(rangs[r], 0, JEUX[j % len(JEUX)][:colonnes], GROS | AMBRE)
    bas = f"[{tr('VIDEO INVERSE').center(colonnes - 2)[:colonnes - 2]}]"
    _poser(rangs[lignes - 1], 0, bas, GROS | INVERSE | BLANC)
    return [("".join(c), s) for c, s in rangs]
