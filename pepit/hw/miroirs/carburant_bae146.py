"""Copie de l'écran de l'afficheur carburant (arduino/carburant_bae146) : ESP8266 et OLED
SSD1306 de 128 x 64 points, texte de la bibliothèque Adafruit GFX (police classique 5 x 7,
agrandie par 2 pour les nombres). Même dessin que `loop()` du programme, point pour point.
"""

from .polices import GLCDFONT

LARGEUR, HAUTEUR = 128, 64
NOIR, BLANC = 0, 1
VARIABLES = (201, 202, 203)              # aile gauche, aile droite, central (kg)
ALLUME = (235, 245, 255)                 # couleur d'un point allumé de l'OLED


class Oled:
    """Le peu d'Adafruit_GFX dont le programme se sert : curseur, taille, couleurs, retour
    à la ligne en bout d'écran (wrap), caractères de la police classique."""

    def __init__(self, largeur=LARGEUR, hauteur=HAUTEUR):
        self.largeur, self.hauteur = largeur, hauteur
        self.points = bytearray(largeur * hauteur)
        self.x = self.y = 0
        self.taille = 1
        self.couleur = self.fond = BLANC

    def effacer(self):
        self.points = bytearray(self.largeur * self.hauteur)

    def curseur(self, x, y):
        self.x, self.y = x, y

    def couleurs(self, couleur, fond=None):
        """setTextColor(c) : fond transparent (fond = couleur) ; setTextColor(c, fond)."""
        self.couleur, self.fond = couleur, couleur if fond is None else fond

    def point(self, x, y, c):
        if 0 <= x < self.largeur and 0 <= y < self.hauteur:
            self.points[y * self.largeur + x] = c

    def carre(self, x, y, n, c):
        for j in range(n):
            for i in range(n):
                self.point(x + i, y + j, c)

    def caractere(self, x, y, code):
        n, opaque = self.taille, self.fond != self.couleur
        if x >= self.largeur or y >= self.hauteur or x + 6 * n - 1 < 0 or y + 8 * n - 1 < 0:
            return
        if code >= 176:                     # police classique : décalage d'origine (_cp437 faux)
            code += 1
        for i in range(5):
            colonne = GLCDFONT[(code & 0xFF) * 5 + i]
            for j in range(8):
                if colonne & 1:
                    self.carre(x + i * n, y + j * n, n, self.couleur)
                elif opaque:
                    self.carre(x + i * n, y + j * n, n, self.fond)
                colonne >>= 1
        if opaque:                          # colonne d'espacement
            for j in range(8 * n):
                for k in range(n):
                    self.point(x + 5 * n + k, y + j, self.fond)

    def ecrire(self, texte):
        for c in texte:
            if c == "\n":
                self.x, self.y = 0, self.y + 8 * self.taille
            elif c != "\r":
                if self.x + 6 * self.taille > self.largeur:      # wrap
                    self.x, self.y = 0, self.y + 8 * self.taille
                self.caractere(self.x, self.y, ord(c))
                self.x += 6 * self.taille

    def ligne(self, texte):
        self.ecrire(f"{texte}\r\n")                              # println


def dessiner(valeurs):
    """L'écran pour ces valeurs {variable: entier} (une variable absente n'a pas encore été
    reçue : la carte écrit « ---- ») ; rend l'Oled."""
    ecran = Oled()
    recu = [v in valeurs for v in VARIABLES]
    valeur = [int(valeurs.get(v, 0)) for v in VARIABLES]

    def afficher_valeur(x, y, i):
        ecran.curseur(x, y)
        ecran.taille = 2
        ecran.ligne(valeur[i] if recu[i] else "----")

    ecran.taille = 1
    ecran.couleurs(NOIR, BLANC)
    ecran.curseur(30, 0)
    ecran.ligne(" FUEL QTY ")
    ecran.couleurs(BLANC)
    ecran.curseur(8, 3)
    ecran.ligne("LFT")
    ecran.curseur(96, 3)
    ecran.ligne("RGT")
    afficher_valeur(4, 14, 0)
    afficher_valeur(77, 14, 1)
    ecran.curseur(0, 40)
    ecran.taille = 1
    ecran.ligne("CTR")
    afficher_valeur(46, 32, 2)
    ecran.curseur(0, 57)
    ecran.taille = 1
    ecran.ligne("Tot. fuel")
    ecran.curseur(64, 50)
    ecran.taille = 2
    ecran.ligne(sum(valeur) if all(recu) else "----")
    return ecran


def image(valeurs):
    """(largeur, hauteur, pixels, format) : RVB sur 8 bits par composante (« rvb »)."""
    points = dessiner(valeurs).points
    eteint = bytes(3)
    allume = bytes(ALLUME)
    return LARGEUR, HAUTEUR, b"".join(allume if p else eteint for p in points), "rvb"
