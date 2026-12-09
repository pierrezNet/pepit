"""L'écran du radar en mode page, simulé : applique les trames K, R, T comme le programme du
Mega (arduino/radar_bae146), avec sa police (police.h). Sert aux tests et aux aperçus."""

import os
import re

from pepit.hw import radar_card

POLICE_H = os.path.join(os.path.dirname(__file__), "..", "arduino", "radar_bae146", "police.h")


def police():
    """{caractère: 7 lignes de 5 points} lue dans police.h, la police de la carte."""
    with open(POLICE_H) as f:
        source = f.read()
    caracteres = re.search(r'CARACTERES\[\] = "(.*?)";', source).group(1)
    lignes = [[int(x, 16) for x in g.split(",")]
              for g in re.findall(r"\{(0x[^}]*)\}", source)]
    if len(lignes) != len(caracteres):
        raise ValueError(f"police.h : {len(caracteres)} caractères, {len(lignes)} dessins")
    return dict(zip(caracteres, lignes))


class Ecran:
    def __init__(self):
        self.pixels = [[0] * radar_card.LARGEUR for _ in range(radar_card.HAUTEUR)]
        self.page = False
        self.police = police()
        self.trames = 0

    def remplir(self, x, y, w, h, c):
        for yy in range(max(0, y), min(radar_card.HAUTEUR, y + h)):
            ligne = self.pixels[yy]
            for xx in range(max(0, x), min(radar_card.LARGEUR, x + w)):
                ligne[xx] = c

    def texte(self, x, y, chaine, taille, c, fond):
        for ch in chaine:
            dessin = self.police.get(ch, self.police["?"])
            for row in range(7):
                for col in range(6):
                    allume = col < 5 and (dessin[row] >> (4 - col)) & 1
                    self.remplir(x + col * taille, y + row * taille, taille, taille,
                                 c if allume else fond)
            x += 6 * taille

    def recevoir(self, flux):
        """Applique une suite de trames (bytes) ; vérifie leur format au passage."""
        i = 0
        while i < len(flux):
            assert flux[i:i + 2] == radar_card.ENTETE, f"entête attendue à l'octet {i}"
            kind, n = chr(flux[i + 2]), flux[i + 3]
            assert n <= 64, "trame plus longue que le tampon de la carte"
            d = flux[i + 4:i + 4 + n]
            somme = 0
            for b in d:
                somme ^= b
            assert flux[i + 4 + n] == somme, "somme fausse"
            i += 5 + n
            self.trames += 1

            def mot(k):
                return (d[k] << 8) | d[k + 1]

            if kind == "K":
                self.page = True
                self.remplir(0, 0, radar_card.LARGEUR, radar_card.HAUTEUR, mot(0))
            elif kind == "R" and self.page:
                self.remplir(mot(0), mot(2), mot(4), mot(6), mot(8))
            elif kind == "T" and self.page:
                self.texte(mot(0), mot(2), d[9:].decode("ascii"), d[4], mot(5), mot(7))
            elif kind in "PLE":
                self.page = False

    def rgb888(self):
        out = bytearray()
        for ligne in self.pixels:
            for c in ligne:
                out += bytes([(c >> 8) & 0xF8, (c >> 3) & 0xFC, (c << 3) & 0xF8])
        return bytes(out)
