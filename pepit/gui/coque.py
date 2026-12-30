"""La coque de la fenêtre de Pepit (0.9, direction A) : ce qui entoure les trois pages.

    ┌──────┬─────────────────────────────────────────────────────────┐
    │ Rail │ BarreHaute : profil · X-Plane · Cartes …  Relire  Lancer ⋯│
    │ 80px ├─────────────────────────────────────────────┬───────────┤
    │      │ (bandeaux : nouvelle version, erreurs)      │           │
    │ Simu │ pages (QStackedWidget)                      │ Assistant │
    │ Cart │                                             │ 340 / 40  │
    │ Péri ├─────────────────────────────────────────────┴───────────┤
    │      │ (journal déplié) — Pied : ▸ Journal (n) …     ● légende  │
    └──────┴─────────────────────────────────────────────────────────┘

La coque ne sait rien du cockpit : app/main.py y range les pages et branche la barre du
haut sur la page Simulateur. Le panneau de l'assistant se replie en un onglet de 40 px, ou
disparaît entièrement (réglage « assistant/actif ») sans laisser de trou.
"""

import html
import re

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPainter
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QSizePolicy, QSplitter,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import langues
from ..langues import N_, tr
from ..logic import assistant
from . import briques, jetons, theme

ESP = jetons.ESPACES
CLE_ACTIF, CLE_OUVERT, CLE_LARGEUR = "assistant/actif", "assistant/ouvert", "assistant/largeur"
LARGEUR_MIN, LARGEUR_MAX = 280, 560


def _peint(widget, nom):
    """Un QWidget simple ne peint pas le fond que lui donne la feuille de style sans ça."""
    widget.setObjectName(nom)
    widget.setAttribute(Qt.WA_StyledBackground, True)
    return widget


def _icone_rail(page):
    icone = QIcon()
    icone.addFile(theme.chemin_icone(f"rail_{page}"), QSize(), QIcon.Normal, QIcon.Off)
    icone.addFile(theme.chemin_icone(f"rail_{page}_actif"), QSize(), QIcon.Normal, QIcon.On)
    return icone


# ---------------------------------------------------------------- rail
class Rail(QWidget):
    """Les pages, en colonne à gauche : icône au-dessus du nom, une seule cochée."""

    choisi = Signal(str)

    def __init__(self, pages, parent=None):
        """`pages` : {nom: libellé N_()}, dans l'ordre d'affichage."""
        super().__init__(parent)
        _peint(self, "rail")
        self.setFixedWidth(ESP["rail"])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(2)
        self.groupe = QButtonGroup(self)
        self.groupe.setExclusive(True)
        self.boutons = {}
        for i, (nom, libelle) in enumerate(pages.items(), 1):
            b = QToolButton()
            b.setProperty("role", "rail")
            b.setText(langues.tr(libelle))
            b.setToolTip(tr("{page} (Ctrl+{n})").format(page=langues.tr(libelle), n=i))
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(22, 22))
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.clicked.connect(lambda _=False, n=nom: self.choisi.emit(n))
            self.groupe.addButton(b)
            self.boutons[nom] = b
            lay.addWidget(b)
        lay.addStretch()
        self._icones()

    def cocher(self, nom):
        self.boutons[nom].setChecked(True)

    def coche(self):
        return next((n for n, b in self.boutons.items() if b.isChecked()), None)

    def _icones(self):
        for nom, b in self.boutons.items():
            b.setIcon(_icone_rail(nom))

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self._icones()                          # couleurs du nouveau thème
        super().changeEvent(event)


# ---------------------------------------------------------------- barre du haut
class BarreHaute(QWidget):
    """Identique sur les trois pages : profil, état d'X-Plane et des cartes, « Relire le
    profil », « Lancer X-Plane », menu ⋯. Les boutons sont branchés par app/main.py."""

    def __init__(self, parent=None):
        super().__init__(parent)
        _peint(self, "barre_haute")
        self.setFixedHeight(ESP["barre_haute"])
        lay = QHBoxLayout(self)
        lay.setContentsMargins(ESP["marge_panneau"], 0, 12, 0)
        lay.setSpacing(16)
        self.profil = QToolButton()
        self.profil.setProperty("role", "profil")
        self.profil.setPopupMode(QToolButton.InstantPopup)
        self.profil.setToolTip(tr("Dossier de config/avions/ : cartes, instruments et"
                                  " liaison de cet avion"))
        self.xplane = briques.PuceEtat("X-Plane", "attente", tr("en attente"))
        self.cartes = briques.PuceEtat(tr("Cartes"), "attente", "—")
        self.relire = QPushButton(tr("Relire le profil"))
        self.relire.setProperty("role", "discret")
        self.lancer = QPushButton(tr("Lancer X-Plane"))
        self.lancer.setProperty("role", "principal")
        self.plus = QToolButton()
        self.plus.setProperty("role", "plus")
        self.plus.setText("⋯")
        self.plus.setToolTip(tr("Mises à jour, thème, langue, diagnostic, assistant, quitter"))
        self.plus.setPopupMode(QToolButton.InstantPopup)
        lay.addWidget(self.profil)
        lay.addWidget(self.xplane)
        lay.addWidget(self.cartes)
        lay.addStretch()
        lay.addWidget(self.relire)
        lay.addWidget(self.lancer)
        lay.addWidget(self.plus)

    def regler_profil(self, texte):
        self.profil.setText(tr("Profil  {profil}").format(profil=texte))


# ---------------------------------------------------------------- pied
class Pied(QWidget):
    """« ▸ Journal (n) » à gauche, la légende unique des pastilles à droite."""

    journal_bascule = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        _peint(self, "pied")
        self.setFixedHeight(ESP["pied"])
        lay = QHBoxLayout(self)
        lay.setContentsMargins(ESP["marge_panneau"], 0, ESP["marge_panneau"], 0)
        self.journal = QToolButton()
        self.journal.setProperty("role", "repli")
        self.journal.setCheckable(True)
        self.journal.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.journal.setToolTip(tr("Ce que fait la logique du cockpit : cartes, X-Plane,"
                                   " commandes reçues et envoyées"))
        self.journal.toggled.connect(self.journal_bascule)
        self.legende = briques.LegendeEtats()
        lay.addWidget(self.journal)
        lay.addStretch()
        lay.addWidget(self.legende)
        self.regler_journal(False, 0)

    def regler_journal(self, ouvert, nouveaux):
        self.journal.blockSignals(True)
        self.journal.setChecked(ouvert)
        self.journal.blockSignals(False)
        self.journal.setArrowType(Qt.DownArrow if ouvert else Qt.RightArrow)
        self.journal.setText(tr("Journal ({n})").format(n=nouveaux) if nouveaux
                             else tr("Journal"))


# ---------------------------------------------------------------- assistant
def _etincelle(taille=16):
    return QIcon(theme.chemin_icone("etincelle")).pixmap(taille, taille)


class OngletVertical(QWidget):
    """L'assistant replié : 40 px de haut en bas, l'étincelle puis « Assistant » tourné."""

    clique = Signal()

    def __init__(self, texte, parent=None):
        super().__init__(parent)
        _peint(self, "assistant_replie")
        self.texte = texte
        self.setFixedWidth(ESP["assistant_replie"])
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(tr("Ouvrir l'assistant"))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clique.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.clique.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)                   # fond et filet de la feuille de style
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x = (self.width() - 16) // 2
        p.drawPixmap(x, 14, _etincelle())
        p.setFont(theme.police("secondaire"))
        p.setPen(theme.couleur("accent" if self.hasFocus() else "texte_secondaire"))
        p.translate(self.width() / 2 - p.fontMetrics().height() / 2 + 1, 40)
        p.rotate(90)
        p.drawText(QRectF(0, -p.fontMetrics().height(), 200, p.fontMetrics().height()),
                   Qt.AlignLeft | Qt.AlignVCenter, self.texte)


def _texte_riche(morceaux):
    """Les morceaux d'un message (logic/assistant) en texte riche : les repères en liens
    encadrés, aux couleurs du thème en cours."""
    fond, encre = theme.couleur("fond_selection").name(), theme.couleur("accent").name()
    out = []
    for m in morceaux:
        if isinstance(m, assistant.Repere):
            out.append(f'<a href="{html.escape(m.cible, quote=True)}" style="color:{encre};'
                       f' text-decoration:none"><span style="background-color:{fond}">'
                       f'&nbsp;{html.escape(m.texte)}&nbsp;</span></a>')
        else:
            out.append(_mise_en_forme(m))
    return "".join(out)


def _mise_en_forme(texte):
    """Le peu de Markdown d'une réponse : `code`, **gras**, blocs de code, à la ligne."""
    out = []
    for i, bloc in enumerate(re.split(r"```[^\n`]*\n?", texte)):
        t = html.escape(bloc)
        if i % 2:
            t = t.rstrip("\n").replace(" ", "&nbsp;").replace("\n", "<br>")
            out.append(f"<code>{t}</code>")
            continue
        t = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", t)
        t = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", t)
        out.append(t.replace("\n", "<br>"))
    return "".join(out)


class BulleMessage(QWidget):
    """Un message du fil : la question à droite dans une bulle, la réponse à gauche. Un
    repère cliqué émet `repere(cible)`."""

    repere = Signal(str)

    def __init__(self, message, parent=None):
        super().__init__(parent)
        self.message = message
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.RichText)
        self.label.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.TextSelectableByMouse)
        self.label.linkActivated.connect(self.repere)
        if message.reperes():
            self.label.setToolTip(tr("Cliquez un mot encadré : la page le montre."))
        if message.qui == assistant.UTILISATEUR:
            bulle = QFrame()
            bulle.setObjectName("bulle_utilisateur")
            b = QHBoxLayout(bulle)
            b.setContentsMargins(10, 6, 10, 6)
            b.addWidget(self.label)
            lay.addStretch(1)
            lay.addWidget(bulle, 6)
        else:
            lay.addWidget(self.label)
        self._ecrire()

    def _ecrire(self):
        self.label.setText(_texte_riche(self.message.morceaux))

    def completer(self, suite):
        """La suite d'une réponse qui arrive au fil de l'eau."""
        self.message = assistant.Message(self.message.qui, (self.message.texte() + suite,))
        self._ecrire()

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self._ecrire()                          # couleurs des repères : le nouveau thème
        super().changeEvent(event)


class CarteProposition(QFrame):
    """Une proposition : ce qui sera écrit (VueDiff), « Refuser » et « Appliquer ». Rien
    n'est écrit sans « Appliquer » ; `appliquee(proposition)` ensuite."""

    appliquee = Signal(object)

    def __init__(self, proposition, parent=None):
        super().__init__(parent)
        self.proposition = proposition
        self.setObjectName("proposition")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.vue = briques.VueDiff()
        self.vue.montrer(proposition.lignes(), tr("Modifier"), proposition.nom())
        lay.addWidget(self.vue)
        bas = QHBoxLayout()
        bas.setContentsMargins(10, 8, 10, 10)
        bas.setSpacing(8)
        self.etat = QLabel()
        self.etat.setWordWrap(True)
        bas.addWidget(self.etat, 1)
        self.refuser = QPushButton(tr("Refuser"))
        self.appliquer = QPushButton(tr("Appliquer"))
        self.appliquer.setProperty("role", "principal")
        self.refuser.clicked.connect(self._refuser)
        self.appliquer.clicked.connect(self._appliquer)
        bas.addWidget(self.refuser)
        bas.addWidget(self.appliquer)
        lay.addLayout(bas)

    def _fin(self, texte, role):
        self.refuser.hide()
        self.appliquer.hide()
        self.etat.setText(texte)
        self.etat.setProperty("role", role)
        theme.polir(self.etat)

    def _refuser(self):
        self.proposition.refuser()
        self.montrer_refus()

    def montrer_refus(self):
        self._fin(tr("Refusée : rien n'est écrit."), "discret")

    def _appliquer(self):
        try:
            self.proposition.appliquer()
        except assistant.PropositionPerimee as e:
            self._fin(str(e), "alerte")
            return
        except OSError as e:
            self.etat.setText(tr("Impossible d'écrire : {erreur}").format(erreur=e))
            self.etat.setProperty("role", "alerte")
            theme.polir(self.etat)
            return
        self._fin(tr("Appliquée : {fichier} est modifié.").format(
            fichier=self.proposition.nom()), "ok")
        self.appliquee.emit(self.proposition)


class CarteSuggestion(QWidget):
    """Des choix suggérés (assistant d'assignation) : « Choisir » émet `choisi(Choix)`,
    « Ignorer » retire la carte."""

    choisi = Signal(object)

    def __init__(self, suggestion, parent=None):
        super().__init__(parent)
        self.suggestion = suggestion
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.boutons = []
        for c in suggestion.choix:
            cadre = QFrame()
            cadre.setObjectName("choix")
            v = QVBoxLayout(cadre)
            v.setContentsMargins(10, 8, 10, 8)
            v.setSpacing(2)
            nom = QLabel(c.nom)
            nom.setProperty("role", "mono")
            nom.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.addWidget(nom)
            if c.detail:
                v.addWidget(_label(c.detail, "secondaire"))
            lay.addWidget(cadre)
        bas = QHBoxLayout()
        bas.setSpacing(8)
        bas.addStretch()
        self.ignorer = QPushButton(tr("Ignorer"))
        self.ignorer.clicked.connect(self._ignorer)
        bas.addWidget(self.ignorer)
        # un seul choix : « Choisir » ; plusieurs : un bouton par choix
        for c in suggestion.choix:
            b = QPushButton(tr("Choisir") if len(suggestion.choix) == 1
                            else tr("Choisir {nom}").format(nom=c.nom))
            b.setProperty("role", "principal")
            b.clicked.connect(lambda _=False, c=c: self.choisi.emit(c))
            bas.addWidget(b)
            self.boutons.append(b)
        lay.addLayout(bas)

    def _ignorer(self):
        self.suggestion.ignoree = True
        self.hide()


def _label(texte, role):
    lab = QLabel(texte)
    lab.setProperty("role", role)
    lab.setWordWrap(True)
    return lab


class PanneauAssistant(QWidget):
    """Le panneau ouvert : en-tête, fil des messages, champ de question.

    Sans fournisseur (logic/assistant.Fournisseur), il dit comment en avoir un, sans champ de
    question ; `brancher()` lui en donne un. Un fournisseur différé (Claude) répond au fil de
    l'eau, d'un autre fil : `_recu` ramène ce qu'il dit dans celui de la fenêtre. Les
    propositions ne modifient jamais un fichier sans « Appliquer »."""

    replier = Signal()
    repere = Signal(str)                    # un mot encadré cliqué : la page le surligne
    appliquee = Signal(object)              # une proposition écrite (logic/assistant)
    choisi = Signal(object)                 # un choix d'une suggestion
    reglages = Signal()                     # « Régler l'assistant… »
    _recu = Signal(int, str, object)        # n° de l'échange, quoi, valeur

    def __init__(self, parent=None):
        super().__init__(parent)
        _peint(self, "assistant")
        self.fournisseur = None
        self._numero = 0                    # l'échange en cours : le reste est ignoré
        self._occupe = False
        self._bulle = None                  # la réponse qui arrive
        self._attend = None                 # la carte qui attend une décision
        self._recu.connect(self._recevoir)
        self._contexte = assistant.Contexte
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        tete = _peint(QWidget(), "assistant_tete")
        tete.setFixedHeight(ESP["barre_page"])
        t = QHBoxLayout(tete)
        t.setContentsMargins(14, 0, 8, 0)
        t.setSpacing(8)
        self.icone = QLabel()
        self.icone.setPixmap(_etincelle())
        titre = QLabel(tr("Assistant"))
        titre.setProperty("role", "section")
        self.option = QLabel(tr("optionnel"))
        self.option.setProperty("role", "discret")
        self.bouton_replier = QToolButton()
        self.bouton_replier.setText(tr("Replier"))
        self.bouton_replier.clicked.connect(self.replier)
        t.addWidget(self.icone)
        t.addWidget(titre)
        t.addWidget(self.option)
        t.addStretch()
        t.addWidget(self.bouton_replier)
        lay.addWidget(tete)

        self.messages = QScrollArea()
        self.messages.setObjectName("assistant_messages")
        self.messages.setWidgetResizable(True)
        self.messages.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        fil = _peint(QWidget(), "assistant_fil")
        self.fil = QVBoxLayout(fil)
        self.fil.setContentsMargins(14, 14, 14, 14)
        self.fil.setSpacing(12)
        self.accueil = QLabel(tr("L'assistant répond à vos questions sur le cockpit et propose"
                                 " des changements du profil. Rien n'est écrit sans"
                                 " « Appliquer »."))
        self.accueil.setWordWrap(True)
        self.accueil.setProperty("role", "secondaire")
        self.regler = QPushButton(tr("Régler l'assistant…"))
        self.regler.setProperty("role", "principal")
        self.regler.clicked.connect(self.reglages)
        self.sans = QLabel(tr("Facultatif : il se sert de Claude avec votre propre clé d'API, et"
                              " Anthropic vous facture ce que vous utilisez. Pour retirer ce"
                              " panneau : menu ⋯, « Assistant »."))
        self.sans.setWordWrap(True)
        self.sans.setProperty("role", "discret")
        self.deja = QLabel()                 # le serveur MCP (pepit/serveur_mcp.py)
        self.deja.setTextFormat(Qt.RichText)
        self.deja.setText(tr("Vous avez déjà une IA sur ce PC ? Elle peut se servir de"
                             " Pepit : {lien}.").format(lien='<a href="{}">{}</a>'.format(
                                 tr("https://pierreznet.github.io/pepit/utilisation/ia/"),
                                 tr("Brancher une IA"))))
        self.deja.setOpenExternalLinks(True)
        self.deja.setWordWrap(True)
        self.fil.addWidget(self.accueil)
        self.fil.addWidget(self.regler)
        self.fil.addWidget(self.sans)
        self.fil.addWidget(self.deja)
        self.fil.addStretch()
        self.messages.setWidget(fil)
        self.messages.verticalScrollBar().rangeChanged.connect(
            lambda _min, fin: self.messages.verticalScrollBar().setValue(fin))   # le plus récent
        lay.addWidget(self.messages, 1)

        self.bas = bas = _peint(QWidget(), "assistant_bas")
        v = QVBoxLayout(bas)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(6)
        self.etat = _label("", "secondaire")          # ce qu'il est en train de faire
        self.etat.hide()
        v.addWidget(self.etat)
        b = QHBoxLayout()
        b.setSpacing(8)
        v.addLayout(b)
        self.compte = _label("", "discret")           # dépense, nouvelle conversation, réglages
        self.compte.setTextFormat(Qt.RichText)
        self.compte.linkActivated.connect(self._lien)
        v.addWidget(self.compte)
        self.question = QLineEdit()
        self.envoyer = QPushButton(tr("Envoyer"))
        self.envoyer.setProperty("role", "principal")
        self.question.returnPressed.connect(self._envoyer)
        self.envoyer.clicked.connect(self._bouton)
        b.addWidget(self.question, 1)
        b.addWidget(self.envoyer)
        lay.addWidget(bas)
        self.brancher(None)

    # ------------------------------------------------------------ fournisseur
    def brancher(self, fournisseur, contexte=None):
        """`fournisseur` : logic/assistant.Fournisseur, ou None (pas encore réglé) ;
        `contexte()` : logic/assistant.Contexte de l'endroit où l'on est."""
        self.arreter()
        self.fournisseur = fournisseur
        if contexte is not None:
            self._contexte = contexte
        self.vider()
        self.bas.setVisible(fournisseur is not None)
        for w in (self.accueil, self.regler, self.sans, self.deja):
            w.setVisible(fournisseur is None)
        self.compte.setVisible(fournisseur is not None and fournisseur.DIFFERE)
        self._compter(0.0)
        self.option.setText(tr("optionnel") if fournisseur is None or not fournisseur.nom
                            else langues.tr(fournisseur.nom))
        if fournisseur is not None:
            self.ajouter(fournisseur.accueil(self._contexte()))

    def elements(self):
        """Ce que montre le fil (bulles et cartes), dans l'ordre."""
        return [self.fil.itemAt(i).widget() for i in range(self.fil.count())
                if isinstance(self.fil.itemAt(i).widget(),
                              (BulleMessage, CarteProposition, CarteSuggestion))]

    def vider(self):
        for w in self.elements():
            self.fil.removeWidget(w)
            w.deleteLater()

    def ajouter(self, elements):
        """Ajoute au fil des messages, propositions et suggestions (logic/assistant)."""
        for e in elements:
            if isinstance(e, assistant.Message):
                w = BulleMessage(e)
                w.repere.connect(self.repere)
            elif isinstance(e, assistant.Proposition):
                w = CarteProposition(e)
                w.appliquee.connect(self.appliquee)
            elif isinstance(e, assistant.Suggestion):
                w = CarteSuggestion(e)
                w.choisi.connect(self.choisi)
            else:
                continue
            self.fil.insertWidget(self.fil.count() - 1, w)     # avant le ressort du bas

    def _envoyer(self):
        question = self.question.text().strip()
        if not question or self.fournisseur is None or (self._occupe and self._attend is None):
            return
        self.question.clear()
        carte, self._attend = self._attend, None
        if carte is not None and self.fournisseur.remarquer(question):
            carte.montrer_refus()                     # une remarque au lieu d'« Appliquer »
            self.ajouter([assistant.Message(assistant.UTILISATEUR, (question,))])
            self._occuper(True)
            return
        self.ajouter([assistant.Message(assistant.UTILISATEUR, (question,))])
        if not self.fournisseur.DIFFERE:
            self.ajouter(self.fournisseur.repondre(question, self._contexte()))
            return
        self._numero += 1
        self._bulle = None
        self._occuper(True)
        self.fournisseur.demander(question, self._contexte(), self._depuis_le_fil(self._numero))

    # ------------------------------------------------------------ réponse au fil de l'eau
    def _depuis_le_fil(self, numero):
        def dire(quoi, valeur=None):
            try:
                self._recu.emit(numero, quoi, valeur)
            except RuntimeError:                      # le panneau n'existe plus
                pass
        return dire

    def _recevoir(self, numero, quoi, valeur):
        if numero != self._numero or not self._occupe:
            return
        if quoi == assistant.TEXTE:
            if self._bulle is None:
                if not valeur.strip():
                    return
                self._bulle = BulleMessage(assistant.Message(assistant.ASSISTANT, ("",)))
                self.fil.insertWidget(self.fil.count() - 1, self._bulle)
            self._bulle.completer(valeur)
        elif quoi == assistant.COUPURE:
            self._bulle = None
        elif quoi == assistant.ETAT:
            self.etat.setText(valeur)
        elif quoi == assistant.COUT:
            self._compter(valeur)
        elif quoi == assistant.PROPOSITION:
            self.ajouter([valeur])
            self._attend = carte = self.elements()[-1]
            for b in (carte.appliquer, carte.refuser):
                b.clicked.connect(lambda _=False, c=carte: self._decidee(c))
            self._occuper(True)
        elif quoi == assistant.FIN:
            self._occuper(False)
            if valeur:
                self.ajouter([assistant.Message(assistant.ASSISTANT, (valeur,))])
                self.elements()[-1].label.setProperty("role", "alerte")
                theme.polir(self.elements()[-1].label)

    def _decidee(self, carte):
        """« Appliquer » ou « Refuser » cliqué ; une écriture ratée attend encore."""
        if carte is self._attend and carte.appliquer.isHidden():
            self._attend = None
            self._occuper(True)

    def _occuper(self, oui):
        self._occupe = oui
        self._attend = self._attend if oui else None
        self.envoyer.setText(tr("Arrêter") if oui else tr("Envoyer"))
        self.envoyer.setProperty("role", None if oui else "principal")
        theme.polir(self.envoyer)
        self.etat.setVisible(oui)
        self.question.setPlaceholderText(
            tr("Ou dites ce qui ne va pas…") if self._attend is not None
            else tr("Demander à Claude…"))

    def _bouton(self):
        if self._occupe:
            self.arreter()
            self.ajouter([assistant.Message(assistant.ASSISTANT, (tr("Arrêté."),))])
        else:
            self._envoyer()

    def arreter(self):
        """Arrête la réponse en cours ; une proposition en attente est refusée."""
        carte = self._attend
        if self._occupe:
            self._numero += 1                         # ce qui arrive encore est ignoré
            self.fournisseur.arreter()
            if carte is not None:
                carte.montrer_refus()
        self._bulle = None
        self._occuper(False)

    def _compter(self, dollars):
        montant = f"{max(dollars, 0.01):.2f}"
        if langues.langue() == "fr":
            montant = montant.replace(".", ",")
        prix = tr("≈ {montant} $").format(montant=montant) if dollars else ""
        liens = [f'<a href="neuf">{html.escape(tr("Nouvelle conversation"))}</a>',
                 f'<a href="regler">{html.escape(tr("Réglages"))}</a>']
        self.compte.setText(" · ".join(([prix] if prix else []) + liens))
        self.compte.setToolTip(tr("Estimation pour cette conversation, d'après les prix publics"
                                  " d'Anthropic. Le montant exact est sur votre compte."))

    def _lien(self, cible):
        if cible == "regler":
            self.reglages.emit()
        elif cible == "neuf":
            self.nouvelle()

    def nouvelle(self):
        """Une conversation vide : l'ancienne n'est plus renvoyée (ni payée) à chaque question."""
        self.arreter()
        self.brancher(self.fournisseur.neuf())

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self.icone.setPixmap(_etincelle())
        super().changeEvent(event)


class VoletAssistant(QStackedWidget):
    """L'assistant à droite d'une fenêtre (l'assistant d'assignation) : panneau de largeur
    fixe ou onglet replié, retiré par le même réglage que dans la coque."""

    def __init__(self, reglages, largeur=ESP["assistant_dialogue"], parent=None):
        super().__init__(parent)
        self.reglages, self.largeur = reglages, largeur
        self.panneau = PanneauAssistant()
        self.onglet = OngletVertical(tr("Assistant"))
        self.addWidget(self.panneau)
        self.addWidget(self.onglet)
        self.onglet.clique.connect(lambda: self.ouvrir(True))
        self.panneau.replier.connect(lambda: self.ouvrir(False))
        self.regler()

    def ouvrir(self, oui):
        self.reglages.setValue(CLE_OUVERT, bool(oui))
        self.regler()

    def regler(self):
        actif = self.reglages.value(CLE_ACTIF, True, bool)
        if not actif:
            self.hide()
            return
        if self.parentWidget() is not None:        # sans parent, show() ferait une fenêtre
            self.show()
        ouvert = self.reglages.value(CLE_OUVERT, False, bool)
        self.setCurrentWidget(self.panneau if ouvert else self.onglet)
        self.setFixedWidth(self.largeur if ouvert else ESP["assistant_replie"])


# ---------------------------------------------------------------- la coque
class Coque(QWidget):
    """Rail, barre du haut, bandeaux, pages, assistant, journal et pied, assemblés."""

    PAGES = {"simulateur": N_("Simulateur"), "cartes": N_("Cartes"),
             "peripheriques": N_("Périphériques"), "profil": N_("Profil")}

    def __init__(self, reglages, pages=None, parent=None):
        """`reglages` : QSettings de l'application (assistant : actif, ouvert, largeur)."""
        super().__init__(parent)
        self.reglages = reglages
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.rail = Rail(pages or self.PAGES)
        h.addWidget(self.rail)

        colonne = QVBoxLayout()
        colonne.setContentsMargins(0, 0, 0, 0)
        colonne.setSpacing(0)
        self.barre = BarreHaute()
        colonne.addWidget(self.barre)
        self.bandeaux = QVBoxLayout()               # nouvelle version, erreurs
        self.bandeaux.setSpacing(0)
        colonne.addLayout(self.bandeaux)

        self.pages = QStackedWidget()
        self.onglet = OngletVertical(tr("Assistant"))
        self.panneau = PanneauAssistant()
        self.assistant = QStackedWidget()           # ouvert ou replié
        self.assistant.addWidget(self.panneau)
        self.assistant.addWidget(self.onglet)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.pages)
        self.split.addWidget(self.assistant)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        self.split.splitterMoved.connect(self._largeur_retenue)
        colonne.addWidget(self.split, 1)

        self.journal = QVBoxLayout()                # le journal déplié, au-dessus du pied
        self.journal.setSpacing(0)
        colonne.addLayout(self.journal)
        self.pied = Pied()
        colonne.addWidget(self.pied)
        h.addLayout(colonne, 1)

        self.onglet.clique.connect(lambda: self.ouvrir_assistant(True))
        self.panneau.replier.connect(lambda: self.ouvrir_assistant(False))
        self._assistant()

    # ------------------------------------------------------------ assistant
    def assistant_actif(self):
        return self.reglages.value(CLE_ACTIF, True, bool)

    def assistant_ouvert(self):
        return self.reglages.value(CLE_OUVERT, False, bool)

    def activer_assistant(self, oui):
        """Retire (ou remet) le panneau et son onglet : Pepit reste complet sans lui."""
        self.reglages.setValue(CLE_ACTIF, bool(oui))
        self._assistant()

    def ouvrir_assistant(self, oui):
        self.reglages.setValue(CLE_OUVERT, bool(oui))
        self._assistant()
        if oui:
            self.panneau.question.setFocus()

    def _assistant(self):
        actif, ouvert = self.assistant_actif(), self.assistant_ouvert()
        self.assistant.setVisible(actif)
        if not actif:
            return
        if ouvert:
            self.assistant.setCurrentWidget(self.panneau)
            self.assistant.setMinimumWidth(LARGEUR_MIN)
            self.assistant.setMaximumWidth(LARGEUR_MAX)
            largeur = self.reglages.value(CLE_LARGEUR, ESP["assistant"], int)
            largeur = max(LARGEUR_MIN, min(LARGEUR_MAX, largeur))
        else:
            self.assistant.setCurrentWidget(self.onglet)
            largeur = ESP["assistant_replie"]
            self.assistant.setFixedWidth(largeur)
        # le séparateur garde sinon l'ancienne largeur, et laisse un vide à côté de l'onglet
        total = sum(self.split.sizes()) or self.split.width()
        self.split.setSizes([max(total - largeur, 1), largeur])
        self.split.handle(1).setEnabled(ouvert)     # replié : 40 px, pas de poignée à tirer

    def _largeur_retenue(self, *_):
        if self.assistant.isVisible() and self.assistant_ouvert():
            self.reglages.setValue(CLE_LARGEUR, self.assistant.width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() < 0:
            self._assistant()                       # première mise en page : la largeur retenue
