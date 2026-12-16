"""Écran du CDU lu dans X-Plane (FMS standard), pour l'afficher dans le panneau virtuel.

X-Plane publie 16 lignes de 24 caractères (developer.x-plane.com, « Datarefs for the CDU
screen ») ; vérifié le 2026-11-14 avec le 737 de Laminar (ligne 0 « INDEX 1/1 », style 0x81) :
- fms_cdu{1|2}_text_lineN : la ligne en UTF-8 (un symbole spécial occupe plusieurs octets) ;
- fms_cdu{1|2}_style_lineN : un octet par caractère : bit 7 gros caractère, bit 6 vidéo
  inverse, bit 5 clignotant, bit 4 souligné, bits 0-3 couleur (0 noir, 1 cyan, 2 rouge,
  3 jaune, 4 vert, 5 magenta, 6 ambre, 7 blanc).
Les tableaux sont lus élément par élément (abonnements RREF « …lineN[i] »).
"""

from ..langues import N_, tr
from .controls import Control

LINES, COLUMNS = 16, 24
MAX_BYTES = 72          # octets lus par ligne : 24 caractères de 3 octets au plus (☐, flèches…)
BASE = "sim/cockpit2/radios/indicators/fms_cdu{side}_{kind}_line{line}[{i}]"


class AvecPageEssai:
    """Écran de CDU (FMS d'X-Plane, UFMC) : sa mire est la page d'essai d'un MCDU de BAe 146
    (logic/cdu_essai), montrée à la place de l'écran lu dans X-Plane. La sous-classe a
    `rows`, `columns`, `lignes_lues()` et `_changed`."""
    ESSAI = N_("Page d'essai BAe 146")
    _essai = False

    @property
    def essai(self):
        return self._essai

    @essai.setter
    def essai(self, oui):
        self._essai = bool(oui)
        self._changed = True

    def lines(self):
        if self._essai:
            from .cdu_essai import page
            return page(self.columns, self.rows)
        return self.lignes_lues()


class CduScreen(AvecPageEssai, Control):
    type = "cdu_screen"
    rows, columns = LINES, COLUMNS

    def __init__(self, name, side=1, **kw):
        super().__init__(name, [], **kw)
        if side not in (1, 2):
            raise ValueError(tr("{nom} : side 1 (commandant) ou 2 (copilote)").format(nom=name))
        self.side = side
        self.text = [bytearray(MAX_BYTES) for _ in range(LINES)]
        self.style = [bytearray(COLUMNS) for _ in range(LINES)]
        self._refs = {}
        for line in range(LINES):
            for i in range(MAX_BYTES):
                self._refs[BASE.format(side=side, kind="text", line=line, i=i)] = (self.text, line, i)
            for i in range(COLUMNS):
                self._refs[BASE.format(side=side, kind="style", line=line, i=i)] = (self.style, line, i)
        self._changed = False

    def update(self, active, t):
        pass

    def sim_datarefs(self):
        return list(self._refs)

    def on_sim(self, name, value, t):
        target = self._refs.get(name)
        if target is None:
            return
        table, line, i = target
        b = int(value) & 0xFF
        if table[line][i] != b:
            table[line][i] = b
            self._changed = True

    def lignes_lues(self):
        """[(texte de 24 caractères, [style par caractère])] pour les 16 lignes."""
        out = []
        for line in range(LINES):
            raw = bytes(self.text[line]).split(b"\x00")[0]
            text = raw.decode("utf-8", "replace")[:COLUMNS].ljust(COLUMNS)
            out.append((text, list(self.style[line])))
        return out

    def poll(self, t):
        if not self._changed:
            return None
        self._changed = False
        title = self.lines()[0][0].strip()
        return title or tr("(écran vide)")

    def describe(self):
        return (tr("écran du CDU commandant lu dans X-Plane") if self.side == 1
                else tr("écran du CDU copilote lu dans X-Plane"))
