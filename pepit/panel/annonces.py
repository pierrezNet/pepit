"""Dessin du panneau d'annonces (logic/annunciator_panel.py) : dans la page Simulateur en
miniature, et sur l'écran physique choisi dans son onglet (config/ecrans.yaml), comme
l'écran du CDU.

Tout est calculé en mm par la logique ; ici on ne fait que dessiner, à l'échelle de la
fenêtre, en gardant les proportions du vrai panneau. Les voyants éteints restent
visibles (face sombre, texte gravé), comme sur l'avion.
"""

import threading
from dataclasses import replace

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QGuiApplication, QImage,
                           QLinearGradient, QPainter, QPainterPath, QPolygonF)
from PySide6.QtWidgets import (QComboBox, QGridLayout, QGroupBox, QLabel,
                               QSpinBox, QVBoxLayout, QWidget)

from ..hw import screens
from ..hw.screens import content_rect
from ..langues import tr
from .cdu_display import screen_names
from .ecran_carte import PERIODE as PERIODE_CARTE, ApercuEcranCarte, pixels
from .outils import CadreApercu, case_essai, champ, deux_colonnes, en_couleur, titre as titre_element

FOND = QColor(6, 6, 6)              # entre les voyants
FACE_HAUT, FACE_BAS = QColor(26, 26, 28), QColor(18, 18, 20)   # face éteinte
GRAVURE = (38, 38, 40)              # texte d'un voyant éteint
POLICE = "Liberation Sans Narrow"
TABLETTE = "tablette"               # « sortie » d'une tablette dans config/ecrans.yaml
HAUTEUR_LIGNE = 0.36                # hauteur des capitales / hauteur de la face
BARRE = (1.9, 0.66)                 # repère : largeur (mm), hauteur relative à la face
MARGE = 0.9                         # mm entre le bord de la face et le texte ou un repère


def melange(a, b, k):
    return QColor(*(round(x + (y - x) * k) for x, y in zip(a, b)))


def _barre(p, x, y, l, h, gauche):
    """Repère d'attention : bord droit côté extérieur, arrondi côté texte (◗ ◖)."""
    path = QPainterPath()
    if gauche:
        path.moveTo(x, y)
        path.lineTo(x + l * 0.35, y)
        path.quadTo(x + l * 1.15, y + h / 2, x + l * 0.35, y + h)
        path.lineTo(x, y + h)
    else:
        path.moveTo(x + l, y)
        path.lineTo(x + l * 0.65, y)
        path.quadTo(x - l * 0.15, y + h / 2, x + l * 0.65, y + h)
        path.lineTo(x + l, y + h)
    path.closeSubpath()
    p.drawPath(path)


def _fleche(p, cx, y, h, l):
    """Flèche vers le haut : tige et pointe."""
    p.drawRect(QRectF(cx - l * 0.13, y + h * 0.35, l * 0.26, h * 0.65))
    p.drawPolygon(QPolygonF([QPointF(cx, y), QPointF(cx + l / 2, y + h * 0.4),
                             QPointF(cx - l / 2, y + h * 0.4)]))


def police_voyant(fh):
    """La police des légendes pour une face de `fh` pixels de haut : (police, métriques,
    interligne)."""
    police = QFont(POLICE)
    police.setBold(True)
    police.setPixelSize(max(4, round(fh * HAUTEUR_LIGNE / 0.72)))   # capitales ≈ 72 % du corps
    return police, QFontMetricsF(police), fh * HAUTEUR_LIGNE * 1.22


def face_voyant(p, rect, k, sombre=1.0):
    """La face d'un voyant (éteinte) ; `sombre` : ce qu'il reste de ses couleurs la nuit."""
    degrade = QLinearGradient(0, rect.top(), 0, rect.bottom())
    degrade.setColorAt(0, melange((0, 0, 0), FACE_HAUT.getRgb()[:3], sombre))
    degrade.setColorAt(1, melange((0, 0, 0), FACE_BAS.getRgb()[:3], sombre))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(degrade))
    p.drawRoundedRect(rect, 0.6 * k, 0.6 * k)


def legende(p, rect, lignes, couleur, barres, fleche, k, police):
    """La légende d'un voyant dans `rect` (la face, ou sa moitié) : repères, flèche et
    texte centré, dans la couleur `couleur` (gravée ou allumée). `police` : police_voyant."""
    fonte, fm, interligne = police
    x, y, fl, fh = rect.x(), rect.y(), rect.width(), rect.height()
    p.setFont(fonte)
    p.setPen(Qt.NoPen)
    p.setBrush(couleur)
    gauche, droite = MARGE * k, MARGE * k
    hb = fh * BARRE[1]
    if barres >= 1:
        _barre(p, x + MARGE * k, y + (fh - hb) / 2, BARRE[0] * k, hb, True)
        gauche += (BARRE[0] + 0.4) * k
    if barres == 2:
        _barre(p, x + fl - (MARGE + BARRE[0]) * k, y + (fh - hb) / 2, BARRE[0] * k, hb, False)
        droite += (BARRE[0] + 0.4) * k
    if fleche:
        lf = 2.0 * k
        _fleche(p, x + fl - droite - lf / 2, y + fh * 0.2, fh * 0.6, lf)
        droite += lf + 0.3 * k
    p.setPen(couleur)
    place = fl - gauche - droite
    haut = y + fh / 2 - interligne * (len(lignes) - 1) / 2
    for i, ligne in enumerate(lignes):
        larg = fm.horizontalAdvance(ligne)
        base = haut + i * interligne + fm.capHeight() / 2
        p.save()
        p.translate(x + gauche + place / 2, base)
        if larg > place:                     # trop long : on serre, comme la gravure
            p.scale(place / larg, 1)
        p.drawText(QPointF(-larg / 2, 0), ligne)
        p.restore()


def dessiner(p, ctrl, zone):
    """Dessine le panneau `ctrl` dans `zone` (QRectF, pixels), proportions gardées."""
    p.fillRect(zone, FOND)
    lmm, hmm = ctrl.taille
    k = min(zone.width() / lmm, zone.height() / hmm)          # pixels par mm
    ox = zone.x() + (zone.width() - lmm * k) / 2
    oy = zone.y() + (zone.height() - hmm * k) / 2
    fl, fh = ctrl.case[0] * k, ctrl.case[1] * k
    police = police_voyant(fh)
    p.setRenderHint(QPainter.Antialiasing)
    for n, (v, lumiere) in enumerate(zip(ctrl.cases, ctrl.etat())):
        x, y = ctrl.position(n)
        rect = QRectF(ox + x * k, oy + y * k, fl, fh)
        face_voyant(p, rect, k)
        if v is not None:
            legende(p, rect, v.lignes, melange(GRAVURE, v.rvb, lumiere or 0.0), v.barres,
                    v.fleche, k, police)


class Panneau(QWidget):
    """Le panneau, tourné si l'écran est posé en portrait, dans la zone que laissent les
    marges (pour tomber dans la découpe de la façade)."""

    def __init__(self, ctrl, parent=None, dessin=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self.dessin = dessin or dessiner      # la planche de bord a le sien (panel/planche.py)
        self.rotation, self.marges = 0, (0, 0, 0, 0)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def regler(self, rotation, marges):
        self.rotation, self.marges = rotation, tuple(marges)
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        peindre(p, self.ctrl, self.width(), self.height(), self.rotation, self.marges,
                self.dessin)
        p.end()


def peindre(p, ctrl, largeur, hauteur, rotation=0, marges=(0, 0, 0, 0), dessin=None):
    """Tout l'écran : fond noir, panneau dans la zone laissée par les marges, tourné."""
    p.fillRect(QRectF(0, 0, largeur, hauteur), QColor(0, 0, 0))
    x, y, w, h = content_rect(largeur, hauteur, marges)
    p.translate(x + w / 2, y + h / 2)
    p.rotate(rotation)
    if rotation in (90, 270):
        w, h = h, w
    p.translate(-w / 2, -h / 2)
    (dessin or dessiner)(p, ctrl, QRectF(0, 0, w, h))


def image_png(ctrl, largeur, hauteur, rotation=0, marges=(0, 0, 0, 0), dessin=None):
    """L'écran entier en PNG (pour la tablette)."""
    img = QImage(largeur, hauteur, QImage.Format_RGB32)
    p = QPainter(img)
    peindre(p, ctrl, largeur, hauteur, rotation, marges, dessin)
    p.end()
    tampon = QBuffer()
    tampon.open(QIODevice.WriteOnly)
    img.save(tampon, "PNG")
    return bytes(tampon.data())


class EcranAnnonces(QWidget):
    """Fenêtre sans bordure qui occupe toute la sortie vidéo de l'écran du panneau. Comme
    pour le CDU, pas de mode plein écran (image figée sur la 2e carte graphique, voir
    cdu_display.py). Fenêtre enfant de `owner` : elle disparaît avec lui."""

    def __init__(self, ctrl, owner, dessin=None):
        super().__init__(owner, Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle(f"Pepit — {ctrl.name}")
        self.setCursor(Qt.BlankCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.panneau = Panneau(ctrl, dessin=dessin)
        lay.addWidget(self.panneau)

    def place(self, output):
        """Affiche la fenêtre sur la sortie `output` ; False si elle est absente."""
        screen = next((s for s in QGuiApplication.screens() if s.name() == output), None)
        if screen is None:
            self.hide()
            return False
        self.setGeometry(screen.geometry())
        self.show()
        handle = self.windowHandle()
        if handle is not None:
            handle.setScreen(screen)
        self.setGeometry(screen.geometry())
        return True


class AnnoncesWidget(QWidget):
    """Dans la page Simulateur : le panneau en miniature, l'essai des voyants et le réglage
    de l'écran physique (sortie vidéo, rotation, cadrage), gardé dans config/ecrans.yaml."""

    DESSIN = None            # None : le panneau d'annonces ; la planche de bord a le sien

    TAILLE_TABLETTE = (800, 1280)    # px, tant que la tablette n'a pas donné la sienne

    def __init__(self, ctrl, page=None, carte=None):
        """`page` : None (écran du PC) ou une fonction qui rend la hw.page_web.PageWeb de
        la tablette (None tant que le moteur ne l'a pas ouverte). `carte` : écran d'une
        carte ESP32 ({definition, rond}) ; `page` rend alors son hw.ecran_reseau.EcranReseau."""
        super().__init__()
        self.ctrl = ctrl
        self.page = page
        self.carte = carte
        self._publie = None              # (version de l'état, taille, réglage) déjà envoyés
        self._version = 0
        if carte is None:
            self.miniature = Panneau(ctrl, dessin=self.DESSIN)
            lmm, hmm = ctrl.taille
            droite = deux_colonnes(self, CadreApercu(self.miniature, lmm / hmm))
        else:                                # les pixels envoyés à la carte
            l, h = carte["definition"]
            self.miniature = ApercuEcranCarte(page)
            droite = deux_colonnes(self, CadreApercu(self.miniature, l / h, definition=(l, h)))
        titre = titre_element(ctrl.name, ctrl.describe())
        titre.setWordWrap(True)             # la liste des cadrans d'une planche est longue
        droite.addWidget(titre)
        self.essai = case_essai(ctrl)
        droite.addWidget(self.essai)
        self.allumes = QLabel("—")
        self.allumes.setWordWrap(True)
        droite.addWidget(self.allumes)
        self._build_physical(droite)
        self._build_extra(droite)
        droite.addStretch()
        if carte is not None:
            self._minuterie = QTimer(self, interval=PERIODE_CARTE, timeout=self._envoyer)
            self._minuterie.start()
        elif page is not None:               # tablette : on publie l'image à chaque changement
            self._minuterie = QTimer(self, interval=200, timeout=self._publier)
            self._minuterie.start()

    def _build_extra(self, outer):
        """Réglages propres à un écran (la planche : sa lumière) ; rien ici."""

    def _envoyer(self):
        """Dessine l'écran de la carte à sa définition et le donne à la liaison (qui n'envoie
        que ce qui a changé). Ni carte ni vue affichée : rien à dessiner."""
        ecran = self.page()
        if ecran is None:
            return
        vus = ecran.clients()
        if vus:
            ip, (l, h) = vus[0]
            texte = en_couleur(tr("carte {ip}, écran {largeur} × {hauteur} points").format(
                ip=ip, largeur=l, hauteur=h), "etat_ok")
        else:
            texte = en_couleur(tr("en attente de la carte, qui doit appeler {adresse}").format(
                adresse=ecran.adresse()), "etat_attente")
        if texte != self.state.text():
            self.state.setText(texte)
        if not vus and not self.isVisible():
            return
        l, h = ecran.taille
        img = QImage(l, h, QImage.Format_RGB32)
        p = QPainter(img)
        peindre(p, self.ctrl, l, h, self.rotation.currentData() or 0,
                tuple(s.value() for s in self.margins), self.DESSIN)
        p.end()
        ecran.publier(pixels(img), (l, h))

    def _publier(self):
        page = self.page()
        if page is None:
            return
        taille = page.taille or self.TAILLE_TABLETTE
        reglage = (self.rotation.currentData() or 0, tuple(s.value() for s in self.margins))
        cle = (self._version, taille, reglage)
        if cle != self._publie and not getattr(self, "_rendu", False):
            # 40 à 80 ms par image : dans un fil à part, l'interface ne se fige pas quand
            # les voyants clignotent (QImage se peint hors du fil de l'interface)
            self._publie, self._rendu = cle, True

            def rendre(ctrl=self.ctrl, l=taille[0], h=taille[1], r=reglage):
                try:
                    page.publier(image_png(ctrl, l, h, *r, dessin=self.DESSIN))
                finally:
                    self._rendu = False
            threading.Thread(target=rendre, name="image tablette", daemon=True).start()
        vus = page.clients()
        if vus:
            ip, t = vus[-1]
            texte = en_couleur(tr("tablette {ip}, écran {largeur} × {hauteur} px").format(
                ip=ip, largeur=t[0], hauteur=t[1]) if t else
                tr("tablette {ip}").format(ip=ip), "etat_ok")
        else:
            texte = en_couleur(tr("en attente : ouvrir {adresse} dans le navigateur de la"
                                  " tablette").format(adresse=page.adresse()), "etat_attente")
        if texte != self.state.text():
            self.state.setText(texte)

    # ------------------------------------------------------------ écran physique
    def _build_physical(self, outer):
        self.key = self.ctrl.name
        self.setups = screens.load_screens()
        setup = self.setups.get(self.key, screens.ScreenSetup())
        self.window = EcranAnnonces(self.ctrl, self, self.DESSIN)
        box = QGroupBox(tr("Écran physique") if self.page is None else
                        tr("Tablette (réseau)") if self.carte is None else
                        tr("Carte écran (wifi)"))
        g = QGridLayout(box)
        self.output = QComboBox()
        if self.page is not None:
            self.output.addItem(tr("tablette") if self.carte is None else tr("carte écran"),
                                TABLETTE)
        else:
            self.output.addItem(tr("aucun"), "")
            for name, label in screen_names():
                self.output.addItem(label, name)
            if setup.output and self.output.findData(setup.output) < 0:
                self.output.addItem(tr("{sortie} (absent)").format(sortie=setup.output),
                                    setup.output)
            self.output.setCurrentIndex(max(0, self.output.findData(setup.output)))
            champ(g, 0, 0, tr("Sortie vidéo"), self.output, 2)
        self.rotation = QComboBox()
        for r in screens.ROTATIONS:
            self.rotation.addItem(f"{r}°", r)
        self.rotation.setCurrentIndex(max(0, self.rotation.findData(setup.rotation)))
        self.rotation.setToolTip(tr("écran posé en portrait : 90° ou 270° selon le côté de sa"
                                    " prise"))
        champ(g, 2, 0, tr("Rotation"), self.rotation)
        self.margins = []
        for k, label in enumerate((tr("Marge gauche"), tr("Marge haute"), tr("Marge droite"),
                                   tr("Marge basse"))):
            spin = QSpinBox(maximum=4000, suffix=" px", value=setup.margins[k])
            spin.setToolTip(tr("pour faire tomber le panneau dans la découpe de la façade"
                               " (marges de l'écran tel qu'il est posé, avant rotation)"))
            champ(g, 4 + 2 * (k // 2), k % 2, label, spin)
            self.margins.append(spin)
        self.state = QLabel()
        self.state.setWordWrap(True)
        g.addWidget(self.state, 8, 0, 1, 2)
        outer.addWidget(box)
        self.output.currentIndexChanged.connect(self._changed)
        self.rotation.currentIndexChanged.connect(self._changed)
        for spin in self.margins:
            spin.valueChanged.connect(self._changed)
        self._apply(save=False)

    def _changed(self, *_):
        self._apply(save=True)

    def _apply(self, save):
        output = self.output.currentData() or ""
        margins = [s.value() for s in self.margins]
        rotation = self.rotation.currentData() or 0
        self.window.panneau.regler(rotation, margins)
        if save:
            self.setups[self.key] = replace(self.setups.get(self.key, screens.ScreenSetup()),
                                            output=output, margins=margins, rotation=rotation)
            screens.save_screens(self.setups)
        if output == TABLETTE:
            self.window.hide()
            self.state.setText(tr("tablette : en attente du moteur") if self.carte is None
                               else tr("carte écran : en attente du moteur"))
        elif not output:
            self.window.hide()
            self.state.setText(en_couleur(tr("pas d'écran physique"), "texte_secondaire"))
        elif self.window.place(output):
            self.state.setText(en_couleur(tr("affiché sur {sortie}").format(sortie=output),
                                          "etat_ok"))
        else:
            self.state.setText(en_couleur(tr("sortie {sortie} absente").format(sortie=output),
                                          "etat_erreur"))

    def show_value(self, value):
        self._version += 1               # nouvelle image pour la tablette
        self.allumes.setText(str(value or "—"))
        self.miniature.update()
        self.window.panneau.update()
