"""Copie de l'écran du compas magnétique (arduino/compas_bae146) : ESP32 et écran rond
DFRobot de 128 x 128 points en RGB565. Même dessin que `ecranEtat()` du programme :
boule sombre, tambour gradué lissé (étiquettes de etiquettes.h), penché d'inclinaison et
décalé d'assiette, éclairé par le jour et la lampe ; repère vertical orange.

La carte fait glisser le tambour d'une valeur reçue à la suivante ; l'aperçu, lui, dessine
directement la dernière valeur (l'image où la carte s'arrête).
"""

import math

from .polices import ETIQUETTES

LARGEUR = HAUTEUR = W = H = 128
ROND = True                              # l'écran est rond : le reste ne se voit pas
VAR_CAP, VAR_ROULIS, VAR_TANGAGE, VAR_LAMPE, VAR_JOUR = 230, 231, 232, 233, 234
VARIABLES = (VAR_CAP, VAR_ROULIS, VAR_TANGAGE, VAR_LAMPE, VAR_JOUR)
PLEIN_JOUR = 50.0

BOULE_JOUR, BOULE_LAMPE = (26, 26, 28), (34, 20, 8)
GRAVURE_JOUR, GRAVURE_LAMPE = (235, 235, 225), (255, 185, 105)
REPERE_JOUR = (255, 140, 0)
NUIT = 0.05


def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


TEXTE = rgb(170, 170, 170)
CX = CY = 64
FENETRE_Y, FENETRE_H = 37, 54
RAYON = 80.0
BUTEE, EFFET = 18.0, 0.5
MARGE = 24
BANDE_W, BANDE_H = W + 2 * MARGE, FENETRE_H
BP = BANDE_W + 2
ECLAIRAGE_W = 2 * (W + 2 * MARGE)


def _constrain(v, bas, haut):
    return bas if v < bas else haut if v > haut else v


def _lround(x):
    return int(math.floor(x + 0.5)) if x >= 0 else -int(math.floor(-x + 0.5))


def _vers565(c):
    return rgb(*(int(_constrain(v, 0, 255)) for v in c))


def ecart(a):
    a = math.fmod(a + 180.0, 360.0)
    if a < 0:
        a += 360.0
    return a - 180.0


def _volume():
    v = bytearray(W * H)
    for y in range(H):
        for x in range(W):
            dx, dy = (x + 0.5 - CX) / 64.0, (y + 0.5 - CY) / 64.0
            d2 = dx * dx + dy * dy
            v[y * W + x] = int(255 * (0.2 + 0.8 * math.sqrt(1 - d2) if d2 < 1 else 0.2))
    return bytes(v)


_VOLUME = None


class Compas:
    def __init__(self, jour=1.0, lampe=0.0):
        global _VOLUME
        if _VOLUME is None:
            _VOLUME = _volume()
        self.jour, self.lampe = jour, lampe
        self._eclairage()
        self.fb = list(self.fond)
        self.bande = bytearray((BANDE_H + 2) * BP)

    def _lumiere(self, diurne, sous_lampe):
        j = NUIT + (1 - NUIT) * self.jour
        return tuple(d * j + s * self.lampe for d, s in zip(diurne, sous_lampe))

    def _eclairage(self):
        g = self._lumiere(GRAVURE_JOUR, GRAVURE_LAMPE)
        self.eclairage = []
        for i in range(ECLAIRAGE_W):
            t = (i - ECLAIRAGE_W // 2) / RAYON
            f = 0.25 + 0.75 * (math.sqrt(1 - t * t) if abs(t) < 1 else 0)
            self.eclairage.append(_vers565(tuple(c * f for c in g)))
        b = self._lumiere(BOULE_JOUR, BOULE_LAMPE)
        teintes = [_vers565(tuple(c * (n / 255.0) for c in b)) for n in range(256)]
        self.fond = [teintes[n] for n in _VOLUME]
        r = self._lumiere(REPERE_JOUR, tuple(c * 0.8 for c in REPERE_JOUR))
        self.couleur_repere = _vers565(r)

    # --------------------------------------------------------------- dessin
    def point(self, x, y, c):
        if 0 <= x < W and 0 <= y < H:
            self.fb[y * W + x] = c

    def repere(self, ya, yb):
        for y in range(ya, yb + 1):
            self.point(CX - 1, y, self.couleur_repere)
            self.point(CX, y, self.couleur_repere)

    def boitier(self):
        self.fb = list(self.fond)
        self.repere(0, H - 1)

    def melanger(self, x, y, c, a):
        if x < 0 or x >= W or y < 0 or y >= H or a <= 0.004:
            return
        f = self.fb[y * W + x]
        if a >= 0.996:
            self.fb[y * W + x] = c
            return
        r = int(((f >> 11) & 0x1F) + (((c >> 11) & 0x1F) - ((f >> 11) & 0x1F)) * a)
        g = int(((f >> 5) & 0x3F) + (((c >> 5) & 0x3F) - ((f >> 5) & 0x3F)) * a)
        b = int((f & 0x1F) + ((c & 0x1F) - (f & 0x1F)) * a)
        self.fb[y * W + x] = (r << 11) | (g << 5) | b

    @staticmethod
    def _colonnes(e, cx, sx):
        """Colonnes d'écran d'une étiquette tassée par sx : [(X, [(k, part)])]."""
        largeur = e[0]
        larg = largeur * sx
        xl = cx - larg / 2
        out = []
        for X in range(math.floor(xl), math.floor(xl + larg) + 1):
            s0 = (max(X, xl) - xl) / sx
            s1 = (min(X + 1, xl + larg) - xl) / sx
            if s1 <= s0:
                continue
            parts = []
            k = int(s0)
            while k < largeur and k < s1:
                parts.append((k, min(k + 1, s1) - max(k, s0)))
                k += 1
            out.append((X, parts))
        return out

    def poser(self, e, cx, y, sx, c):
        """Étiquette lissée centrée sur cx, haut en y, tassée par sx, mêlée au fond."""
        if e is None or sx <= 0.05:
            return
        largeur, hauteur, opacite = e
        for X, parts in self._colonnes(e, cx, sx):
            for r in range(hauteur):
                ligne = r * largeur
                somme = sum(p * opacite[ligne + k] for k, p in parts)
                self.melanger(X, y + r, c, somme * sx / 255.0)

    # --------------------------------------------------------------- tambour
    def encrer(self, x, y, a):
        x += MARGE
        if x < 0 or x >= BANDE_W or y < 0 or y >= BANDE_H or a <= 0.004:
            return
        i = (y + 1) * BP + x + 1
        v = self.bande[i]
        n = v + int((255 - v) * min(a, 1.0))
        self.bande[i] = 255 if n > 255 else n

    def trait_bande(self, x, l, ya, yb):
        for col in range(math.floor(x), math.floor(x + l) + 1):
            part = min(col + 1, x + l) - max(col, x)
            for y in range(ya, yb + 1):
                self.encrer(col, y, part)

    def poser_bande(self, e, cx, y, sx):
        if e is None or sx <= 0.05:
            return
        largeur, hauteur, opacite = e
        for X, parts in self._colonnes(e, cx, sx):
            for r in range(hauteur):
                ligne = r * largeur
                somme = sum(p * opacite[ligne + k] for k, p in parts)
                self.encrer(X, y + r, somme * sx / 255.0)

    def tambour(self, cap):
        self.bande = bytearray((BANDE_H + 2) * BP)
        for m in range(0, 360, 10):
            d = ecart(m - cap)
            if abs(d) > 80:
                continue
            a = math.radians(d)
            f = math.cos(a)
            x = CX - RAYON * math.sin(a)
            longueur = 13 if m % 30 == 0 else 8
            epaisseur = (3.0 if m % 30 == 0 else 2.0) * max(f, 0.5)
            self.trait_bande(x - epaisseur / 2, epaisseur, 3, 2 + longueur)
            if m % 30 == 0:
                t = {0: "N", 90: "E", 180: "S", 270: "W"}.get(m, str(m // 10))
                self.poser_bande(ETIQUETTES.get(t), x, 20, 0.85 * f)

    @staticmethod
    def lignes_rose(roulis, tangage):
        a = math.radians(roulis)
        decal = 64.0 * math.sin(math.radians(tangage))
        ext = BANDE_H / 2.0 * abs(math.cos(a)) + BANDE_W / 2.0 * abs(math.sin(a)) + 2
        return max(0, math.floor(CY + decal - ext)), min(H - 1, math.ceil(CY + decal + ext))

    def composer(self, roulis, tangage, ya, yb):
        a = math.radians(roulis)
        c, s = math.cos(a), math.sin(a)
        decal = 64.0 * math.sin(math.radians(tangage))
        dbx, dby = _lround(c * 65536), _lround(s * 65536)
        bande, eclairage, fond, fb = self.bande, self.eclairage, self.fond, self.fb
        for y in range(ya, yb + 1):
            dy, dx = y + 0.5 - CY - decal, 0.5 - CX
            u, v = dx * c - dy * s, dx * s + dy * c
            bx = _lround((u + CX + MARGE - 0.5 + 1) * 65536)
            by = _lround((v + BANDE_H / 2.0 - 0.5 + 1) * 65536)
            base = y * W
            for x in range(W):
                x0, y0 = bx >> 16, by >> 16
                px = fond[base + x]
                if 0 <= x0 < BP - 1 and 0 <= y0 < BANDE_H + 1:
                    fx, fy = (bx >> 8) & 0xFF, (by >> 8) & 0xFF
                    p0 = y0 * BP + x0
                    haut = bande[p0] * (256 - fx) + bande[p0 + 1] * fx
                    bas = bande[p0 + BP] * (256 - fx) + bande[p0 + BP + 1] * fx
                    al = (haut * (256 - fy) + bas * fy) >> 16
                    if al > 1:
                        iu = x0 - 1 - MARGE - CX + ECLAIRAGE_W // 2
                        e = eclairage[0 if iu < 0 else ECLAIRAGE_W - 1 if iu >= ECLAIRAGE_W else iu]
                        r = (px >> 11) + ((((e >> 11) - (px >> 11)) * al) >> 8)
                        g = ((px >> 5) & 0x3F) + (((((e >> 5) & 0x3F) - ((px >> 5) & 0x3F)) * al) >> 8)
                        b = (px & 0x1F) + ((((e & 0x1F) - (px & 0x1F)) * al) >> 8)
                        px = (r << 11) | (g << 5) | b
                fb[base + x] = px
                bx += dbx
                by += dby
        self.repere(ya, yb)


def dessiner(valeurs):
    """L'écran pour ces valeurs {variable: entier}, comme la carte une fois arrêtée sur
    elles ; sans cap reçu, la carte écrit ATTENTE. Rend le Compas (fb : RGB565)."""
    lampe = _constrain(valeurs.get(VAR_LAMPE, 0) / 100.0, 0.0, 1.0)
    jour = _constrain(valeurs[VAR_JOUR] / PLEIN_JOUR, 0.0, 1.0) if VAR_JOUR in valeurs else 1.0
    compas = Compas(jour, lampe)
    compas.boitier()
    if VAR_CAP not in valeurs:
        for i in range(FENETRE_Y * W, (FENETRE_Y + FENETRE_H) * W):   # pas de repère
            compas.fb[i] = compas.fond[i]
        e = ETIQUETTES.get("ATTENTE")
        compas.poser(e, CX, FENETRE_Y + (FENETRE_H - e[1]) // 2, 1.0, TEXTE)
        return compas
    cap = (int(valeurs[VAR_CAP]) % 3600) / 10.0
    roulis = EFFET * _constrain(int(valeurs.get(VAR_ROULIS, 0)) / 10.0, -BUTEE, BUTEE)
    tangage = EFFET * _constrain(int(valeurs.get(VAR_TANGAGE, 0)) / 10.0, -BUTEE, BUTEE)
    compas.tambour(cap)
    ya, yb = compas.lignes_rose(roulis, tangage)
    compas.composer(roulis, tangage, ya, yb)
    return compas


def _vers888():
    rouge = [((n << 3) | (n >> 2)) for n in range(32)]
    vert = [((n << 2) | (n >> 4)) for n in range(64)]
    return rouge, vert


_R5, _V6 = _vers888()


def image(valeurs):
    """(largeur, hauteur, pixels, format) : RVB sur 8 bits par composante (« rvb »)."""
    out = bytearray(W * H * 3)
    for i, p in enumerate(dessiner(valeurs).fb):
        out[3 * i] = _R5[p >> 11]
        out[3 * i + 1] = _V6[(p >> 5) & 0x3F]
        out[3 * i + 2] = _R5[p & 0x1F]
    return W, H, bytes(out), "rvb"
