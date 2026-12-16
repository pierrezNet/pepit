"""Copie de l'écran du radar météo : les trames envoyées à la carte (hw/radar_card.py) sont
rejouées ici comme le programme de la carte les dessine (arduino/radar_bae146), au pixel
près : secteur, arcs, avion, légendes, échos, et la page du GNS 430. La page Simulateur
montre cette copie ; elle ne demande pas la carte, ni X-Plane.

Ce module ne connaît pas Qt : l'image est un tableau de pixels RGB565 (`octets()`), que
la vue montre telle quelle. Une commande qui dessine sur cet écran (radar, page GNS 430)
hérite de `SurEcranRadar` : ses trames passent aussi par la copie, dès qu'on la demande.

Les calculs suivent le programme de la carte ligne à ligne (mêmes nombres entiers,
mêmes arrondis) : changer le dessin là-bas, c'est le changer ici aussi
(tests/test_radar_miroir.py compare les constantes et la police).
"""

from array import array

from . import radar_card as carte

LARGEUR, HAUTEUR = carte.LARGEUR, carte.HAUTEUR
CELLULE, COLONNES, LIGNES = carte.CELLULE, carte.COLONNES, carte.LIGNES
CX, CY = carte.ANTENNE
RAYON = carte.RAYON
ANNEAUX = (RAYON // 4, RAYON // 2, 3 * RAYON // 4, RAYON)

rgb = carte.rgb
NOIR = 0
ARC, TEXTE_ARC = rgb(40, 110, 200), rgb(90, 160, 230)
VERT, JAUNE, ROUGE, MAGENTA = rgb(0, 200, 0), rgb(230, 220, 0), rgb(230, 0, 0), rgb(230, 0, 230)
BLANC, CYAN, GRIS = rgb(255, 255, 255), rgb(0, 220, 220), rgb(120, 120, 120)
COULEURS = (NOIR, VERT, JAUNE, ROUGE, MAGENTA)
NOMS_MODES = ("OFF", "STBY", "WX", "CYC", "MAP")
INCONNU = carte.CARACTERES.index("?")

# Police 5 x 7 de la carte (police.h) : une ligne de 5 points par octet, bit 4 à gauche
POLICE = (
    (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E), (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F), (0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E),
    (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02), (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E), (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E), (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11), (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E), (0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C),
    (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F), (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F), (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E), (0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C),
    (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11), (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11), (0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11),
    (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E), (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D), (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E), (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E), (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    (0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A), (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04), (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00), (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C),
    (0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00), (0x0E, 0x11, 0x01, 0x02, 0x04, 0x00, 0x04),
    (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00), (0x0C, 0x12, 0x12, 0x0C, 0x00, 0x00, 0x00),
    (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00), (0x01, 0x01, 0x02, 0x04, 0x08, 0x10, 0x10),
)


def _div(a, b):
    """Division entière du C : tronquée vers zéro (Python arrondit vers le bas)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def trace(dx, dy):
    """Le point (dx, dy) depuis l'antenne est-il sur un arc ou un bord du secteur ?"""
    if dy <= 0:
        return False
    ax = abs(dx)
    if ax * 1000 > dy * 1732 + 1000:
        return False
    r2 = ax * ax + dy * dy
    if r2 > (RAYON + 1) * (RAYON + 1):
        return False
    if abs(ax * 500 - dy * 866) < 500:
        return True
    if ax * 1000 > dy * 1732:
        return False
    return any(abs(r2 - a * a) < a for a in ANNEAUX)


def cellule_tracee(x0, y0):
    rmin, rmax = None, 0
    bmin, bmax = None, None
    for k in range(4):
        dx, dy = x0 + (k & 1) * CELLULE - CX, CY - (y0 + (k >> 1) * CELLULE)
        r2 = dx * dx + dy * dy
        rmin = r2 if rmin is None else min(rmin, r2)
        rmax = max(rmax, r2)
        b = abs(dx) * 500 - dy * 866
        bmin = b if bmin is None else min(bmin, b)
        bmax = b if bmax is None else max(bmax, b)
    if any(a * a + a >= rmin and a * a - a <= rmax for a in ANNEAUX):
        return True
    return bmin <= 3000 and bmax >= -3000


TRACEES = frozenset((row, col) for row in range(LIGNES) for col in range(COLONNES)
                    if cellule_tracee(col * CELLULE, row * CELLULE))


class EcranRadar:
    """L'écran de la carte : ses pixels (RGB565) et ce qu'elle retient entre deux trames."""

    def __init__(self):
        self.pixels = array("H", [NOIR]) * (LARGEUR * HAUTEUR)
        self.niveaux = [[0] * COLONNES for _ in range(LIGNES)]
        self.portee = 0
        self.mode = 0xFF                 # inconnu : la carte vient de démarrer
        self.tilt = carte.TILT_INCONNU
        self.page = False                # l'écran montre une page, pas le radar
        self.version = 0                 # change à chaque trame dessinée
        self._etat, self._type, self._donnees, self._longueur = 0, 0, bytearray(), 0
        self.tout_redessiner()

    # ------------------------------------------------------------ pixels
    def octets(self):
        """Les pixels, ligne par ligne, 2 octets RGB565 chacun (ordre de la machine)."""
        return self.pixels.tobytes()

    def pixel(self, x, y):
        return self.pixels[y * LARGEUR + x]

    def remplir(self, x, y, w, h, c):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(LARGEUR, x + w), min(HAUTEUR, y + h)
        if w <= 0 or h <= 0 or x1 <= x0 or y1 <= y0:
            return
        bande = array("H", [c]) * (x1 - x0)
        for yy in range(y0, y1):
            self.pixels[yy * LARGEUR + x0:yy * LARGEUR + x1] = bande

    def _point(self, x, y, c):
        if 0 <= x < LARGEUR and 0 <= y < HAUTEUR:
            self.pixels[y * LARGEUR + x] = c

    def texte(self, s, x, y, taille, c, fond=NOIR):
        for ch in s:
            i = carte.CARACTERES.find(ch)
            police = POLICE[i if i >= 0 else INCONNU]
            for row in range(7):
                bits = police[row]
                for r in range(taille):
                    yy = y + row * taille + r
                    for col in range(6):
                        k = c if col < 5 and (bits >> (4 - col)) & 1 else fond
                        for t in range(taille):
                            self._point(x + col * taille + t, yy, k)
            x += 6 * taille

    # ------------------------------------------------------------ radar
    def dessiner_cellule(self, row, col, n):
        x0, y0 = col * CELLULE, row * CELLULE
        c = COULEURS[n] if n < 5 else BLANC
        if (row, col) not in TRACEES:
            self.remplir(x0, y0, CELLULE, CELLULE, c)
            return
        for y in range(y0, y0 + CELLULE):
            for x in range(x0, x0 + CELLULE):
                self.pixels[y * LARGEUR + x] = ARC if trace(x - CX, CY - y) else c

    def avion(self):
        self.remplir(CX - 1, CY - 14, 3, 16, BLANC)
        self.remplir(CX - 11, CY - 7, 23, 3, BLANC)
        self.remplir(CX - 5, CY + 1, 11, 2, BLANC)

    def legendes(self):
        self.remplir(330, 0, 150, 30, NOIR)
        self.remplir(0, 0, 110, 20, NOIR)
        self.remplir(0, 290, 110, 30, NOIR)
        self.remplir(400, 290, 80, 30, NOIR)
        if self.mode == 0:
            return
        if self.portee == 0:
            self.texte("PEPIT ?", 4, 4, 2, GRIS)
            return
        test = self.portee == carte.PORTEE_TEST
        t = "TEST" if test else str(self.portee)
        self.texte(t, 476 - len(t) * 6 * 3, 4, 3, CYAN)
        if test:
            self.texte("TEST", 6, 4, 3, CYAN)
        if self.mode < 5:
            self.texte(NOMS_MODES[self.mode], 6, 296, 3, GRIS if self.mode == 1 else VERT)
        if self.tilt != carte.TILT_INCONNU:
            d = _div(self.tilt + 5 if self.tilt >= 0 else self.tilt - 5, 10)
            t = f"{'+' if d > 0 else ''}{d}^"
            self.texte(t, 476 - len(t) * 6 * 2, 300, 2, CYAN)
        for i in range(3):
            a = ANNEAUX[i]
            x, y = CX + a * 866 // 1000 + 8, CY - a // 2 - 2
            self.remplir(x, y, 4 * 12, 14, NOIR)
            if not test:
                self.texte(str(self.portee * (i + 1) // 4), x, y, 2, TEXTE_ARC)

    def tout_redessiner(self):
        self.remplir(0, 0, LARGEUR, HAUTEUR, NOIR)
        self.niveaux = [[0] * COLONNES for _ in range(LIGNES)]
        if self.mode == 0:
            return
        for row, col in TRACEES:
            self.dessiner_cellule(row, col, 0)
        self.avion()
        self.legendes()

    def effacer_echos(self):
        for row, ligne in enumerate(self.niveaux):
            for col, v in enumerate(ligne):
                if v:
                    self.dessiner_cellule(row, col, 0)
                    ligne[col] = 0

    def ligne(self, d):
        row = d[0]
        if row >= LIGNES:
            return
        ancienne = self.niveaux[row]
        for i in range(COLONNES // 2):
            for col, n in ((2 * i, d[1 + i] >> 4), (2 * i + 1, d[1 + i] & 0x0F)):
                if n != ancienne[col]:
                    self.dessiner_cellule(row, col, n)
                    ancienne[col] = n

    # ------------------------------------------------------------ trames
    def _page(self, kind, d):
        mot = lambda i: (d[i] << 8) | d[i + 1]            # noqa: E731
        if kind == "K" and len(d) == 2:
            self.page = True
            self.remplir(0, 0, LARGEUR, HAUTEUR, mot(0))
        elif not self.page:
            return                                         # dessin de page sans « K »
        elif kind == "R" and len(d) == 10:
            self.remplir(mot(0), mot(2), mot(4), mot(6), mot(8))
        elif kind == "T" and len(d) > 9:
            s = bytes(d[9:9 + min(len(d) - 9, 55)]).decode("latin-1")
            self.texte(s, mot(0), mot(2), d[4], mot(5), mot(7))

    def traiter(self, kind, d):
        """Une trame complète : son type (« L », « P »…) et ses données."""
        self.version += 1
        if kind in "KRT":
            self._page(kind, d)
            return
        if self.page:                                      # retour au radar : écran refait
            self.page = False
            self.tout_redessiner()
        if kind == "L" and len(d) == 61:
            if self.mode != 0:
                self.ligne(d)
        elif kind == "P" and len(d) == 5:
            self.portee = (d[0] << 8) | d[1]
            t = (d[3] << 8) | d[4]
            self.tilt = t - 0x10000 if t & 0x8000 else t
            bascule = (d[2] == 0) != (self.mode == 0)
            self.mode = d[2]
            if bascule:                                    # entrée ou sortie du mode OFF
                self.tout_redessiner()
            else:
                self.legendes()
        elif kind == "E":
            self.effacer_echos()

    def recevoir(self, octets):
        """Octets reçus par le port série, comme la boucle lire() de la carte (trames
        entières ou en morceaux ; une somme fausse fait ignorer la trame)."""
        for b in octets:
            e = self._etat
            if e == 0:
                self._etat = 1 if b == 0xA5 else 0
            elif e == 1:
                self._etat = 2 if b == 0x5A else (1 if b == 0xA5 else 0)
            elif e == 2:
                self._type, self._etat = b, 3
            elif e == 3:
                self._longueur, self._donnees = b, bytearray()
                self._etat = 0 if b > 64 else (4 if b else 5)
            elif e == 4:
                self._donnees.append(b)
                if len(self._donnees) == self._longueur:
                    self._etat = 5
            else:
                self._etat = 0
                somme = 0
                for x in self._donnees:
                    somme ^= x
                if b == somme:
                    self.traiter(chr(self._type), self._donnees)


class SurEcranRadar:
    """Pour une commande qui dessine sur l'écran du radar : ses trames passent par
    `_poster()`, qui les donne aussi à la copie de l'écran quand la page Simulateur l'a
    demandée (`miroir()`). Elle garde ses trames dans `_trames` et dit ce que l'écran
    montre en ce moment (`ecran_actuel()`)."""

    _miroir = None

    def _poster(self, trames):
        self._trames.extend(trames)
        if self._miroir is not None:
            for t in trames:
                self._miroir.recevoir(t)

    def ecran_actuel(self):
        """Les trames qui redessinent ce que l'écran montre en ce moment."""
        raise NotImplementedError

    def miroir(self):
        """La copie de l'écran, créée à la première demande : l'écran actuel y est
        rejoué, puis chaque trame suit."""
        if self._miroir is None:
            m = EcranRadar()
            for t in self.ecran_actuel():
                m.recevoir(t)
            self._miroir = m
        return self._miroir
