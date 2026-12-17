"""Fabrique pepit/hw/miroirs/polices.py : les polices des cartes wifi, pour que Pepit
dessine leurs écrans comme elles (aperçus de la page Simulateur).

    .venv/bin/python arduino/miroirs_polices.py

À relancer seulement si une carte change de police. Les bibliothèques des cartes doivent
avoir été téléchargées une fois par PlatformIO (`pio run` dans le dossier de la carte) :
  - carburant_bae146 : police « classique » 5 x 7 d'Adafruit GFX (glcdfont.c, licence BSD,
    Adafruit Industries) ;
  - carte_vitesses_bae146 : Roboto et Roboto12 de la bibliothèque LilyGo-EPD47 (licence
    GPL-3 ; police Roboto, licence Apache 2.0), glyphes 4 bits compressés par zlib ;
  - compas_bae146 : les étiquettes du tambour (etiquettes.h, fabriqué par etiquettes.py).
"""

import base64
import os
import re
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "..", "pepit", "hw", "miroirs", "polices.py")
GLCD = os.path.join(ICI, "carburant_bae146", ".pio", "libdeps", "ota", "Adafruit GFX Library",
                    "src", "glcdfont.c")
EPD = os.path.join(ICI, "carte_vitesses_bae146", ".pio", "libdeps", "ota", "LilyGo-EPD47", "src")
ETIQUETTES = os.path.join(ICI, "compas_bae146", "etiquettes.h")
GARDES = set(range(0x20, 0x7F)) | {0xB0}      # ASCII et « ° » : ce que la carte écrit


def octets(texte):
    return bytes(int(h, 16) for h in re.findall(r"0x([0-9A-Fa-f]{2})", texte))


def glcdfont():
    with open(GLCD, encoding="utf-8") as f:
        source = f.read()
    corps = source.split("font[] PROGMEM = {", 1)[1].split("};", 1)[0]
    data = octets(corps)
    if len(data) != 256 * 5:
        sys.exit(f"glcdfont.c : {len(data)} octets, 1280 attendus")
    return data


def police_epd(fichier, nom):
    """{point de code: (largeur, hauteur, avance, gauche, haut, données zlib)}, ascender."""
    with open(os.path.join(EPD, fichier), encoding="utf-8") as f:
        source = f.read()
    bitmap = octets(source.split(f"{nom}Bitmaps[", 1)[1].split("};", 1)[0])
    glyphes = re.findall(r"\{\s*(\d+),\s*(\d+),\s*(\d+),\s*(-?\d+),\s*(-?\d+),\s*(\d+),\s*(\d+)\s*\}",
                         source.split(f"{nom}Glyphs[] = {{", 1)[1].split("};", 1)[0])
    intervalles = re.findall(r"\{\s*0x([0-9A-Fa-f]+),\s*0x([0-9A-Fa-f]+),\s*0x([0-9A-Fa-f]+)\s*\}",
                             source.split(f"{nom}Intervals[] = {{", 1)[1].split("};", 1)[0])
    reglages = source.split(f"GFXfont {nom} = {{", 1)[1].split("};", 1)[0]
    ascender = int(reglages.split(",")[5])
    out = {}
    for premier, dernier, decalage in intervalles:
        premier, dernier, decalage = int(premier, 16), int(dernier, 16), int(decalage, 16)
        for cp in range(premier, dernier + 1):
            if cp not in GARDES:
                continue
            w, h, av, g, haut, taille, debut = map(int, glyphes[decalage + cp - premier])
            out[cp] = (w, h, av, g, haut, bitmap[debut:debut + taille])
    return out, ascender


def etiquettes():
    with open(ETIQUETTES, encoding="utf-8") as f:
        source = f.read()
    tableaux = {n: bytes(int(v) for v in re.findall(r"\d+", c)) for n, c in re.findall(r"(ETIQ_\d+)\[\] = \{([^}]*)\}", source)}
    out = []
    for texte, w, h, nom in re.findall(r'\{"([^"]+)", (\d+), (\d+), (ETIQ_\d+)\}', source):
        data = tableaux[nom]
        if len(data) != int(w) * int(h):
            sys.exit(f"etiquettes.h : {texte} mal formée")
        out.append((texte, int(w), int(h), data))
    return out


def b64(data):
    return base64.b64encode(data).decode("ascii")


def ecrire_police(f, nom, glyphes, ascender):
    f.write(f"{nom} = Police({ascender}, {{\n")
    for cp, (w, h, av, g, haut, data) in sorted(glyphes.items()):
        f.write(f"    {cp}: ({w}, {h}, {av}, {g}, {haut}, \"{b64(data)}\"),\n")
    f.write("})\n\n")


def main():
    glcd = glcdfont()
    roboto = police_epd("roboto.h", "Roboto")
    roboto12 = police_epd("roboto12.h", "Roboto12")
    etiq = etiquettes()
    with open(SORTIE, "w", encoding="utf-8") as f:
        f.write('"""Polices des cartes wifi, pour dessiner leurs écrans comme elles.\n\n'
                "Fabriqué par arduino/miroirs_polices.py : ne pas modifier à la main.\n\n"
                "- GLCDFONT : police « classique » 5 x 7 d'Adafruit GFX (glcdfont.c), 5 colonnes\n"
                "  par caractère, bit 0 en haut. Copyright (c) 2012 Adafruit Industries, licence\n"
                "  BSD (texte complet : https://github.com/adafruit/Adafruit-GFX-Library).\n"
                "- ROBOTO, ROBOTO12 : glyphes 4 bits compressés par zlib, de la bibliothèque\n"
                "  LilyGo-EPD47 (licence GPL-3) ; police Roboto, Google, licence Apache 2.0.\n"
                "  Glyphe : (largeur, hauteur, avance, gauche, haut, données en base 64).\n"
                "- ETIQUETTES : chiffres du tambour du compas (arduino/compas_bae146/etiquettes.h,\n"
                "  police Liberation Sans Narrow Bold, licence SIL OFL), opacité 0 à 255.\n"
                '"""\n\n'
                "import base64\n"
                "import zlib\n\n\n"
                "class Police:\n"
                '    """Police d\'écran à encre : `glyphe(point de code)` rend (largeur, hauteur,\n'
                '    avance, gauche, haut, niveaux 0 à 15 ligne par ligne) ou None."""\n\n'
                "    def __init__(self, ascender, glyphes):\n"
                "        self.ascender = ascender\n"
                "        self._glyphes = glyphes\n"
                "        self._ouverts = {}\n\n"
                "    def glyphe(self, cp):\n"
                "        if cp not in self._ouverts:\n"
                "            g = self._glyphes.get(cp)\n"
                "            if g is None:\n"
                "                self._ouverts[cp] = None\n"
                "            else:\n"
                "                w, h, avance, gauche, haut, data = g\n"
                "                brut = zlib.decompress(base64.b64decode(data)) if data else b\"\"\n"
                "                bw = w // 2 + w % 2\n"
                "                niveaux = bytes((brut[j * bw + i // 2] >> (4 * (i & 1))) & 0x0F\n"
                "                                for j in range(h) for i in range(w))\n"
                "                self._ouverts[cp] = (w, h, avance, gauche, haut, niveaux)\n"
                "        return self._ouverts[cp]\n\n\n")
        f.write(f'GLCDFONT = base64.b64decode("{b64(glcd)}")\n\n')
        ecrire_police(f, "ROBOTO", *roboto)
        ecrire_police(f, "ROBOTO12", *roboto12)
        f.write("ETIQUETTES = {\n")
        for texte, w, h, data in etiq:
            f.write(f'    "{texte}": ({w}, {h}, base64.b64decode("{b64(data)}")),\n')
        f.write("}\n")
    print(f"écrit : {os.path.relpath(SORTIE)}")


if __name__ == "__main__":
    main()
