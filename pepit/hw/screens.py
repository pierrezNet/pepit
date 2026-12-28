"""Écrans physiques du cockpit (écran du CDU…) : sortie vidéo et cadrage.

Un écran physique est une sortie vidéo du PC (nom donné par xrandr, ex. « HDMI-2 ») placée
derrière la façade d'un équipement. Le cadrage (marges en pixels) fait tomber l'image dans
la découpe de la façade. Tout se règle dans le panneau et reste dans config/ecrans.yaml :
rien n'est figé dans le code.
"""

from dataclasses import dataclass, field

from ..chemins import reglage  # noqa: E402

SCREENS_FILE = reglage("ecrans.yaml")
TABLETTE = "tablette"            # « sortie » d'une tablette ou d'une carte écran
ROTATIONS = (0, 90, 180, 270)
MIN_SIZE = 40          # px : taille minimale de la zone utile, quelles que soient les marges
_HEADER = """\
# Écrans physiques du cockpit, écrit par le panneau (onglet de l'équipement).
# sortie : nom de la sortie vidéo (xrandr --listmonitors), marges : gauche, haut, droite,
# bas en pixels, pour faire tomber l'image dans la découpe de la façade ; rotation : degrés
# (écran posé en portrait) ; planche : lumiere (simulateur, jour, nuit) et intensite (%) de
# la lampe des instruments.
"""


@dataclass
class ScreenSetup:
    output: str = ""                                   # "" = pas d'écran physique
    margins: list = field(default_factory=lambda: [0, 0, 0, 0])   # gauche, haut, droite, bas
    rotation: int = 0                                  # degrés : écran posé en portrait…
    lumiere: str = "simulateur"                        # planche : simulateur, jour, nuit
    intensite: int = 100                               # planche : lampe, en %

    def regle(self):
        """Quelque chose à garder dans le fichier (un écran, ou une lumière réglée)."""
        return bool(self.output) or self.lumiere != "simulateur" or self.intensite != 100


def regles(screens):
    """Les noms dont les réglages seraient à refaire : un écran du PC choisi, un cadrage, une
    lumière. (« tablette » seule n'est pas un choix : la carte le dit déjà.)"""
    return {nom for nom, s in screens.items()
            if s.output not in ("", TABLETTE) or any(s.margins) or s.rotation
            or s.lumiere != "simulateur" or s.intensite != 100}


def content_rect(width, height, margins):
    """Zone utile (x, y, largeur, hauteur) d'un écran de `width` × `height` une fois les
    marges retirées ; jamais plus petite que MIN_SIZE."""
    left, top, right, bottom = (max(0, int(m)) for m in margins)
    w = max(MIN_SIZE, width - left - right)
    h = max(MIN_SIZE, height - top - bottom)
    return min(left, max(0, width - w)), min(top, max(0, height - h)), w, h


def load_screens(path=SCREENS_FILE):
    """{équipement: ScreenSetup} ; vide si le fichier n'existe pas."""
    import yaml
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return {}
    out = {}
    for name, spec in data.items():
        spec = spec or {}
        margins = list(spec.get("marges") or [0, 0, 0, 0])[:4]
        margins += [0] * (4 - len(margins))
        rotation = int(spec.get("rotation", 0))
        lumiere = str(spec.get("lumiere") or "simulateur")
        try:
            intensite = min(100, max(0, int(spec.get("intensite", 100))))
        except (TypeError, ValueError):
            intensite = 100
        out[str(name)] = ScreenSetup(str(spec.get("sortie") or ""), [int(m) for m in margins],
                                     rotation if rotation in ROTATIONS else 0,
                                     lumiere if lumiere in ("simulateur", "jour", "nuit")
                                     else "simulateur", intensite)
    return out


def save_screens(screens, path=SCREENS_FILE):
    import yaml
    data = {name: {"sortie": s.output, "marges": [int(m) for m in s.margins],
                   **({"rotation": s.rotation} if s.rotation else {}),
                   **({"lumiere": s.lumiere} if s.lumiere != "simulateur" else {}),
                   **({"intensite": int(s.intensite)} if s.intensite != 100 else {})}
            for name, s in sorted(screens.items()) if s.regle()}
    with open(path, "w", encoding="utf-8") as f:
        f.write(_HEADER)
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, default_flow_style=None)
