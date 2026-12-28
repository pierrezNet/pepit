"""Le champ de texte de l'éditeur de profils : numéros de ligne, couleurs du YAML, fautes
soulignées, noms proposés pendant la frappe.

Ce qui est faux et ce qui peut s'écrire vient de logic/edition.py ; ici, on l'affiche. La
page qui l'entoure (fichiers du profil, enregistrement) est gui/page_profil.py.
"""

import re

from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QPainter, QStandardItem, QStandardItemModel, QSyntaxHighlighter,
                           QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtWidgets import (QCompleter, QPlainTextEdit, QStyle, QStyledItemDelegate,
                               QTextEdit, QToolTip, QWidget)

from ..logic import edition
from . import theme

INDENTATION = 2
ROLE_DETAIL, ROLE_SUITE = Qt.UserRole + 1, Qt.UserRole + 2


class CouleursYaml(QSyntaxHighlighter):
    """Clés, textes, nombres, commentaires, aux couleurs du thème."""

    REGLES = (                                   # (motif, jeton)
        (re.compile(r"(?:^\s*(?:- +)?|[{,]\s*)([^\s#\"'{}\[\],:][^:#\"'{}\[\],]*?)\s*:(?=\s|$)"),
         "accent"),
        (re.compile(r"(?<![\w./-])(-?\d+(?:\.\d+)?|true|false|null|~)(?![\w./-])"),
         "etat_attente"),
        (re.compile(r"(\"[^\"]*\"|(?<![\w])'[^']*')"), "etat_ok"),
    )

    def highlightBlock(self, texte):
        textes = [m.span() for m in re.finditer(r"\"[^\"]*\"|(?<![\w])'[^']*'", texte)]
        fin = len(texte)
        for m in re.finditer(r"(?:^|(?<=\s))#", texte):      # un « # » entre guillemets n'en est pas un
            if not any(a <= m.start() < b for a, b in textes):
                fin = m.start()
                break
        for motif, jeton in self.REGLES:
            f = self._format(jeton)
            for m in motif.finditer(texte[:fin]):
                a, b = m.span(1)
                self.setFormat(a, b - a, f)
        if fin < len(texte):
            f = self._format("texte_discret")
            f.setFontItalic(True)
            self.setFormat(fin, len(texte) - fin, f)

    @staticmethod
    def _format(jeton):
        f = QTextCharFormat()
        f.setForeground(theme.couleur(jeton))
        return f


class _Marge(QWidget):
    """Les numéros de ligne ; un point rouge devant une ligne fautive."""

    def __init__(self, champ):
        super().__init__(champ)
        self.champ = champ

    def sizeHint(self):
        return QSize(self.champ.largeur_marge(), 0)

    def paintEvent(self, event):
        self.champ.peindre_marge(event)


class _DelegueChoix(QStyledItemDelegate):
    """Une proposition : le nom, puis sa description en gris."""

    def paint(self, painter, option, index):
        painter.save()
        choisi = bool(option.state & QStyle.State_Selected)
        painter.fillRect(option.rect, theme.couleur("fond_selection" if choisi
                                                    else "fond_panneau"))
        r = option.rect.adjusted(8, 0, -8, 0)
        painter.setPen(theme.couleur("texte"))
        nom = index.data(Qt.EditRole)
        painter.drawText(r, Qt.AlignVCenter | Qt.AlignLeft, nom)
        detail = index.data(ROLE_DETAIL)
        if detail:
            r.setLeft(r.left() + painter.fontMetrics().horizontalAdvance(nom) + 16)
            painter.setPen(theme.couleur("texte_secondaire"))
            painter.drawText(r, Qt.AlignVCenter | Qt.AlignLeft,
                             painter.fontMetrics().elidedText(detail, Qt.ElideRight, r.width()))
        painter.restore()

    def sizeHint(self, option, index):
        fm = option.fontMetrics
        detail = index.data(ROLE_DETAIL) or ""
        return QSize(fm.horizontalAdvance(index.data(Qt.EditRole) + "  " + detail) + 40,
                     fm.height() + 8)


class ChampYaml(QPlainTextEdit):
    """`contexte()` rend le logic.edition.Contexte du moment."""

    texte_change = Signal()                      # le texte (pas sa mise en couleur)

    def __init__(self, contexte=None, parent=None):
        super().__init__(parent)
        self.contexte = contexte or (lambda: None)
        self.setProperty("role", "editeur")
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self._problemes = []
        self.marge = _Marge(self)
        self.blockCountChanged.connect(self._regler_marge)
        self.updateRequest.connect(self._defiler_marge)
        self.cursorPositionChanged.connect(self._souligner)
        self._modele = QStandardItemModel(self)
        self.liste = QCompleter(self._modele, self)
        self.liste.setWidget(self)
        self.liste.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self.liste.setMaxVisibleItems(10)
        self.liste.popup().setItemDelegate(_DelegueChoix(self.liste.popup()))
        self.liste.popup().setFont(theme.police("mono", mono=True))
        self.liste.activated[str].connect(self._ecrire_choix)
        self._debut = 0                          # colonne du mot que la proposition remplace
        self._demande = QTimer(self, singleShot=True, interval=60, timeout=self.proposer)
        self._regler_marge()

    # ------------------------------------------------------------ document
    def montrer(self, document):
        """Affiche ce QTextDocument (un par fichier : chacun garde son annulation)."""
        self.liste.popup().hide()
        self.setDocument(document)
        self._problemes = []
        self._regler_marge()
        self._souligner()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.StyleChange, QEvent.FontChange):
            self._regler_marge()

    # ------------------------------------------------------------ marge
    def largeur_marge(self):
        chiffres = max(3, len(str(self.blockCount())))
        return 22 + self.fontMetrics().horizontalAdvance("9") * chiffres

    def _regler_marge(self, *_):
        self.setViewportMargins(self.largeur_marge(), 0, 0, 0)
        self._placer_marge()

    def _placer_marge(self):
        r = self.contentsRect()
        self.marge.setGeometry(QRect(r.left(), r.top(), self.largeur_marge(), r.height()))
        self.marge.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._placer_marge()

    def _defiler_marge(self, rect, dy):
        if dy:
            self.marge.scroll(0, dy)
        else:
            self.marge.update(0, rect.y(), self.marge.width(), rect.height())

    def peindre_marge(self, event):
        p = QPainter(self.marge)
        p.fillRect(event.rect(), theme.couleur("fond_panneau"))
        p.setFont(self.font())
        couleurs = {}                            # ligne → sa couleur, la faute avant l'avertissement
        for x in self._problemes:
            if x.grave or x.ligne not in couleurs:
                couleurs[x.ligne] = "etat_erreur" if x.grave else "etat_attente"
        courante = self.textCursor().blockNumber()
        bloc = self.firstVisibleBlock()
        haut = self.blockBoundingGeometry(bloc).translated(self.contentOffset()).top()
        while bloc.isValid() and haut <= event.rect().bottom():
            h = self.blockBoundingRect(bloc).height()
            n = bloc.blockNumber()
            if bloc.isVisible() and haut + h >= event.rect().top():
                if n in couleurs:
                    p.setRenderHint(QPainter.Antialiasing)
                    p.setPen(Qt.NoPen)
                    p.setBrush(theme.couleur(couleurs[n]))
                    p.drawEllipse(5, round(haut + h / 2) - 3, 6, 6)
                p.setPen(theme.couleur(couleurs.get(
                    n, "texte" if n == courante else "texte_discret")))
                p.drawText(0, round(haut), self.marge.width() - 6, round(h),
                           Qt.AlignRight | Qt.AlignVCenter, str(n + 1))
            haut += h
            bloc = bloc.next()

    # ------------------------------------------------------------ fautes
    def regler_problemes(self, problemes):
        self._problemes = list(problemes)
        self._souligner()
        self.marge.update()

    def problemes(self):
        return list(self._problemes)

    def _souligner(self):
        out = []
        ligne = QTextEdit.ExtraSelection()       # la ligne du curseur
        ligne.format.setBackground(theme.couleur("fond_survol"))
        ligne.format.setProperty(QTextFormat.FullWidthSelection, True)
        ligne.cursor = self.textCursor()
        ligne.cursor.clearSelection()
        out.append(ligne)
        for x in self._problemes:
            s = QTextEdit.ExtraSelection()
            s.format.setUnderlineStyle(QTextCharFormat.WaveUnderline)
            s.format.setUnderlineColor(theme.couleur("etat_erreur" if x.grave else "etat_attente"))
            s.format.setBackground(theme.couleur("diff_retrait_fond" if x.grave else
                                                 "attention_fond"))
            s.cursor = self._curseur(x)
            out.append(s)
        self.setExtraSelections(out)
        self.marge.update()

    def _curseur(self, x):
        """La sélection d'un problème (longueur 0 : du début du texte à la fin de la ligne)."""
        bloc = self.document().findBlockByNumber(min(x.ligne, self.blockCount() - 1))
        texte = bloc.text()
        a = min(x.colonne, len(texte))
        b = min(a + x.longueur, len(texte)) if x.longueur else len(texte)
        if a == b:
            a = len(texte) - len(texte.lstrip())
        c = QTextCursor(bloc)
        c.setPosition(bloc.position() + a)
        c.setPosition(bloc.position() + b, QTextCursor.KeepAnchor)
        return c

    def aller(self, ligne, colonne=0):
        bloc = self.document().findBlockByNumber(min(ligne, self.blockCount() - 1))
        c = QTextCursor(bloc)
        c.setPosition(bloc.position() + min(colonne, len(bloc.text())))
        self.setTextCursor(c)
        self.centerCursor()

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip:
            c = self.cursorForPosition(event.pos())
            messages = [x.message for x in self._problemes if x.ligne == c.blockNumber()]
            if messages:
                QToolTip.showText(event.globalPos(), "\n".join(messages), self)
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    # ------------------------------------------------------------ proposer
    def proposer(self):
        """Les noms possibles à l'endroit du curseur, dans une liste sous le mot."""
        c = self.textCursor()
        if self.isReadOnly() or c.hasSelection():
            return
        self._debut, choix = edition.completer(self.toPlainText(), c.blockNumber(),
                                               c.positionInBlock(), self.contexte())
        mot = c.block().text()[self._debut:c.positionInBlock()]
        if not choix or any(x.texte == mot for x in choix):        # déjà écrit en entier
            self.liste.popup().hide()
            return
        self._modele.clear()
        for x in choix:
            item = QStandardItem(x.texte)
            item.setData(x.detail, ROLE_DETAIL)
            item.setData(x.suite, ROLE_SUITE)
            self._modele.appendRow(item)
        self.liste.setCompletionPrefix("")
        r = self.cursorRect()
        r.translate(self.largeur_marge(), 0)
        r.setWidth(min(620, max(260, self.liste.popup().sizeHintForColumn(0) + 24)))
        self.liste.complete(r)
        self.liste.popup().setCurrentIndex(self.liste.completionModel().index(0, 0))

    def _ecrire_choix(self, texte):
        suite = next((self._modele.item(i).data(ROLE_SUITE)
                      for i in range(self._modele.rowCount())
                      if self._modele.item(i).text() == texte), "") or ""
        c = self.textCursor()
        bloc = c.block()
        reste = bloc.text()[c.positionInBlock():]
        fin = c.positionInBlock() + len(re.match(r"[\w./-]*", reste)[0])      # le mot entier
        if reste[fin - c.positionInBlock():].lstrip().startswith(":"):
            suite = ""                           # la clé avait déjà ses deux-points
        c.beginEditBlock()
        c.setPosition(bloc.position() + self._debut)
        c.setPosition(bloc.position() + fin, QTextCursor.KeepAnchor)
        c.insertText(texte + suite)
        c.endEditBlock()
        self.setTextCursor(c)
        if suite:                                # la clé écrite : ses valeurs possibles
            self._demande.start()

    # ------------------------------------------------------------ clavier
    def keyPressEvent(self, event):
        touche, ctrl = event.key(), bool(event.modifiers() & Qt.ControlModifier)
        if self.liste.popup().isVisible() and touche in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab,
                                                         Qt.Key_Escape, Qt.Key_Backtab):
            if touche == Qt.Key_Tab:             # Tab choisit, comme Entrée
                index = self.liste.popup().currentIndex()
                self.liste.popup().hide()
                if index.isValid():
                    self._ecrire_choix(index.data(Qt.EditRole))
                return
            event.ignore()                       # QCompleter s'en charge
            return
        if ctrl and touche == Qt.Key_Space:
            self.proposer()
            return
        if ctrl and touche in (Qt.Key_Slash, Qt.Key_Colon, Qt.Key_NumberSign):
            self._commenter()
            return
        if touche == Qt.Key_Tab and not ctrl:
            self._indenter(1)
            return
        if touche == Qt.Key_Backtab:
            self._indenter(-1)
            return
        if touche in (Qt.Key_Return, Qt.Key_Enter) and not ctrl:
            self._a_la_ligne()
            return
        super().keyPressEvent(event)
        frappe = event.text()
        if frappe and (frappe.isprintable() or touche == Qt.Key_Backspace) and not ctrl:
            c = self.textCursor()
            if c.block().text()[:c.positionInBlock()].strip():
                self._demande.start()
            else:
                self.liste.popup().hide()

    def _a_la_ligne(self):
        """Même indentation que la ligne quittée ; un cran de plus après « cle: »."""
        c = self.textCursor()
        avant = c.block().text()[:c.positionInBlock()]
        marge = len(avant) - len(avant.lstrip())
        if re.search(r":\s*(#.*)?$", avant) and not avant.lstrip().startswith("#"):
            marge += INDENTATION
        c.insertText("\n" + " " * marge)
        self.setTextCursor(c)

    def _lignes_choisies(self):
        c = self.textCursor()
        doc = self.document()
        a, b = doc.findBlock(c.selectionStart()), doc.findBlock(c.selectionEnd())
        if b.position() == c.selectionEnd() and b != a:      # sélection finie en début de ligne
            b = b.previous()
        return [doc.findBlockByNumber(n) for n in range(a.blockNumber(), b.blockNumber() + 1)]

    def _indenter(self, sens):
        c = self.textCursor()
        if sens > 0 and not c.hasSelection():
            c.insertText(" " * (INDENTATION - c.positionInBlock() % INDENTATION))
            return
        c.beginEditBlock()
        for bloc in self._lignes_choisies():
            t = QTextCursor(bloc)
            if sens > 0:
                if bloc.text().strip():
                    t.insertText(" " * INDENTATION)
            else:
                n = min(INDENTATION, len(bloc.text()) - len(bloc.text().lstrip(" ")))
                t.setPosition(bloc.position() + n, QTextCursor.KeepAnchor)
                t.removeSelectedText()
        c.endEditBlock()

    def _commenter(self):
        """Met les lignes choisies en commentaire, ou les en sort si elles y sont toutes."""
        blocs = [b for b in self._lignes_choisies() if b.text().strip()]
        if not blocs:
            return
        sortir = all(b.text().lstrip().startswith("#") for b in blocs)
        marge = min(len(b.text()) - len(b.text().lstrip()) for b in blocs)
        c = self.textCursor()
        c.beginEditBlock()
        for bloc in blocs:
            t = QTextCursor(bloc)
            if sortir:
                m = re.match(r"\s*(# ?)", bloc.text())
                t.setPosition(bloc.position() + m.start(1))
                t.setPosition(bloc.position() + m.end(1), QTextCursor.KeepAnchor)
                t.removeSelectedText()
            else:
                t.setPosition(bloc.position() + marge)
                t.insertText("# ")
        c.endEditBlock()
