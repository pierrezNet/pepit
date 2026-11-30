"""Fabrique etiquettes.h : les chiffres du tambour du compas, lissés, pour la carte.

Chaque étiquette (N, 3, 6, E, 12…) est dessinée sur le PC avec une vraie police, bords
adoucis (anticrénelage), puis rangée en niveaux d'opacité (0 à 255), une valeur par
pixel. La carte les pose sur le tambour en mélangeant leur couleur au fond, au demi-pixel
près, et les tasse sur les côtés du cylindre.

    .venv/bin/python arduino/compas_bae146/etiquettes.py

Police : Liberation Sans Narrow Bold (licence SIL OFL), une Helvetica étroite proche des
chiffres du compas du BAe 146, épaissie d'un contour (GRAS).
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QImage, QPainter,  # noqa: E402
                           QPainterPath, QPen)
from PySide6.QtWidgets import QApplication  # noqa: E402

POLICE = "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf"
HAUTEUR = 28                         # hauteur des chiffres sur l'écran, en pixels
GRAS = 2.0                           # contour ajouté pour épaissir les traits, en pixels
TAMBOUR = ["N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"]
MESSAGES = ["WIFI", "PEPIT ?", "ATTENTE"]   # affichés à la place du tambour
SORTIE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "etiquettes.h")


def dessiner(texte, famille, taille):
    """Texte blanc sur noir, ligne de base commune : image en niveaux de gris."""
    img = QImage(200, 80, QImage.Format_Grayscale8)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setRenderHint(QPainter.Antialiasing)
    font = QFont(famille)
    font.setPixelSize(taille)
    font.setHintingPreference(QFont.PreferNoHinting)
    p.setFont(font)
    chemin = QPainterPath()
    chemin.addText(10, 60, font, texte)  # ligne de base à y = 60 pour toutes
    p.fillPath(chemin, QColor(255, 255, 255))
    if GRAS > 0:                         # chiffres plus gras : contour de même couleur
        p.strokePath(chemin, QPen(QColor(255, 255, 255), GRAS, Qt.SolidLine, Qt.RoundCap,
                                  Qt.RoundJoin))
    p.end()
    return img


def encre(img):
    """Colonnes et lignes où il y a de l'encre : (x0, x1, y0, y1), bornes incluses."""
    xs, ys = [], []
    for y in range(img.height()):
        for x in range(img.width()):
            if img.pixelColor(x, y).value() > 8:
                xs.append(x)
                ys.append(y)
    return min(xs), max(xs), min(ys), max(ys)


def main():
    app = QApplication.instance() or QApplication(sys.argv[:1])   # noqa: F841
    fid = QFontDatabase.addApplicationFont(POLICE)
    if fid < 0:
        sys.exit(f"police introuvable : {POLICE}")
    famille = QFontDatabase.applicationFontFamilies(fid)[0]
    # taille de police pour que les chiffres fassent HAUTEUR pixels de haut
    taille = HAUTEUR
    for _ in range(20):
        _, _, y0, y1 = encre(dessiner("0123456789NESW", famille, taille))
        haut = y1 - y0 + 1
        if haut == HAUTEUR:
            break
        taille = max(8, round(taille * HAUTEUR / haut))
    etiquettes = []                                  # (texte, largeur, hauteur, opacités)
    # chiffres du tambour : même ligne de base et même hauteur pour toutes ; messages
    # d'état plus petits (ils doivent tenir dans la largeur de l'écran rond)
    for groupe, t_police in ((TAMBOUR, taille), (MESSAGES, round(taille * 0.6))):
        images = {t: dessiner(t, famille, t_police) for t in groupe}
        bornes = [encre(img) for img in images.values()]
        haut0, haut1 = min(b[2] for b in bornes), max(b[3] for b in bornes)
        for t, img in images.items():
            x0, x1, _, _ = encre(img)
            valeurs = [img.pixelColor(x, y).value() for y in range(haut0, haut1 + 1)
                       for x in range(x0, x1 + 1)]
            etiquettes.append((t, x1 - x0 + 1, haut1 - haut0 + 1, valeurs))
    with open(SORTIE, "w") as f:
        f.write("// Généré par etiquettes.py (police Liberation Sans Narrow Bold, licence SIL OFL) :\n")
        f.write("// ne pas modifier à la main. Opacité de 0 à 255, ligne par ligne.\n")
        f.write("#pragma once\n#include <stdint.h>\n\n")
        f.write("struct Etiquette { const char* texte; uint8_t largeur, hauteur;"
                " const uint8_t* opacite; };\n\n")
        for i, (t, w, h, valeurs) in enumerate(etiquettes):
            f.write(f"static const uint8_t ETIQ_{i}[] = {{{','.join(map(str, valeurs))}}};"
                    f"   // « {t} »\n")
        f.write("\nconst Etiquette ETIQUETTES[] = {\n")
        for i, (t, w, h, _) in enumerate(etiquettes):
            f.write(f'  {{"{t}", {w}, {h}, ETIQ_{i}}},\n')
        f.write("};\nconst int NB_ETIQUETTES = sizeof(ETIQUETTES) / sizeof(ETIQUETTES[0]);\n")
    print(f"{SORTIE} : {len(etiquettes)} étiquettes (police {famille}, {taille} px) ; "
          + ", ".join(f"{t} {w}x{h}" for t, w, h, _ in etiquettes))


if __name__ == "__main__":
    main()
