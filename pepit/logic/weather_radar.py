"""Radar météo : des précipitations d'X-Plane à l'image du radar (secteur de ±60° devant
l'avion), en cellules prêtes à envoyer à l'écran (hw/radar_card.py).

    radar:
      type: weather_radar
      portee: 40                    # NM (bord du secteur), sans bouton de portée
      niveaux: [0.2, 0.5, 0.8, 0.97]   # seuils des couleurs vert, jaune, rouge, magenta
      points: 400                   # points demandés à X-Plane par image (vitesse du balayage)
      bouton_mode: radar.mode       # facultatif : boutons du radar de l'avion
      modes: {0: arret, 1: veille, 2: wx, 3: cyc, 4: carte}
      bouton_portee: radar.portee
      portees: [10, 25, 50, 100, 200, 300, test]   # NM, selon la position ; test : mire
      bouton_tilt: radar.tilt
      tilt: {0: -15, 56: 15}        # position du bouton → degrés (linéaire entre les points)
      ouverture: 4                  # ± degrés : demi-ouverture du faisceau

Chaque cellule prend la moyenne de 4 points de la zone qu'elle couvre, puis un lissage
avec ses voisines : des contours, comme un vrai radar, plutôt qu'un moucheté. L'image est
recalculée chaque seconde, et aussitôt qu'un bouton change ; seules les lignes changées
partent vers l'écran.

L'inclinaison de l'antenne (tilt) est simulée : le faisceau monte ou descend avec la
distance (courbure de la Terre comprise) ; une pluie n'est vue que si le faisceau traverse
sa colonne, du sol au sommet des nuages donné par X-Plane, et le sol renvoie un écho
quand l'axe du faisceau le touche.

Modes : arret (écran noir), veille (STBY : cadre sans écho), wx, cyc (les zones rouges et
magenta clignotent), carte (MAP : comme WX ; le relief n'est pas connu, seuls les échos
du sol simulés le distinguent). Portée « test » : mire de bandes concentriques (vert,
jaune, rouge, magenta), comme le TEST du radar du 146. Le flux d'X-Plane n'est demandé
que si l'image en a besoin (pas en OFF, STBY ni TEST).
"""

import math

from ..hw import radar_card
from ..hw.radar_miroir import SurEcranRadar
from ..langues import N_, tr
from .controls import Control

LAT = "sim/flightmodel/position/latitude"
LON = "sim/flightmodel/position/longitude"
CAP = "sim/flightmodel/position/psi"            # cap vrai : la grille est en lat/lon vraies
ALT = "sim/flightmodel/position/elevation"      # m au-dessus de la mer
HAUTEUR = "sim/flightmodel/position/y_agl"      # m au-dessus du sol
PERIODE = 1.0                                   # s entre deux images
CLIGNOTEMENT = 0.5                              # s : mode CYC
NM_PAR_DEGRE = 60.0
METRES_PAR_NM = 1852.0
RAYON_TERRE = 4 / 3 * 6371000.0                 # rayon « radar » (réfraction de l'air)
SOUS_POINTS = ((-0.25, -0.25), (0.25, -0.25), (-0.25, 0.25), (0.25, 0.25))   # en cellules
MODES = ("arret", "veille", "wx", "cyc", "carte")
AVEC_ECHOS = ("wx", "cyc", "carte")
NOMS = {"arret": "OFF", "veille": "STBY", "wx": "WX", "cyc": "CYC", "carte": "MAP"}
SOL = 0.6                                       # écho du sol, quand l'axe du faisceau le touche


def niveau(valeur, seuils):
    n = 0
    for s in seuils:
        if valeur >= s:
            n += 1
    return n


def geometrie(secteur=None):
    """Pour chaque cellule du secteur, ses sous-points : (distance 0..1, angle en radians
    depuis l'axe). Calculé une fois ; une image n'a plus qu'à tourner selon le cap."""
    secteur = secteur if secteur is not None else radar_card.cellules_du_secteur()
    cx, cy = radar_card.ANTENNE
    c = radar_card.CELLULE
    out = {}
    for (row, col) in secteur:
        pts = []
        for sx, sy in SOUS_POINTS:
            dx = (col + 0.5 + sx) * c - cx
            dy = cy - (row + 0.5 + sy) * c
            pts.append((math.hypot(dx, dy) / radar_card.RAYON, math.atan2(dx, dy)))
        out[(row, col)] = pts
    return out


def vu_par_le_faisceau(e, metres, faisceau):
    """Écho d'un point à `metres` de l'avion : précipitations et sol, selon le faisceau.
    `e` : précipitations seules (nombre), ou (précipitations, base, sommet) ; `faisceau` :
    None (antenne ignorée) ou {tilt (°), alt (m), sol (m), ouverture (°)}."""
    if e is None:
        return 0.0
    if not isinstance(e, tuple):
        return float(e)
    precip, base, sommet = e
    if faisceau is None:
        return precip
    centre = (faisceau["alt"] + metres * math.tan(math.radians(faisceau["tilt"]))
              + metres * metres / (2 * RAYON_TERRE))
    demi = max(150.0, metres * math.tan(math.radians(faisceau["ouverture"])))
    bas, haut = centre - demi, centre + demi
    sol = faisceau["sol"]
    v = 0.0
    if precip > 0:
        plafond = sommet if sommet > base else sol + 3000.0     # colonne de pluie : du sol
        if haut >= sol and bas <= plafond:                     # au sommet des nuages
            v = precip
    if centre < sol:          # l'axe du faisceau touche le sol (un bord qui frôle : rien,
        v = max(v, SOL)       # comme le radar d'X-Plane en WX, au sol, tilt à +2°)
    return v


def image(echo, lat, lon, cap, portee, seuils, geo=None, faisceau=None):
    """Image du radar : LIGNES listes de COLONNES niveaux. `echo(lat, lon)` → précipitations
    (0..1), ou (précipitations, base, sommet), ou None (point pas encore balayé)."""
    geo = geo if geo is not None else geometrie()
    cos_lat = math.cos(math.radians(lat)) or 1e-6
    k = portee / NM_PAR_DEGRE
    m = portee * METRES_PAR_NM
    axe = math.radians(cap)
    brute = {}
    for cellule, pts in geo.items():
        somme = 0.0
        for d, a in pts:
            relevement = axe + a
            e = echo(lat + d * k * math.cos(relevement),
                      lon + d * k * math.sin(relevement) / cos_lat)
            somme += vu_par_le_faisceau(e, d * m, faisceau)
        brute[cellule] = somme / len(pts)
    lignes = [[0] * radar_card.COLONNES for _ in range(radar_card.LIGNES)]
    for (row, col), v in brute.items():           # lissage : centre 4, côtés 2, coins 1
        total, poids = 4 * v, 4
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == dc == 0:
                    continue
                w = 1 if dr and dc else 2
                voisin = brute.get((row + dr, col + dc))
                if voisin is not None:
                    total += w * voisin
                    poids += w
        lignes[row][col] = niveau(total / poids, seuils)
    return lignes


def interpoler(table, x):
    """Table {x: y} : y pour x, linéaire entre les points, bornée aux extrémités."""
    pts = sorted(table.items())
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


# Mire du TEST : bandes concentriques (distance 0..1 → niveau), comme le radar du 146
BANDES_TEST = ((0.42, 1), (0.62, 2), (0.85, 3), (1.01, 4))


def mire():
    lignes = vide()
    for (row, col), (d, _a) in radar_card.cellules_du_secteur(90, marge_bas=24).items():
        lignes[row][col] = next(n for limite, n in BANDES_TEST if d < limite)
    return lignes


def vide():
    return [[0] * radar_card.COLONNES for _ in range(radar_card.LIGNES)]


class WeatherRadar(SurEcranRadar, Control):
    type = "weather_radar"
    quiet = True
    needs_radar = True
    ESSAI = N_("Mire de TEST (bandes vert, jaune, rouge, magenta)")
    _essai = False

    @property
    def essai(self):
        return self._essai

    @essai.setter
    def essai(self, oui):
        """Mire du TEST, quels que soient les boutons et X-Plane."""
        if bool(oui) != self._essai:
            self._essai = bool(oui)
            self._reglage()

    def __init__(self, name, portee=40, niveaux=(0.2, 0.5, 0.8, 0.97), points=400,
                 bouton_mode=None, modes=None, bouton_portee=None, portees=None,
                 bouton_tilt=None, tilt=None, ouverture=4.0, **kw):
        super().__init__(name, [], **kw)
        self.portee = float(portee)
        self.seuils = tuple(float(s) for s in niveaux)
        if len(self.seuils) != 4 or list(self.seuils) != sorted(self.seuils):
            raise ValueError(tr("{nom} : niveaux = 4 seuils croissants (vert, jaune, rouge, magenta)")
                             .format(nom=name))
        self.points = int(points)
        self.bouton_mode, self.bouton_portee, self.bouton_tilt = bouton_mode, bouton_portee, bouton_tilt
        self.modes = {int(k): str(v) for k, v in (modes or {}).items()}
        for v in self.modes.values():
            if v not in MODES:
                raise ValueError(tr("{nom} : mode {mode} inconnu ({modes})").format(
                    nom=name, mode=repr(v), modes=", ".join(MODES)))
        self.portees = [None if str(p).lower() == "test" else float(p) for p in (portees or [])]
        self.test = False             # bouton de portée sur TEST : mire
        self.table_tilt = {float(k): float(v) for k, v in (tilt or {}).items()}
        if bouton_tilt and len(self.table_tilt) < 2:
            raise ValueError(tr("{nom} : tilt = au moins deux points {{position: degrés}}")
                             .format(nom=name))
        self.ouverture = float(ouverture)
        self.mode = "wx"
        self.tilt = None              # degrés ; None : antenne ignorée (pas de bouton)
        self.radar = None             # sim/xplane_radar.XPlaneRadar, branché par le moteur
        self.position = {}
        self._geo = geometrie()
        self._image = vide()          # dernière image calculée
        self._envoyees = vide()       # ce que l'écran affiche
        self._trames = []
        self._derniere = -1e9
        self._phase = None
        self.reset_display()

    def attach_radar(self, radar):
        self.radar = radar

    def sim_datarefs(self):
        refs = [LAT, LON, CAP, ALT, HAUTEUR]
        return refs + [r for r in (self.bouton_mode, self.bouton_portee, self.bouton_tilt) if r]

    def on_sim(self, name, value, t):
        if name == self.bouton_mode:
            mode = self.modes.get(int(round(float(value))), self.mode)
            if mode != self.mode:
                self.mode = mode
                self._reglage()
        elif name == self.bouton_portee:
            i = int(round(float(value)))
            if not 0 <= i < len(self.portees):
                return
            test = self.portees[i] is None
            if test != self.test or (not test and self.portees[i] != self.portee):
                self.test = test
                if not test:
                    self.portee = self.portees[i]
                self._reglage()
        elif name == self.bouton_tilt:
            tilt = round(interpoler(self.table_tilt, float(value)), 1)
            if tilt != self.tilt:
                self.tilt = tilt
                self._poster([self._parametres()])
                self._derniere = -1e9                         # nouvelle image tout de suite
        else:
            self.position[name] = float(value)

    def update(self, active, t):
        pass

    def _parametres(self):
        if self._essai:                       # la mire se voit même bouton sur OFF ou STBY
            return radar_card.parametres(None, self.mode if self.mode in AVEC_ECHOS else "wx",
                                         self.tilt)
        return radar_card.parametres(None if self.test else self.portee, self.mode, self.tilt)

    @property
    def wants_radar(self):
        """L'image a-t-elle besoin du flux d'X-Plane ?"""
        return self.mode in AVEC_ECHOS and not self.test and not self._essai

    def _reglage(self):
        """Mode ou portée changés : écran effacé, nouvelle image tout de suite."""
        self.reset_display()
        self._derniere = -1e9

    def reset_display(self):
        """Écran à (re)partir de zéro : il efface ses échos (E), puis tout est renvoyé."""
        self._envoyees = vide()
        self._trames = []
        self._poster([radar_card.effacer(), self._parametres()])

    def ecran_actuel(self):
        return ([radar_card.effacer(), self._parametres()]
                + [radar_card.ligne(n, l) for n, l in enumerate(self._envoyees) if any(l)])

    def _faisceau(self):
        if self.tilt is None or ALT not in self.position:
            return None
        sol = self.position[ALT] - self.position.get(HAUTEUR, 0.0)
        return {"tilt": self.tilt, "alt": self.position[ALT], "sol": sol,
                "ouverture": self.ouverture}

    def poll(self, t):
        if not self._essai and (self.radar is None or not {LAT, LON, CAP} <= set(self.position)):
            return None
        if t - self._derniere >= PERIODE:
            self._derniere = t
            if self._essai or (self.test and self.mode != "arret"):
                self._image = mire()
            elif self.mode in AVEC_ECHOS and self.radar.grille:
                echo = getattr(self.radar, "echo", None) or self.radar.precipitations
                self._image = image(echo, self.position[LAT], self.position[LON],
                                    self.position[CAP], self.portee, self.seuils, self._geo,
                                    self._faisceau())
            else:
                self._image = vide()
            self._phase = None                                # renvoyer selon l'image
        phase = int(t / CLIGNOTEMENT) % 2 if self.mode == "cyc" and not self._essai else 0
        if phase == self._phase:
            return None
        self._phase = phase
        montree = self._image if not phase else [[v if v < 3 else 0 for v in l] for l in self._image]
        self._poster([radar_card.ligne(n, l) for n, l in enumerate(montree)
                      if self._envoyees[n] != l])
        self._envoyees = montree
        echos = sum(1 for l in self._image for v in l if v)
        portee = "TEST" if self.test or self._essai else tr("portée {portee:g} NM").format(portee=self.portee)
        if self.tilt is not None:
            value = tr("{mode}, {portee}, tilt {tilt:+.1f}°, {n} cellules d'échos").format(
                mode=NOMS[self.mode], portee=portee, tilt=self.tilt, n=echos)
        else:
            value = tr("{mode}, {portee}, {n} cellules d'échos").format(
                mode=NOMS[self.mode], portee=portee, n=echos)
        if value != self.value:
            self.value = value
            return value
        return None

    def take_serial(self):
        """Trames à envoyer à l'écran par le port série, dans l'ordre."""
        out, self._trames = self._trames, []
        return out

    def describe(self):
        return tr("radar météo, portée {portee:g} NM").format(portee=self.portee)
