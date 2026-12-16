"""Page NAV du GNS 430, redessinée sur l'écran 480 x 320 du radar (hw/radar_card.py, mode
page) : X-Plane n'expose pas l'image du 430, mais ses valeurs, et l'écran série est trop
lent pour une image (300 Ko, près de 30 s à 115 200 bauds). Pepit place les textes et les
rectangles ; seuls ceux qui changent partent vers la carte.

    gns430:
      type: gns430
      gps: 2                  # le 430 n° 2 (COM 2, VLOC 2, GPS 2) ; 1 pour le premier
      bandeau: true           # sous la page : COM, NAV de l'autre radio et transpondeur

Ce qui est montré : COM et VLOC (active, attente ; l'attente en surbrillance quand le
bouton du 430 la règle), le mode du CDI (ENR, TERM, APR…), la barre du CDI et TO/FROM,
DIS, DTK, BRG, GS, TRK, ETE, la source du CDI (GPS ou VLOC). Avionique coupée : écran noir.
Ce qui ne l'est pas : la carte, le plan de vol, le nom du point (X-Plane ne les donne pas
en valeurs).

Datarefs relevés dans la liste officielle d'X-Plane 12 (Resources/plugins/DataRefs.txt),
le 2026-12-09. Vérifiés avec le C172 au sol : fréquences, mode du CDI, pleine échelle
(BORD_CDI). Restent à comparer en vol, un point actif : DTK, BRG, ETE et l'aiguille.
"""

from ..hw import radar_card as ecran
from ..hw.radar_card import rgb
from ..hw.radar_miroir import SurEcranRadar
from ..langues import N_, tr
from .controls import Control

FOND = 0x1010                   # bleu du 430 (16, 0, 132) : ses deux octets sont égaux,
                                # l'écran le remplit bien plus vite (arduino/…/ecran.h)
NOIR = 0
CYAN = rgb(0, 220, 230)
BLANC = rgb(255, 255, 255)
VERT = rgb(0, 220, 0)
MAGENTA = rgb(230, 0, 230)
GRIS = rgb(140, 140, 160)

PERIODE = 0.1                   # s : au plus 10 mises à jour de la page par seconde
KT_PAR_MS = 1.943844
POINTS_CDI = 5                  # points dessinés de part et d'autre du centre de la barre
BORD_CDI = 2.5                  # écart X-Plane (« dots », échelle de ses HSI) au bord de la
                                # barre : 0,8 NM par point en ENR ↔ « 2.0 » sur le 430
                                # d'X-Plane (vérifié le 2026-12-09, C172, X-Plane 12.4.4)
PAS_CDI = 26                    # pixels entre deux points
CENTRE_CDI = 332
SENSIBILITES = ("OCN", "ENR", "TERM", "DPRT", "MAPR", "APR", "RNPAR", "LNAV", "LNAV+V",
                "L/VNAV", "LP", "LPV", "LP+V", "GLS")
COLONNES = (236, 332, 428)      # centres des colonnes DIS/DTK/BRG et GS/TRK/ETE
LARGEUR_VALEUR = 5              # caractères d'une valeur (taille 3 : 18 pixels chacun)


# Mire d'essai : une page remplie de valeurs fixes, comme en vol (unités d'X-Plane)
ESSAI_VALEURS = {
    "com": 118505, "com_att": 121500, "nav": 11030, "nav_att": 10990, "curseur": 0,
    "source": 2, "dis": 12.4, "dtk": 270, "cap": 265, "rel": 10, "ete": 7.4, "cdi": 0.8,
    "tofrom": 1, "echelle": 0.4, "mode": 1, "gs": 51.4, "trk": 268, "avionique": 1,
    "com2": 122800, "com2_att": 119100, "nav2": 11360, "nav2_att": 11500, "xpdr": 7000,
}


# ---------------------------------------------------------------- textes des valeurs
def frequence_com(khz):
    return "---.---" if khz is None else f"{khz / 1000:.3f}"


def frequence_nav(dizaines_khz):
    return "---.--" if dizaines_khz is None else f"{dizaines_khz / 100:.2f}"


def distance(nm):
    if nm is None or nm < 0:
        return "--.-"
    return f"{nm:.1f}" if nm < 100 else f"{nm:.0f}"


def angle(degres):
    return "---^" if degres is None else f"{round(degres) % 360:03d}^"


def vitesse(kt):
    if kt is None:
        return "---"
    return f"{kt:.1f}" if kt < 10 else f"{kt:.0f}"


def duree(minutes):
    """ETE : « MM:SS » sous une heure, « HH:MM » au-delà."""
    if minutes is None or minutes < 0 or minutes >= 100 * 60:
        return "--:--"
    if minutes < 60:
        s = int(round(minutes * 60))
        return f"{s // 60:02d}:{s % 60:02d}"
    m = int(round(minutes))
    return f"{m // 60:02d}:{m % 60:02d}"


def pleine_echelle(nm_par_point):
    """Distance au bord de la barre du CDI (« 2.0 »)."""
    if not nm_par_point or nm_par_point <= 0:
        return ""
    x = nm_par_point * BORD_CDI
    return f"{x:.1f}" if x >= 0.95 else f"{x:.2f}".rstrip("0")


def transpondeur(code):
    return "----" if code is None else f"{int(code):04d}"


def _centre(cx, chaine, taille, largeur):
    """x du texte `largeur` caractères centré sur cx (complété d'espaces : il efface l'ancien)."""
    return cx - largeur * 3 * taille, chaine.center(largeur)


def _x_rectangle(trame):
    """x d'une trame « R »."""
    return (trame[4] << 8) | trame[5]


class Gns430Page(SurEcranRadar, Control):
    type = "gns430"
    quiet = True
    ESSAI = N_("Page d'essai (valeurs fixes)")
    _essai = False

    @property
    def essai(self):
        return self._essai

    @essai.setter
    def essai(self, oui):
        """Mire : la page remplie de ESSAI_VALEURS, redessinée entière."""
        self._essai = bool(oui)
        self._envoye, self._allume, self._aiguille = {}, None, None
        self._derniere = -1e9

    def _valeurs(self):
        return ESSAI_VALEURS if self._essai else self.v

    def __init__(self, name, gps=2, bandeau=True, **kw):
        super().__init__(name, [], **kw)
        self.gps = int(gps)
        if self.gps not in (1, 2):
            raise ValueError(tr("{nom} : gps = 1 ou 2 (le premier ou le second 430)").format(nom=name))
        self.bandeau = bool(bandeau)
        n, autre = self.gps, 3 - self.gps
        p = "gps" if n == 1 else "gps2"
        cote = "pilot" if n == 1 else "copilot"
        r = "sim/cockpit2/radios/actuators/"
        g = "sim/cockpit/radios/"
        self.refs = {
            "com": f"{r}com{n}_frequency_hz_833", "com_att": f"{r}com{n}_standby_frequency_hz_833",
            "nav": f"{r}nav{n}_frequency_hz", "nav_att": f"{r}nav{n}_standby_frequency_hz",
            "curseur": f"sim/cockpit/g430/g430_nav_com_sel[{n - 1}]",       # 0 COM, 1 NAV
            "source": f"{r}HSI_source_select_{cote}",                       # 2, 3 : GPS
            "dis": f"{g}{p}_dme_dist_m", "dtk": f"{g}{p}_obs_degm", "rel": f"{g}{p}_dir_degt",
            "ete": f"{g}{p}_dme_time_secs", "cdi": f"{g}{p}_hdef_dot", "tofrom": f"{g}{p}_fromto",
            "echelle": f"{g}{p}_hdef_nm_per_dot", "mode": f"{g}{p}_cdi_sensitivity",
            "cap": "sim/flightmodel/position/mag_psi",
            "gs": "sim/flightmodel/position/groundspeed",
            "trk": "sim/cockpit2/gauges/indicators/ground_track_mag_pilot",
            "avionique": "sim/cockpit2/switches/avionics_power_on",
        }
        if self.bandeau:
            self.refs.update({
                "com2": f"{r}com{autre}_frequency_hz_833",
                "com2_att": f"{r}com{autre}_standby_frequency_hz_833",
                "nav2": f"{r}nav{autre}_frequency_hz",
                "nav2_att": f"{r}nav{autre}_standby_frequency_hz",
                "xpdr": f"{r}transponder_code",
            })
        self._cle = {ref: cle for cle, ref in self.refs.items()}
        self.v = {}                      # clé → dernière valeur reçue
        self._envoye = {}                # zone → trames déjà affichées
        self._trames = []
        self._derniere = -1e9
        self._allume = None              # avionique sous tension, telle qu'affichée
        self.reset_display()

    # ------------------------------------------------------------ X-Plane
    def sim_datarefs(self):
        return list(self.refs.values())

    def on_sim(self, name, value, t):
        cle = self._cle.get(name)
        if cle is not None:
            self.v[cle] = float(value)

    def update(self, active, t):
        pass

    # ------------------------------------------------------------ écran
    def reset_display(self):
        """Écran (re)démarré : tout est redessiné au prochain tour."""
        self._envoye = {}
        self._allume = None
        self._trames = []
        self._derniere = -1e9
        self._aiguille = None            # x de l'aiguille du CDI affichée

    def _valide(self):
        """Un point actif (TO ou FROM) : sinon DIS, DTK, BRG et ETE sont des tirets."""
        return self._valeurs().get("tofrom", 0) in (1, 2)

    def fixe(self):
        """Ce qui ne change jamais : cadres et légendes."""
        n = self.gps
        t = [ecran.effacer_page(FOND)]
        for y in (4, 104):                                   # cadres COM et VLOC
            t += [ecran.rectangle(4, y, 176, 96, CYAN), ecran.rectangle(6, y + 2, 172, 92, FOND)]
        t += [ecran.texte(10, 10, f"COM {n}", 2, BLANC, FOND),
              ecran.texte(10, 110, f"VLOC {n}", 2, BLANC, FOND),
              ecran.rectangle(4, 206, 176, 38, CYAN), ecran.rectangle(6, 208, 172, 34, NOIR),
              ecran.rectangle(188, 4, 288, 52, NOIR)]         # barre du CDI
        t += self._points_cdi()
        t += [ecran.rectangle(188, 60, 288, 32, NOIR),        # TO / FROM
              ecran.rectangle(188, 120, 288, 92, NOIR)]       # valeurs
        for cx, nom in zip(COLONNES, ("DIS", "DTK", "BRG")):
            t.append(ecran.texte(cx - len(nom) * 6, 100, nom, 2, CYAN, FOND))
        for cx, nom in zip(COLONNES, ("GS", "TRK", "ETE")):
            t.append(ecran.texte(cx - len(nom) * 6, 216, nom, 2, CYAN, FOND))
        t.append(ecran.rectangle(4, 250, 472, 26, NOIR))     # barre du bas
        if self.bandeau:
            t.append(ecran.rectangle(0, 280, 480, 2, CYAN))
        return t

    @staticmethod
    def _point_cdi(k):
        x = CENTRE_CDI + k * PAS_CDI
        return (ecran.rectangle(x - 1, 8, 3, 30, BLANC) if k == 0 else      # repère du centre
                ecran.rectangle(x - 2, 20, 4, 4, CYAN))

    def _points_cdi(self):
        return [self._point_cdi(k) for k in range(-POINTS_CDI, POINTS_CDI + 1)]

    def _effacer_aiguille(self, x):
        """L'aiguille quitte x : son rectangle repeint en noir, et le point qu'elle cachait
        redessiné (3 trames au lieu de repeindre toute la barre : chacune coûte un
        aller-retour de 3,5 ms avec la carte, mesuré le 2026-12-09)."""
        t = [ecran.rectangle(x - 3, 8, 6, 30, NOIR)]
        k = round((x - CENTRE_CDI) / PAS_CDI)
        if abs(k) <= POINTS_CDI and abs(x - (CENTRE_CDI + k * PAS_CDI)) <= 5:
            t.append(self._point_cdi(k))
        return t

    def zones(self):
        """Zone → trames qui la dessinent, d'après les valeurs reçues. Chaque zone efface
        ce qu'elle remplace (texte complété d'espaces, ou fond repeint)."""
        v, z = self._valeurs(), {}
        valide = self._valide()

        def txt(x, y, chaine, taille, couleur, fond=NOIR):
            return ecran.texte(x, y, chaine, taille, couleur, fond)

        # COM et VLOC : l'attente en surbrillance quand le bouton du 430 la règle
        curseur = int(v.get("curseur", 0))
        for cle, y0, fmt, largeur, indice in (("com", 4, frequence_com, 7, 0),
                                              ("nav", 104, frequence_nav, 7, 1)):
            z[cle] = [txt(10, y0 + 30, fmt(v.get(cle)).ljust(largeur), 3, BLANC, FOND)]
            choisi = curseur == indice
            fond = CYAN if choisi else FOND
            z[cle + "_att"] = [ecran.rectangle(8, y0 + 58, 168, 30, fond),
                               txt(10, y0 + 62, fmt(v.get(cle + "_att")).ljust(largeur), 3,
                                   NOIR if choisi else CYAN, fond)]
        mode = int(v.get("mode", 1))
        nom = SENSIBILITES[mode] if 0 <= mode < len(SENSIBILITES) else "?"
        x, chaine = _centre(92, nom, 2, 6)
        z["mode"] = [txt(x, 218, chaine, 2, VERT)]

        # aiguille du CDI (poll() efface l'ancienne) ; aucune sans point actif
        z["cdi"] = []
        if valide and "cdi" in v:
            d = max(-BORD_CDI, min(BORD_CDI, v["cdi"])) / BORD_CDI * POINTS_CDI
            x = 2 * round((CENTRE_CDI + d * PAS_CDI) / 2)    # au pixel pair : moins d'envois
            z["cdi"] = [ecran.rectangle(x - 3, 8, 6, 30, VERT)]
        echelle = pleine_echelle(v.get("echelle")).ljust(4)
        z["echelle"] = [txt(192, 40, echelle, 2, CYAN), txt(472 - 4 * 12, 40, echelle.rjust(4), 2, CYAN)]
        tofrom = {1: "TO", 2: "FROM"}.get(int(v.get("tofrom", 0)), "")
        x, chaine = _centre(CENTRE_CDI, tofrom, 2, 4)
        z["tofrom"] = [txt(x, 69, chaine, 2, MAGENTA)]

        # DIS, DTK, BRG ; GS, TRK, ETE
        brg = None
        if valide and "rel" in v and "cap" in v:
            brg = v["cap"] + v["rel"]
        gs = v["gs"] * KT_PAR_MS if "gs" in v else None
        hauts = (distance(v.get("dis")) if valide else "--.-",
                 angle(v.get("dtk")) if valide else "---^",
                 angle(brg))
        bas = (vitesse(gs), angle(v.get("trk")),
               duree(v.get("ete")) if valide and gs and gs > 1 else "--:--")
        for nom, valeurs, y in (("haut", hauts, 132), ("bas", bas, 176)):
            for k, (cx, valeur) in enumerate(zip(COLONNES, valeurs)):
                x, chaine = _centre(cx, valeur, 3, LARGEUR_VALEUR)
                z[f"{nom}{k}"] = [txt(x, y, chaine, 3, VERT)]

        # barre du bas : source du CDI, et X-Plane absent
        source = "GPS" if int(v.get("source", 2)) in (2, 3) else "VLOC"
        z["source"] = [txt(10, 256, source.ljust(4), 2, BLANC)]
        z["liaison"] = [txt(470 - 9 * 12, 256, " " * 9 if self.sim_connected or self._essai else "X-PLANE ?",
                            2, GRIS)]

        if self.bandeau:                                     # l'autre radio, le transpondeur
            m = 3 - self.gps
            z["bandeau1"] = [txt(8, 286, f"COM{m} {frequence_com(v.get('com2'))}/"
                                 f"{frequence_com(v.get('com2_att'))}".ljust(20), 2, BLANC, FOND),
                             txt(470 - 9 * 12, 286, f"XPDR {transpondeur(v.get('xpdr'))}", 2,
                                 VERT, FOND)]
            z["bandeau2"] = [txt(8, 304, f"NAV{m} {frequence_nav(v.get('nav2'))}/"
                                 f"{frequence_nav(v.get('nav2_att'))}".ljust(20), 2, BLANC, FOND)]
        return z

    def poll(self, t):
        if t - self._derniere < PERIODE:
            return None
        self._derniere = t
        allume = int(self._valeurs().get("avionique", 1)) != 0
        if allume != self._allume:                           # mise sous tension, ou coupure
            self._allume = allume
            self._envoye = {}
            self._aiguille = None
            self._poster(self.fixe() if allume else [ecran.effacer_page(NOIR)])
        if not allume:
            return self._valeur(tr("avionique coupée : écran noir"))
        for zone, trames in self.zones().items():
            if self._envoye.get(zone) != trames:
                self._envoye[zone] = trames
                if zone == "cdi":                            # l'aiguille a bougé
                    if self._aiguille is not None:
                        self._poster(self._effacer_aiguille(self._aiguille))
                    self._aiguille = _x_rectangle(trames[0]) + 3 if trames else None
                self._poster(trames)
        v = self._valeurs()
        return self._valeur(f"COM{self.gps} {frequence_com(v.get('com'))}/"
                            f"{frequence_com(v.get('com_att'))}, VLOC{self.gps} "
                            f"{frequence_nav(v.get('nav'))}/{frequence_nav(v.get('nav_att'))}")

    def _valeur(self, value):
        if value != self.value:
            self.value = value
            return value
        return None

    def take_serial(self):
        """Trames à envoyer à l'écran par le port série, dans l'ordre."""
        out, self._trames = self._trames, []
        return out

    def ecran_actuel(self):
        if self._allume is None:
            return []
        if not self._allume:
            return [ecran.effacer_page(NOIR)]
        return self.fixe() + [t for trames in self._envoye.values() for t in trames]

    def describe(self):
        return tr("page NAV du GNS 430 n° {gps} (écran série)").format(gps=self.gps)
