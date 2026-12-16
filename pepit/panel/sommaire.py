"""Liste des instruments de la page Simulateur : un titre par groupe, puis une ligne par
instrument avec la pastille de sa carte, son nom, et en dessous, plus petit, le matériel.

Les lignes viennent de logic/sommaire.py ; ici on ne fait que les dessiner.
"""

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (QApplication, QListWidget, QListWidgetItem, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem)

from .. import langues
from ..langues import N_
from ..logic import sommaire

COULEURS = {sommaire.OK: "#2e9e44", sommaire.ATTENTE: "#e0a030", sommaire.ABSENTE: "#e05555"}
LEGENDE = {sommaire.OK: N_("carte connectée"), sommaire.ATTENTE: N_("en attente"),
           sommaire.ABSENTE: N_("non trouvée ou en erreur")}

ROLE_ID = Qt.UserRole            # instrument de la ligne (None : titre de groupe)
ROLE_DETAIL = Qt.UserRole + 1
ROLE_ETAT = Qt.UserRole + 2


class _Dessin(QStyledItemDelegate):
    MARGE = 6

    def _petite(self, font):
        f = QFont(font)
        f.setPointSizeF(font.pointSizeF() * 0.86)
        return f

    def sizeHint(self, option, index):
        h = option.fontMetrics.height()
        if index.data(ROLE_ID) is None:
            return QSize(0, h + 14)                  # titre : un peu d'air au-dessus
        return QSize(0, 2 * h + 2 * self.MARGE)

    def paint(self, p, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, p, opt.widget)   # fond, sélection
        r, fm = option.rect, option.fontMetrics
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        nom = index.data(Qt.DisplayRole) or ""
        if index.data(ROLE_ID) is None:
            f = self._petite(option.font)
            f.setBold(True)
            f.setLetterSpacing(QFont.PercentageSpacing, 110)
            p.setFont(f)
            p.setPen(option.palette.color(QPalette.PlaceholderText))
            p.drawText(r.adjusted(8, 0, -4, -3), Qt.AlignLeft | Qt.AlignBottom, nom.upper())
            p.restore()
            return
        choisi = bool(option.state & QStyle.State_Selected)
        texte = option.palette.color(QPalette.HighlightedText if choisi else QPalette.Text)
        h = fm.height()
        d = 10                                                   # pastille
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(COULEURS.get(index.data(ROLE_ETAT), "#888")))
        p.drawEllipse(QRectF(r.left() + 9, r.top() + self.MARGE + (h - d) / 2, d, d))
        x = r.left() + 28
        largeur = r.right() - x - 4
        p.setFont(option.font)
        p.setPen(texte)
        p.drawText(QRect(x, r.top() + self.MARGE, largeur, h), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(nom, Qt.ElideRight, largeur))
        petite = self._petite(option.font)
        p.setFont(petite)
        gris = QColor(texte)
        gris.setAlphaF(0.62)
        p.setPen(gris)
        detail = index.data(ROLE_DETAIL) or ""
        p.drawText(QRect(x, r.top() + self.MARGE + h, largeur, h), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(detail, Qt.ElideRight, largeur))
        p.restore()


class Sommaire(QListWidget):
    choisi = Signal(str)          # instrument choisi

    def __init__(self):
        super().__init__()
        self.setItemDelegate(_Dessin(self))
        self.setMinimumWidth(180)
        self.setUniformItemSizes(False)
        self.currentItemChanged.connect(self._choix)

    def remplir(self, lignes, choix=None):
        """Recrée la liste ; garde l'instrument `choix` s'il existe encore."""
        self.blockSignals(True)
        self.clear()
        groupe = None
        for l in lignes:
            if l.groupe != groupe:
                groupe = l.groupe
                titre = QListWidgetItem(langues.tr(groupe))
                titre.setFlags(Qt.NoItemFlags)
                titre.setData(ROLE_ID, None)
                self.addItem(titre)
            item = QListWidgetItem(l.nom)
            item.setData(ROLE_ID, l.id)
            self.addItem(item)
        self.blockSignals(False)
        self.mettre_a_jour(lignes)
        rangs = [r for r in range(self.count()) if self.item(r).data(ROLE_ID) is not None]
        if rangs:
            voulu = next((r for r in rangs if self.item(r).data(ROLE_ID) == choix), rangs[0])
            self.setCurrentRow(voulu)

    def mettre_a_jour(self, lignes):
        """Pastilles et détails (l'état des cartes a changé)."""
        par_id = {l.id: l for l in lignes}
        for r in range(self.count()):
            item = self.item(r)
            l = par_id.get(item.data(ROLE_ID))
            if l is None:
                continue
            item.setData(ROLE_DETAIL, l.detail)
            item.setData(ROLE_ETAT, l.etat)
            item.setToolTip(l.infobulle)

    def choix(self):
        item = self.currentItem()
        return item.data(ROLE_ID) if item is not None else None

    def _choix(self, item, _avant=None):
        if item is not None and item.data(ROLE_ID) is not None:
            self.choisi.emit(item.data(ROLE_ID))


def legende():
    return "<br>".join(f"<span style='color:{COULEURS[k]}'>●</span> {langues.tr(t)}"
                           for k, t in LEGENDE.items())
