"""Dessin des cadrans (logic/cadrans.py) : chaque modèle a sa fonction, qui dessine un
cadran dans son rectangle à partir de l'état que donne la logique. Rien n'est calculé
ici : angles, textes et positions viennent du modèle.

Dessins vectoriels génériques : ce qui est propre à un avion (échelles, inscriptions,
fichiers SVG) est dans le catalogue (config/cadrans/), pas ici. Les premiers modèles
s'inspirent des instruments du BAe 146 (graduations, couleurs), sans reprendre les
images d'aucun add-on. Unité de dessin : `k` pixels par mm.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath,
                           QPen, QPolygonF, QRadialGradient)

PANNEAU = QColor(74, 79, 84)           # gris du tableau de bord
CADRE = QColor(96, 104, 112)           # boîtier d'instrument
CADRE_BORD = QColor(52, 56, 60)
FACE = QColor(14, 14, 15)              # cadran
BLANC = QColor(236, 236, 230)
GRIS = QColor(150, 150, 146)
ORANGE = QColor(245, 150, 20)
JAUNE = QColor(250, 210, 40)
CIEL = QColor(30, 170, 205)
CIEL_HAUT = QColor(10, 120, 170)
SOL = QColor(120, 78, 36)
SOL_BAS = QColor(70, 44, 20)
ROUGE = QColor(220, 40, 30)
LED = QColor(255, 96, 40)              # chiffres lumineux (MILES, GND SPEED, RAD ALT)
VITRE = QColor(58, 54, 46)             # fond de la fenêtre des vibrations
POLICE = "Liberation Sans"
POLICE_ETROITE = "Liberation Sans Narrow"
CHIFFRES = "Liberation Mono"


# ---------------------------------------------------------------- outils
def polaire(cx, cy, r, deg):
    """Point à `r` du centre, à `deg` degrés (sens horaire depuis le haut)."""
    a = math.radians(deg)
    return QPointF(cx + r * math.sin(a), cy - r * math.cos(a))


def police(taille_px, gras=False, famille=POLICE):
    f = QFont(famille)
    f.setPixelSize(max(1, round(taille_px)))
    f.setBold(gras)
    return f


def texte(p, x, y, txt, taille_px, couleur, gras=False, famille=POLICE, ancre="centre"):
    """Texte centré (ou aligné à gauche / droite) sur (x, y), y au milieu des capitales."""
    if not txt:
        return
    f = police(taille_px, gras, famille)
    fm = QFontMetricsF(f)
    largeur = fm.horizontalAdvance(txt)
    dx = {"centre": -largeur / 2, "gauche": 0, "droite": -largeur}[ancre]
    p.setFont(f)
    p.setPen(couleur)
    p.drawText(QPointF(x + dx, y + fm.capHeight() / 2), txt)


def trait(p, a, b, couleur, epaisseur):
    p.setPen(QPen(couleur, epaisseur, Qt.SolidLine, Qt.FlatCap))
    p.drawLine(a, b)


def boitier(p, rect, k, rond=False):
    """Boîtier gris d'un instrument, vis aux coins."""
    p.setPen(QPen(CADRE_BORD, 0.6 * k))
    p.setBrush(CADRE)
    p.drawRoundedRect(rect, 4 * k, 4 * k)
    p.setBrush(CADRE_BORD)
    p.setPen(Qt.NoPen)
    v = 3.2 * k
    for x in (rect.left() + v, rect.right() - v):
        for y in (rect.top() + v, rect.bottom() - v):
            p.drawEllipse(QPointF(x, y), 1.3 * k, 1.3 * k)


def graduations(p, cx, cy, r, de, a, pas, long_tous, k, couleur=BLANC, longueur=(2.2, 4.0),
                epaisseur=(0.45, 0.8)):
    """Graduations de `de` à `a` (degrés), une tous les `pas`, longues tous les `long_tous`."""
    n = round((a - de) / pas)
    for i in range(n + 1):
        ang = de + i * pas
        grand = (i % long_tous) == 0
        l = longueur[1 if grand else 0] * k
        trait(p, polaire(cx, cy, r, ang), polaire(cx, cy, r - l, ang), couleur,
              epaisseur[1 if grand else 0] * k)


def aiguille(p, cx, cy, longueur, deg, largeur, couleur, queue=0.0):
    """Aiguille effilée de `queue` (derrière le centre) à `longueur`."""
    p.save()
    p.translate(cx, cy)
    p.rotate(deg)
    p.setPen(Qt.NoPen)
    p.setBrush(couleur)
    p.drawPolygon(QPolygonF([QPointF(-largeur / 2, queue), QPointF(largeur / 2, queue),
                             QPointF(largeur * 0.18, -longueur), QPointF(-largeur * 0.18, -longueur)]))
    p.restore()


def rose(p, cx, cy, r, cap, k, chiffres=True):
    """Rose des caps tournante : graduations tous les 5°, chiffres tous les 30°."""
    p.save()
    p.translate(cx, cy)
    p.rotate(-cap)
    graduations(p, 0, 0, r, 0, 355, 5, 2, k, longueur=(2.4, 4.2))
    if chiffres:
        for deg in range(0, 360, 30):
            p.save()
            p.rotate(deg)
            texte(p, 0, -r + 8.0 * k, str(deg // 10), 5.2 * k, BLANC, True)
            p.restore()
    p.restore()


def flag(p, x, y, txt, k):
    """Drapeau de panne : rouge, texte blanc."""
    f = police(3.6 * k, True)
    w = QFontMetricsF(f).horizontalAdvance(txt) + 2.4 * k
    p.setPen(Qt.NoPen)
    p.setBrush(ROUGE)
    p.drawRect(QRectF(x - w / 2, y - 2.6 * k, w, 5.2 * k))
    texte(p, x, y, txt, 3.6 * k, BLANC, True)


def fenetre_chiffres(p, rect, txt, k, couleur=LED, taille=None):
    """Fenêtre noire à chiffres lumineux (vide : éteinte)."""
    p.setPen(QPen(CADRE_BORD, 0.4 * k))
    p.setBrush(QColor(4, 4, 4))
    p.drawRect(rect)
    if txt:
        texte(p, rect.center().x(), rect.center().y(), txt, taille or rect.height() * 0.62,
              couleur, True, CHIFFRES)


COULEURS = {"blanc": BLANC, "jaune": JAUNE, "orange": ORANGE, "rouge": ROUGE,
            "vert": QColor(60, 200, 90)}


# ---------------------------------------------------------------- modèles dessinés par Pepit
def horizon(p, r, e, k):
    """Horizon artificiel : sphère (ciel, sol, échelle d'assiette), échelle de roulis,
    maquette orange, barres du directeur de vol, glide à droite, localizer en bas,
    bille en dessous."""
    cx, cy = r.center().x(), r.top() + 63.5 * k
    boitier(p, r, k)
    face = QRectF(cx - 54 * k, cy - 54 * k, 108 * k, 108 * k)
    p.setPen(Qt.NoPen)
    p.setBrush(FACE)
    p.drawRoundedRect(face, 14 * k, 14 * k)
    rs = 40 * k                                     # rayon de la sphère
    par_degre = rs / 32                             # pixels par degré d'assiette
    sphere = QPainterPath()
    sphere.addEllipse(QPointF(cx, cy), rs, rs)
    p.save()
    p.setClipPath(sphere)
    p.translate(cx, cy)
    p.rotate(-e["roulis"])
    dy = e["tangage"] * par_degre
    ciel = QRadialGradient(QPointF(0, dy - rs), rs * 2.2)
    ciel.setColorAt(0, CIEL)
    ciel.setColorAt(1, CIEL_HAUT)
    p.fillRect(QRectF(-2 * rs, dy - 3 * rs, 4 * rs, 3 * rs), QBrush(ciel))
    sol = QRadialGradient(QPointF(0, dy + rs), rs * 2.2)
    sol.setColorAt(0, SOL)
    sol.setColorAt(1, SOL_BAS)
    p.fillRect(QRectF(-2 * rs, dy, 4 * rs, 3 * rs), QBrush(sol))
    trait(p, QPointF(-2 * rs, dy), QPointF(2 * rs, dy), BLANC, 0.7 * k)
    for deg in range(-60, 61, 5):                   # échelle d'assiette
        if deg == 0:
            continue
        y = dy - deg * par_degre
        if abs(y) > rs * 1.1:
            continue
        large = 9 * k if deg % 10 == 0 else 4.5 * k
        trait(p, QPointF(-large, y), QPointF(large, y), BLANC, 0.45 * k)
        if deg % 10 == 0:
            for sx in (-1, 1):
                texte(p, sx * (large + 4 * k), y, str(abs(deg)), 3.4 * k, BLANC)
    p.restore()
    # échelle de roulis (fixe) et son index (tourne avec la sphère)
    for deg in (-60, -45, -30, -20, -10, 10, 20, 30, 45, 60):
        l = 4.5 * k if abs(deg) in (30, 60) else 3 * k
        trait(p, polaire(cx, cy, rs + 2 * k, deg), polaire(cx, cy, rs + 2 * k + l, deg), BLANC,
              0.7 * k)
    p.setPen(Qt.NoPen)
    p.setBrush(BLANC)
    sommet = polaire(cx, cy, rs + 2 * k, 0)
    p.drawPolygon(QPolygonF([sommet, polaire(cx, cy, rs + 6.5 * k, -3.5),
                             polaire(cx, cy, rs + 6.5 * k, 3.5)]))
    p.setBrush(ORANGE)
    index = polaire(cx, cy, rs - 0.5 * k, -e["roulis"])
    p.save()
    p.translate(index)
    p.rotate(-e["roulis"])
    p.drawPolygon(QPolygonF([QPointF(0, 0), QPointF(-2.4 * k, 4 * k), QPointF(2.4 * k, 4 * k)]))
    p.restore()
    # directeur de vol : barre de tangage (horizontale) et de roulis (verticale)
    if e["dv"]:
        y = cy - e["dv_tangage"] * par_degre
        x = cx + e["dv_roulis"] / 30 * rs * 0.6
        trait(p, QPointF(cx - rs * 0.7, y), QPointF(cx + rs * 0.7, y), QColor(235, 225, 190),
              1.1 * k)
        trait(p, QPointF(x, cy - rs * 0.7), QPointF(x, cy + rs * 0.7), QColor(235, 225, 190),
              1.1 * k)
    # maquette (fixe) : ailes orange et « W » central
    p.setPen(QPen(ORANGE, 1.4 * k, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
    p.setBrush(Qt.NoBrush)
    for sx in (-1, 1):
        p.drawPolyline(QPolygonF([QPointF(cx + sx * 26 * k, cy), QPointF(cx + sx * 13 * k, cy),
                                  QPointF(cx + sx * 13 * k, cy + 4.5 * k),
                                  QPointF(cx + sx * 9 * k, cy + 4.5 * k)]))
    p.setPen(QPen(QColor(20, 20, 20), 1.0 * k))
    p.drawPolyline(QPolygonF([QPointF(cx - 8 * k, cy + 4.5 * k), QPointF(cx - 4 * k, cy + 4.5 * k),
                              QPointF(cx, cy), QPointF(cx + 4 * k, cy + 4.5 * k),
                              QPointF(cx + 8 * k, cy + 4.5 * k)]))
    p.setPen(Qt.NoPen)
    p.setBrush(ORANGE)
    p.drawEllipse(QPointF(cx, cy), 1.1 * k, 1.1 * k)
    # glide (à droite) et localizer (en bas) : 2 points de part et d'autre
    pas = 6.5 * k
    gx = cx + rs + 9 * k
    for i in (-2, -1, 1, 2):
        p.setBrush(BLANC)
        p.drawEllipse(QPointF(gx, cy + i * pas), 0.9 * k, 0.9 * k)
    trait(p, QPointF(gx - 2 * k, cy), QPointF(gx + 2 * k, cy), BLANC, 0.6 * k)
    if e["glide"] is not None:
        y = cy - e["glide"] * pas                   # au-dessus du glide : index vers le bas
        p.setBrush(JAUNE)
        p.drawPolygon(QPolygonF([QPointF(gx - 1.5 * k, y), QPointF(gx + 2.5 * k, y - 2 * k),
                                 QPointF(gx + 2.5 * k, y + 2 * k)]))
    ly = cy + rs + 8 * k
    for i in (-2, -1, 1, 2):
        p.setBrush(BLANC)
        p.drawEllipse(QPointF(cx + i * pas, ly), 0.9 * k, 0.9 * k)
    trait(p, QPointF(cx, ly - 2 * k), QPointF(cx, ly + 2 * k), BLANC, 0.6 * k)
    if e["loc"] is not None:
        x = cx + e["loc"] * pas
        p.setBrush(JAUNE)
        p.drawPolygon(QPolygonF([QPointF(x, ly - 1.5 * k), QPointF(x - 2 * k, ly + 2.5 * k),
                                 QPointF(x + 2 * k, ly + 2.5 * k)]))
    # F / S (vitesse) à gauche, sans index pour l'instant
    fx = cx - rs - 8 * k
    texte(p, fx, cy - 24 * k, "F", 5 * k, BLANC, True)
    texte(p, fx, cy + 24 * k, "S", 5 * k, BLANC, True)
    for i in (-2, -1, 0, 1, 2):
        trait(p, QPointF(fx - 2 * k, cy + i * pas), QPointF(fx + 2 * k, cy + i * pas), BLANC,
              0.6 * k)
    # bille
    tube = QRectF(cx - 14 * k, r.top() + 118 * k, 28 * k, 6 * k)
    p.setPen(QPen(GRIS, 0.4 * k))
    p.setBrush(QColor(30, 30, 30))
    p.drawRoundedRect(tube, 3 * k, 3 * k)
    trait(p, QPointF(cx - 3.4 * k, tube.top()), QPointF(cx - 3.4 * k, tube.bottom()), GRIS, 0.5 * k)
    trait(p, QPointF(cx + 3.4 * k, tube.top()), QPointF(cx + 3.4 * k, tube.bottom()), GRIS, 0.5 * k)
    p.setPen(Qt.NoPen)
    p.setBrush(BLANC)
    p.drawEllipse(QPointF(cx + e["bille"] / 8 * 11 * k, tube.center().y()), 2.6 * k, 2.6 * k)
    if e["panne"]:
        flag(p, cx - rs * 0.55, cy - rs * 0.55, "ATT", k)


def anemometre(p, r, e, k):
    """Anémomètre : deux échelles (extérieure, intérieure), anneau Mach, index de
    consigne jaune."""
    cx, cy = r.center().x(), r.center().y()
    rayon = 38 * k
    boitier(p, r, k)
    p.setPen(Qt.NoPen)
    p.setBrush(FACE)
    p.drawEllipse(QPointF(cx, cy), rayon, rayon)
    # (début des traits, longueur petite / grande, position des chiffres, taille)
    styles = ((0.5, 2.4, 4.2, 9.0, 4.4), (13.0, 2.0, 4.0, 21.5, 3.6))
    for echelle, (r0, petit, grand, rc, tc) in zip(e["echelles"], styles):
        for a, longue in echelle["graduations"]:
            trait(p, polaire(cx, cy, rayon - r0 * k, a),
                  polaire(cx, cy, rayon - (r0 + (grand if longue else petit)) * k, a),
                  BLANC, (0.8 if longue else 0.45) * k)
        for a, t in echelle["chiffres"]:
            point = polaire(cx, cy, rayon - rc * k, a)
            texte(p, point.x(), point.y(), t, tc * k, BLANC, True)
    texte(p, cx + 3 * k, cy - 18 * k, "KNOTS", 3 * k, BLANC)
    if e["mach"]:                                   # anneau Mach : libre de graduations
        for m, a in e["mach"]:
            grand = round(m * 100) % 5 == 0
            trait(p, polaire(cx, cy, rayon - 0.5 * k, a),
                  polaire(cx, cy, rayon - (3.5 if grand else 2) * k, a), BLANC,
                  (0.6 if grand else 0.4) * k)
            if grand:
                point = polaire(cx, cy, rayon - 7 * k, a)
                texte(p, point.x(), point.y(), f".{round(m * 100):02d}".rstrip("0"), 3.2 * k, BLANC)
        texte(p, cx - 24 * k, cy + 27 * k, "MACH", 2.6 * k, BLANC)
    if e["consigne"] is not None:                   # index de consigne
        p.setPen(Qt.NoPen)
        p.setBrush(JAUNE)
        p.save()
        p.translate(polaire(cx, cy, rayon, e["consigne"]))
        p.rotate(e["consigne"])
        p.drawPolygon(QPolygonF([QPointF(0, 0), QPointF(-2 * k, -3.2 * k), QPointF(2 * k, -3.2 * k)]))
        p.restore()
    aiguille(p, cx, cy, rayon - 2 * k, e["angle"], 2.6 * k, BLANC, queue=6 * k)
    p.setBrush(QColor(40, 40, 40))
    p.drawEllipse(QPointF(cx, cy), 2.4 * k, 2.4 * k)


def hsi(p, r, e, k):
    """Indicateur de situation horizontale : rose, aiguille de route et barre d'écart
    orange, index de cap, glide à droite, fenêtres MILES et GND SPEED."""
    cx = r.center().x()
    boitier(p, r, k)
    for x, titre, valeur in ((cx - 40 * k, "MILES", e["miles"]),
                             (cx + 40 * k, "GND SPEED", e["vitesse_sol"])):
        fenetre_chiffres(p, QRectF(x - 17 * k, r.top() + 5 * k, 34 * k, 11 * k), valeur, k)
        texte(p, x, r.top() + 20 * k, titre, 3.2 * k, BLANC)
    cy = r.top() + 75 * k
    face = QRectF(cx - 56 * k, r.top() + 25 * k, 112 * k, 104 * k)
    p.setPen(Qt.NoPen)
    p.setBrush(FACE)
    p.drawRoundedRect(face, 6 * k, 6 * k)
    rayon = 46 * k
    rose(p, cx, cy, rayon, e["cap"], k)
    texte(p, cx, r.top() + 21.5 * k, "MAG", 3.2 * k, BLANC)
    p.setBrush(BLANC)
    p.drawPolygon(QPolygonF([QPointF(cx, cy - rayon), QPointF(cx - 2 * k, cy - rayon - 3.6 * k),
                             QPointF(cx + 2 * k, cy - rayon - 3.6 * k)]))
    for deg in (45, 135, 225, 315):                 # repères fixes tous les 45°
        p.drawEllipse(polaire(cx, cy, rayon + 3 * k, deg), 0.9 * k, 0.9 * k)
    if e["consigne"] is not None:                   # index de cap (encoche sur la rose)
        a = e["consigne"] - e["cap"]
        p.save()
        p.translate(polaire(cx, cy, rayon, a))
        p.rotate(a)
        p.setBrush(ORANGE)
        p.drawPolygon(QPolygonF([QPointF(-3.2 * k, 0), QPointF(-3.2 * k, 2.6 * k),
                                 QPointF(-1 * k, 2.6 * k), QPointF(0, 0.8 * k),
                                 QPointF(1 * k, 2.6 * k), QPointF(3.2 * k, 2.6 * k),
                                 QPointF(3.2 * k, 0)]))
        p.restore()
    # aiguille de route, barre d'écart et points
    p.save()
    p.translate(cx, cy)
    p.rotate(e["route"] - e["cap"])
    pas = 8 * k
    for i in (-2, -1, 1, 2):
        p.setPen(QPen(BLANC, 0.6 * k))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(i * pas, 0), 1.2 * k, 1.2 * k)
    p.setPen(Qt.NoPen)
    p.setBrush(ORANGE)
    p.drawPolygon(QPolygonF([QPointF(0, -rayon + 4 * k), QPointF(-2.8 * k, -rayon + 10 * k),
                             QPointF(-0.8 * k, -rayon + 10 * k), QPointF(-0.8 * k, -rayon * 0.55),
                             QPointF(0.8 * k, -rayon * 0.55), QPointF(0.8 * k, -rayon + 10 * k),
                             QPointF(2.8 * k, -rayon + 10 * k)]))
    p.drawRect(QRectF(-0.8 * k, rayon * 0.55, 1.6 * k, rayon * 0.45 - 4 * k))
    if e["ecart"] is not None:
        x = e["ecart"] * pas
        p.drawRect(QRectF(x - 0.9 * k, -rayon * 0.5, 1.8 * k, rayon))
        if e["vers"] in (1, 2):                     # TO / FROM
            sens = -1 if e["vers"] == 1 else 1
            y = sens * rayon * 0.3
            p.setBrush(BLANC)
            p.drawPolygon(QPolygonF([QPointF(0, y + sens * 3 * k), QPointF(-2.6 * k, y - sens * 1.5 * k),
                                     QPointF(2.6 * k, y - sens * 1.5 * k)]))
    p.restore()
    # maquette
    p.setPen(QPen(BLANC, 0.9 * k, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(cx - 9 * k, cy), QPointF(cx + 9 * k, cy))
    p.drawLine(QPointF(cx, cy - 7 * k), QPointF(cx, cy + 8 * k))
    p.drawLine(QPointF(cx - 4 * k, cy + 7 * k), QPointF(cx + 4 * k, cy + 7 * k))
    # glide à droite
    gx, gpas = cx + 51 * k, 6.5 * k
    p.setPen(Qt.NoPen)
    for i in (-2, -1, 1, 2):
        p.setBrush(BLANC)
        p.drawEllipse(QPointF(gx, cy + i * gpas), 0.9 * k, 0.9 * k)
    trait(p, QPointF(gx - 2 * k, cy), QPointF(gx + 2 * k, cy), BLANC, 0.6 * k)
    if e["glide"] is not None:
        y = cy - e["glide"] * gpas
        p.setBrush(JAUNE)
        p.drawPolygon(QPolygonF([QPointF(gx - 1.5 * k, y), QPointF(gx + 2.5 * k, y - 2 * k),
                                 QPointF(gx + 2.5 * k, y + 2 * k)]))
    if e["panne"]:
        flag(p, cx - 28 * k, cy - 20 * k, "HDG", k)


def rmi(p, r, e, k):
    """RMI : compteurs DME-1 et DME-2, rose tournante, deux aiguilles (simple et double)."""
    cx, haut = r.center().x(), r.top() - 8 * k
    boitier(p, r, k)
    face = QRectF(cx - 37 * k, haut + 12 * k, 74 * k, 92 * k)
    p.setPen(Qt.NoPen)
    p.setBrush(FACE)
    p.drawRoundedRect(face, 4 * k, 4 * k)
    for x, nom, compteur in ((cx - 18 * k, "DME-1", e["dme"][0]), (cx + 18 * k, "DME-2", e["dme"][1])):
        largeur = 5.4 * k
        for i, chiffre in enumerate(compteur):
            case = QRectF(x - 2 * largeur + i * largeur, haut + 15 * k, largeur - 0.5 * k, 8 * k)
            dixieme = i == 3
            p.setPen(Qt.NoPen)
            p.setBrush(BLANC if dixieme else QColor(28, 28, 28))
            p.drawRect(case)
            texte(p, case.center().x(), case.center().y(), chiffre, 5.6 * k,
                  FACE if dixieme else BLANC, True, CHIFFRES)
        texte(p, x, haut + 27 * k, nom, 3 * k, BLANC)
    cy, rayon = haut + 64 * k, 30 * k
    rose(p, cx, cy, rayon, e["cap"], k)
    p.setBrush(BLANC)
    p.setPen(Qt.NoPen)
    p.drawPolygon(QPolygonF([QPointF(cx, cy - rayon), QPointF(cx - 1.8 * k, cy - rayon - 3 * k),
                             QPointF(cx + 1.8 * k, cy - rayon - 3 * k)]))
    a1, a2 = e["aiguilles"]
    if a2 is not None:                              # aiguille double (n° 2)
        p.save()
        p.translate(cx, cy)
        p.rotate(a2)
        p.setBrush(QColor(200, 200, 194))
        for sx in (-1, 1):
            p.drawRect(QRectF(sx * 1.6 * k - 0.6 * k, -rayon + 9 * k, 1.2 * k, 2 * rayon - 12 * k))
        p.drawPolygon(QPolygonF([QPointF(0, -rayon + 2 * k), QPointF(-3.4 * k, -rayon + 9 * k),
                                 QPointF(3.4 * k, -rayon + 9 * k)]))
        p.restore()
    if a1 is not None:                              # aiguille simple (n° 1)
        p.save()
        p.translate(cx, cy)
        p.rotate(a1)
        p.setBrush(BLANC)
        p.drawRect(QRectF(-0.6 * k, -rayon + 8 * k, 1.2 * k, 2 * rayon - 10 * k))
        p.drawPolygon(QPolygonF([QPointF(0, -rayon + 2 * k), QPointF(-2.6 * k, -rayon + 8.5 * k),
                                 QPointF(2.6 * k, -rayon + 8.5 * k)]))
        p.restore()
    p.setBrush(QColor(40, 40, 40))
    p.drawEllipse(QPointF(cx, cy), 3 * k, 3 * k)
    s1, s2 = e["sources"]
    texte(p, cx - 26 * k, haut + 100 * k, s1, 3 * k, BLANC, True)
    texte(p, cx + 26 * k, haut + 100 * k, s2, 3 * k, BLANC, True)


def radioaltimetre(p, r, e, k):
    """Radioaltimètre : hauteur (vide au-dessus du maximum), DH réglée, voyant DH."""
    p.setPen(QPen(QColor(200, 196, 180), 0.6 * k))
    p.setBrush(QColor(40, 42, 44))
    p.drawRoundedRect(r, 2 * k, 2 * k)
    fenetre_chiffres(p, QRectF(r.left() + 3 * k, r.top() + 3 * k, 26 * k, 11 * k), e["hauteur"], k)
    texte(p, r.left() + 16 * k, r.top() + 18.5 * k, "RAD ALT", 2.8 * k, BLANC)
    fenetre_chiffres(p, QRectF(r.left() + 32 * k, r.top() + 4 * k, 12 * k, 8 * k),
                     e["dh"], k, BLANC, 5 * k)
    texte(p, r.left() + 38 * k, r.top() + 18.5 * k, "DH", 2.8 * k, BLANC)
    p.setPen(Qt.NoPen)
    p.setBrush(JAUNE if e["minimum"] else QColor(70, 60, 20))
    p.drawRoundedRect(QRectF(r.right() - 6 * k, r.top() + 4 * k, 4.4 * k, 4.4 * k), 0.8 * k, 0.8 * k)


# ---------------------------------------------------------------- modèles génériques
def cadran(p, r, e, k):
    """Cadran rond décrit dans le YAML : échelles, aiguilles, inscriptions."""
    cx, cy = r.center().x(), r.center().y()
    rayon = min(r.width(), r.height()) / 2 - 3 * k
    boitier(p, r, k)
    p.setPen(Qt.NoPen)
    p.setBrush(FACE)
    p.drawEllipse(QPointF(cx, cy), rayon, rayon)
    for echelle in e["echelles"]:
        for a, longue in echelle["graduations"]:
            trait(p, polaire(cx, cy, rayon - 0.5 * k, a),
                  polaire(cx, cy, rayon - (3.4 if longue else 2) * k, a), BLANC,
                  (0.6 if longue else 0.35) * k)
        for a, t in echelle["chiffres"]:
            point = polaire(cx, cy, rayon - 6.2 * k, a)
            texte(p, point.x(), point.y(), t, 3.6 * k, BLANC, True)
    for t in e["textes"]:
        texte(p, cx + t["x"] * rayon, cy + t["y"] * rayon, t["texte"], t["taille"] * k,
              COULEURS[t["couleur"]], t["gras"])
    for a, couleur in e["aiguilles"]:
        aiguille(p, cx, cy, rayon - 3 * k, a, 1.8 * k, COULEURS[couleur])
    p.setBrush(QColor(40, 40, 40))
    p.drawEllipse(QPointF(cx, cy), 2 * k, 2 * k)


def colonnes(p, r, e, k):
    """Échelles verticales à index triangulaire (une par entrée)."""
    boitier(p, r, k)
    vitre = r.adjusted(6 * k, 4 * k, -(16 if e["titre"] else 6) * k, -10 * k)
    p.setPen(QPen(QColor(30, 30, 30), 0.6 * k))
    p.setBrush(VITRE)
    p.drawRect(vitre)
    bas, haut = vitre.bottom() - 3.5 * k, vitre.top() + 3.5 * k
    colonne = vitre.width() / max(1, len(e["colonnes"]))
    for n, (titre, valeur) in enumerate(e["colonnes"]):
        x = vitre.left() + colonne * n + colonne * 0.55
        for f, longue, chiffre in e["graduations"]:
            y = bas - (bas - haut) * f
            trait(p, QPointF(x - (3.2 if longue else 1.6) * k, y), QPointF(x, y), BLANC,
                  (0.55 if longue else 0.35) * k)
            if chiffre:
                texte(p, x - 6 * k, y, chiffre, 3.4 * k, BLANC)
        if valeur is not None:
            y = bas - (bas - haut) * valeur
            p.setPen(Qt.NoPen)
            p.setBrush(BLANC)
            p.drawPolygon(QPolygonF([QPointF(x + 1 * k, y), QPointF(x + 4.2 * k, y - 1.8 * k),
                                     QPointF(x + 4.2 * k, y + 1.8 * k)]))
        texte(p, x - 2 * k, r.bottom() - 3 * k, titre, 3.2 * k, BLANC)
    if e["titre"]:
        texte(p, r.right() - 10 * k, r.bottom() - 3 * k, e["titre"], 3.2 * k, BLANC)


# ---------------------------------------------------------------- dessin SVG
_CALQUES = {}                           # (fichier, calque, k) → (QImage, décalage en px)
MARGE_CALQUE = 1.0                      # mm autour d'un élément (épaisseur des traits)


def calque(modele, nom, k):
    """Un calque du SVG (« » : le fond) rendu une fois pour toutes à `k` px/mm : l'image
    et sa place dans le cadran. Un élément mobile n'occupe que son rectangle."""
    cle = (str(modele.chemin), id(modele.calques), nom, round(k, 3))
    if cle in _CALQUES:
        return _CALQUES[cle]
    from PySide6.QtCore import QByteArray
    from PySide6.QtSvg import QSvgRenderer
    rendu = QSvgRenderer(QByteArray(modele.calques[nom]))
    w, h = modele.taille
    zone = QRectF(0, 0, w * k, h * k)
    if nom:                                         # élément : son rectangle seulement
        b = rendu.transformForElement(nom).mapRect(rendu.boundsOnElement(nom))
        u = modele.unite * k                        # px par unité du document
        ox, oy = modele.origine_doc
        m = MARGE_CALQUE * k
        zone = QRectF((b.x() - ox) * u - m, (b.y() - oy) * u - m,
                      b.width() * u + 2 * m, b.height() * u + 2 * m)
    img = QImage(max(1, math.ceil(zone.width())), max(1, math.ceil(zone.height())),
                 QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(-zone.x(), -zone.y())
    rendu.render(p, QRectF(0, 0, w * k, h * k))
    p.end()
    if len(_CALQUES) > 300:                         # changements de taille de fenêtre
        _CALQUES.clear()
    _CALQUES[cle] = (img, zone.topLeft())
    return _CALQUES[cle]


def svg(p, r, e, k):
    """Cadran SVG : le fond, chaque élément mobile tourné ou déplacé, puis le dessus."""
    modele = e["modele"]
    p.save()
    p.translate(r.topLeft())
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    img, place = calque(modele, "", k)
    p.drawImage(place, img)
    for nom, ops in e["mobiles"]:
        img, place = calque(modele, nom, k)
        p.save()
        for op in reversed(ops):                    # le premier mouvement s'applique d'abord
            if op[0] == "rotation":
                _, angle, px, py = op
                p.translate(px * k, py * k)
                p.rotate(angle)
                p.translate(-px * k, -py * k)
            else:
                p.translate(op[1] * k, op[2] * k)
        p.drawImage(place, img)
        p.restore()
    if modele.dessus:
        img, place = calque(modele, modele.dessus, k)
        p.drawImage(place, img)
    p.restore()


DESSINS = {"horizon": horizon, "anemometre": anemometre, "hsi": hsi, "rmi": rmi,
           "radioaltimetre": radioaltimetre, "cadran": cadran, "colonnes": colonnes, "svg": svg}


def dessiner_cadran(p, modele, rect, e, k):
    """Dessine un cadran dans `rect` (pixels) : à sa taille propre (modele.taille, en mm)
    agrandie ou réduite pour tenir dans `rect`, proportions gardées, centré."""
    nw, nh = modele.taille
    s = min(rect.width() / (nw * k), rect.height() / (nh * k))
    kk = k * s
    r = QRectF(rect.center().x() - nw * kk / 2, rect.center().y() - nh * kk / 2, nw * kk, nh * kk)
    DESSINS[modele.dessin](p, r, e, kk)


def image(modele, k=8.0, connecte=True):
    """Le cadran seul aux valeurs de sa mire, sur fond de planche : QImage (catalogue,
    documentation). `k` : pixels par mm."""
    from ..logic.cadrans import Pose
    w, h = modele.taille
    marge = 3.0
    img = QImage(round((w + 2 * marge) * k), round((h + 2 * marge) * k), QImage.Format_ARGB32)
    img.fill(PANNEAU)
    pose = Pose("essai", "essai", modele, 0, 0, w, h, {})
    e = pose.etat({}, 0.0, connecte, essai=True)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    dessiner_cadran(p, modele, QRectF(marge * k, marge * k, w * k, h * k), e, k)
    p.end()
    return img


def exporter_svg(modele, chemin):
    """Le cadran aux valeurs de sa mire, enregistré en SVG à sa taille réelle (mm) : un
    point de départ pour le redessiner dans Inkscape (dessin: svg)."""
    from PySide6.QtCore import QSize
    from PySide6.QtSvg import QSvgGenerator
    from ..logic.cadrans import Pose
    k = 10.0                                        # px par mm du fichier
    w, h = modele.taille
    gen = QSvgGenerator()
    gen.setFileName(str(chemin))
    gen.setSize(QSize(round(w * k), round(h * k)))
    gen.setViewBox(QRectF(0, 0, w, h))             # 1 unité du document = 1 mm
    gen.setResolution(round(25.4 * k))             # ppp : la taille du fichier est en mm
    gen.setTitle(f"Pepit : {modele.ou}")
    pose = Pose("essai", "essai", modele, 0, 0, w, h, {})
    e = pose.etat({}, 0.0, True, essai=True)
    p = QPainter(gen)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(1 / k, 1 / k)                           # dessiné à k px/mm, rangé en mm
    dessiner_cadran(p, modele, QRectF(0, 0, w * k, h * k), e, k)
    p.end()
