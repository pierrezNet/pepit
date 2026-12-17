"""Copie de l'écran de la carte des vitesses (arduino/carte_vitesses_bae146) : écran à
encre LilyGo T5 4,7", 16 niveaux de gris, 540 x 960 points à la verticale, polices Roboto
de la bibliothèque LilyGo-EPD47. Même dessin que `dessinerCarte()` du programme, point
pour point (la rotation du montage ne change pas l'image vue).
"""

from .polices import ROBOTO, ROBOTO12

LARGEUR, HAUTEUR = 540, 960
NOIR, BLANC = 0x0, 0xF
PREMIERE = 210                           # PAGE = 210 … VREF_0 = 223
(PAGE, VR_18, V2_18, VR_24, V2_24, VR_30, V2_30, VFTO, VER,
 VREF_33, VREF_30, VREF_24, VREF_18, VREF_0, NB_VALEURS) = range(15)
VARIABLES = tuple(range(PREMIERE, PREMIERE + NB_VALEURS))
GRAS = 2                                 # épaississement du texte blanc sur noir


def _div(a, b):
    """Division entière du C (vers zéro)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


class Encre:
    def __init__(self):
        self.points = bytearray([BLANC]) * (LARGEUR * HAUTEUR)

    def point(self, x, y, c):
        if 0 <= x < LARGEUR and 0 <= y < HAUTEUR:
            self.points[y * LARGEUR + x] = c

    def rectangle(self, x, y, w, h, c):
        x0, x1 = max(0, x), min(LARGEUR, x + w)
        if x1 <= x0:
            return
        ligne = bytes([c]) * (x1 - x0)
        for j in range(max(0, y), min(HAUTEUR, y + h)):
            self.points[j * LARGEUR + x0:j * LARGEUR + x1] = ligne

    def cadre(self, x, y, w, h, e, c):
        self.rectangle(x, y, w, e, c)
        self.rectangle(x, y + h - e, w, e, c)
        self.rectangle(x, y, e, h, c)
        self.rectangle(x + w - e, y, e, h, c)

    @staticmethod
    def largeur(police, texte):
        return sum(g[2] for g in map(police.glyphe, map(ord, texte)) if g)

    def texte(self, police, texte, x, y, fg, bg, gras=0):
        for c in texte:
            g = police.glyphe(ord(c))
            if g is None:
                continue
            w, h, avance, gauche, haut, niveaux = g
            for j in range(h):
                for i in range(w):
                    v = niveaux[j * w + i]
                    if not v:
                        continue
                    px, py = x + gauche + i, y - haut + j
                    if gras == 0:
                        self.point(px, py, bg + _div(v * (fg - bg), 15))
                    elif v >= 5:                     # assez couvert : plein, épaissi
                        for dy in range(gras + 1):
                            for dx in range(gras + 1):
                                self.point(px + dx, py + dy, fg)
            x += avance

    def centre(self, police, texte, x, y, w, h, fg, bg, gras=0):
        hauteur = _div(police.ascender * 72, 100)       # majuscules et chiffres
        self.texte(police, texte, x + _div(w - self.largeur(police, texte), 2) - _div(gras, 2),
                   y + _div(h + hauteur, 2) - _div(gras, 2), fg, bg, gras)

    def vitesse(self, indice, x, y, w, h):
        """« V » et son indice (R, 2, REF, FTO, ER), blanc sur noir."""
        lv, li = self.largeur(ROBOTO, "V"), self.largeur(ROBOTO12, indice)
        x0 = x + _div(w - lv - li - 2 - GRAS, 2)
        base = y + _div(h + _div(ROBOTO.ascender * 72, 100), 2) - _div(GRAS, 2)
        self.texte(ROBOTO, "V", x0, base, BLANC, NOIR, GRAS)
        self.texte(ROBOTO12, indice, x0 + lv + 2 + GRAS, base + 6, BLANC, NOIR, GRAS)

    def case_nombre(self, v, x, y, w, h):
        self.cadre(x, y, w, h, 3, NOIR)
        self.centre(ROBOTO, str(v) if v > 0 else "-", x, y, w, h, NOIR, BLANC)

    def case_texte(self, s, x, y, w, h):
        self.cadre(x, y, w, h, 3, NOIR)
        self.centre(ROBOTO, s, x, y, w, h, NOIR, BLANC)

    def deux_lignes(self, a, b, x, y, w, h):
        self.centre(ROBOTO12, a, x, y, w, _div(h, 2), BLANC, NOIR, GRAS)
        self.centre(ROBOTO12, b, x, y + _div(h, 2) - 4, w, _div(h, 2), BLANC, NOIR, GRAS)


def dessiner(valeurs):
    """La carte pour ces valeurs {variable: entier} ; sans aucune valeur reçue, la carte
    attend X-Plane. Rend l'Encre."""
    e = Encre()
    valeur = [int(valeurs.get(v, 0)) for v in VARIABLES]
    recu = any(v in valeurs for v in VARIABLES)
    M = 18
    X, TW = M, LARGEUR - 2 * M
    C, LH, HH = _div(TW, 3), 66, 64
    y = M

    masse = f"{valeur[PAGE]} kg" if recu else "attente X-Plane"
    e.cadre(X, y, TW, 96, 4, NOIR)
    e.centre(ROBOTO, masse, X, y, TW, 96, NOIR, BLANC)
    y += 96 + 16

    e.rectangle(X, y, TW, HH, NOIR)                     # décollage
    e.deux_lignes("TAKE-OFF", "FLAPS", X, y, C, HH)
    e.rectangle(X + C, y, 3, HH, BLANC)
    e.vitesse("R", X + C, y, C, HH)
    e.rectangle(X + 2 * C, y, 3, HH, BLANC)
    e.vitesse("2", X + 2 * C, y, C, HH)
    y += HH
    vr = (valeur[VR_18], valeur[VR_24], valeur[VR_30], 0)
    v2 = (valeur[V2_18], valeur[V2_24], valeur[V2_30], 0)
    for i, volets in enumerate(("18°", "24°", "30°", "-")):
        e.case_texte(volets, X, y, C, LH)
        e.case_nombre(vr[i], X + C - 3, y, C + 3, LH)
        e.case_nombre(v2[i], X + 2 * C - 3, y, C + 3, LH)
        y += LH - 3
    y += 12

    Q = _div(TW, 4)                                     # VFTO et VER
    e.rectangle(X, y, Q, LH, NOIR)
    e.vitesse("FTO", X, y, Q, LH)
    e.case_nombre(valeur[VFTO], X + Q, y, Q, LH)
    e.rectangle(X + 2 * Q, y, Q, LH, NOIR)
    e.vitesse("ER", X + 2 * Q, y, Q, LH)
    e.case_nombre(valeur[VER], X + 3 * Q, y, TW - 3 * Q, LH)
    y += LH + 12

    e.rectangle(X, y, TW, HH, NOIR)                     # atterrissage
    e.deux_lignes("LANDING", "FLAPS", X, y, C, HH)
    e.rectangle(X + C, y, 3, HH, BLANC)
    e.vitesse("REF", X + C, y, TW - C, HH)
    y += HH
    vref = (valeur[VREF_33], valeur[VREF_30], valeur[VREF_24], valeur[VREF_18], valeur[VREF_0])
    for i, volets in enumerate(("33°", "30°", "24°", "18°", "0°")):
        e.case_texte(volets, X, y, C, LH)
        e.case_nombre(vref[i], X + C - 3, y, TW - C + 3, LH)
        y += LH - 3
    return e


def image(valeurs):
    """(largeur, hauteur, pixels, format) : niveaux de gris sur 8 bits (« gris »)."""
    return LARGEUR, HAUTEUR, bytes(dessiner(valeurs).points).translate(GRIS), "gris"


GRIS = bytes(17 * (n & 0x0F) for n in range(256))      # 4 bits → 8 bits
