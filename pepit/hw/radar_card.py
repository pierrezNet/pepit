"""Écran du radar météo (Arduino Mega + écran 480 x 320, arduino/radar_bae146) : géométrie
et trames envoyées par le port série. Le même écran sait aussi dessiner une page (le GNS 430
du C172, logic/page_gns430.py) : textes et rectangles placés par Pepit.

L'image est découpée en cellules de 4 x 4 pixels : 120 colonnes, 80 lignes. Chaque cellule
porte un niveau d'écho de 0 à 15 (0 rien, 1 vert, 2 jaune, 3 rouge, 4 magenta). Pepit
n'envoie que les lignes qui ont changé ; la carte dessine, puis répond ACK (0x06), et la
trame suivante part seulement alors (le Mega n'a que 64 octets de tampon série).

Trame : 0xA5 0x5A, type, longueur, données, somme (ou exclusif des données).
- « L » : ligne de cellules : n° de ligne, puis 60 octets (2 cellules par octet, la
  première dans les 4 bits de poids fort) ;
- « P » : paramètres : portée en NM (2 octets, poids fort d'abord ; 0xFFFF : mire de TEST),
  mode (0 OFF, 1 STBY,
  2 WX, 3 CYC, 4 MAP), tilt en dixièmes de degré (2 octets signés ; 0x7FFF : inconnu) ;
- « E » : effacer tous les échos.

Mode page (la carte y passe à la première trame « K », et revient au radar à la première
trame « P », « L » ou « E ») ; couleurs en RGB565, 2 octets, poids fort d'abord :
- « K » : effacer toute la page : couleur ;
- « R » : rectangle plein : x, y, largeur, hauteur (2 octets chacun), couleur ;
- « T » : texte : x, y (2 octets chacun), taille (1 : 6 x 8 pixels par caractère), couleur,
  fond, puis les caractères (police 5 x 7 de la carte : CARACTERES ; « ^ » donne « ° »).
"""

import math

LARGEUR, HAUTEUR = 480, 320
CELLULE = 4
COLONNES, LIGNES = LARGEUR // CELLULE, HAUTEUR // CELLULE      # 120 x 80
ANTENNE = (240, 304)            # pixel de l'antenne (bas, centre)
RAYON = 280                     # portée maximale, en pixels
SECTEUR = 60                    # ± degrés de part et d'autre de l'axe
RAYON_MIN = 20                  # pixels : autour de l'antenne, le symbole de l'avion

ACK = 0x06
ENTETE = b"\xa5\x5a"
MODES = {"arret": 0, "veille": 1, "wx": 2, "cyc": 3, "carte": 4}
TILT_INCONNU = 0x7FFF
PORTEE_TEST = 0xFFFF


TEXTE_MAX = 48                  # caractères par trame « T » (tampon de 64 octets de la carte)
CARACTERES = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-.:?+^ /"     # comme police.h


def rgb(r, g, b):
    """Couleur RGB565, comme rgb() d'ecran.h."""
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def _mot(v):
    v = int(v) & 0xFFFF
    return bytes([v >> 8, v & 0xFF])


def trame(kind, payload=b""):
    somme = 0
    for b in payload:
        somme ^= b
    return ENTETE + bytes([ord(kind), len(payload)]) + bytes(payload) + bytes([somme])


def ligne(n, niveaux):
    """Ligne n de cellules (COLONNES niveaux de 0 à 15)."""
    if len(niveaux) != COLONNES:
        raise ValueError(f"{COLONNES} cellules attendues, {len(niveaux)} reçues")
    data = bytearray([n])
    for i in range(0, COLONNES, 2):
        data.append(((niveaux[i] & 0x0F) << 4) | (niveaux[i + 1] & 0x0F))
    return trame("L", data)


def parametres(portee_nm, mode="wx", tilt=None):
    """`portee_nm` : en NM, ou None pour la mire de TEST."""
    p = PORTEE_TEST if portee_nm is None else int(portee_nm)
    t = TILT_INCONNU if tilt is None else int(round(tilt * 10)) & 0xFFFF
    return trame("P", bytes([(p >> 8) & 0xFF, p & 0xFF, MODES[mode], (t >> 8) & 0xFF, t & 0xFF]))


def effacer():
    return trame("E")


def cellules_du_secteur(secteur=SECTEUR, marge_bas=0):
    """{(ligne, colonne): (distance 0..1, angle en degrés depuis l'axe)} des cellules dont le
    centre est dans le secteur balayé ; les autres restent noires. `marge_bas` : pixels
    laissés libres au-dessus du bas de l'écran (légendes)."""
    out = {}
    cx, cy = ANTENNE
    for row in range(LIGNES):
        for col in range(COLONNES):
            dx = col * CELLULE + CELLULE / 2 - cx
            dy = cy - (row * CELLULE + CELLULE / 2)
            if dy <= marge_bas:
                continue
            r = (dx * dx + dy * dy) ** 0.5
            if r > RAYON or r < RAYON_MIN:
                continue
            angle = math.degrees(math.atan2(dx, dy))
            if abs(angle) <= secteur:
                out[(row, col)] = (r / RAYON, angle)
    return out


# ---------------------------------------------------------------- mode page
def effacer_page(couleur=0):
    return trame("K", _mot(couleur))


def rectangle(x, y, largeur, hauteur, couleur):
    return trame("R", _mot(x) + _mot(y) + _mot(largeur) + _mot(hauteur) + _mot(couleur))


def texte(x, y, chaine, taille=2, couleur=0xFFFF, fond=0):
    """Texte à la police de la carte : minuscules mises en majuscules, caractère inconnu → « ? »."""
    chaine = "".join(c if c in CARACTERES else "?" for c in str(chaine).upper())
    if len(chaine) > TEXTE_MAX:
        raise ValueError(f"texte trop long pour une trame ({len(chaine)} > {TEXTE_MAX})")
    return trame("T", _mot(x) + _mot(y) + bytes([int(taille)]) + _mot(couleur) + _mot(fond)
                 + chaine.encode("ascii"))
