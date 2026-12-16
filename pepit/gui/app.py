"""Page Cartes : la liste des cartes détectées à gauche, la vue de la carte choisie à droite.

Une liste plutôt que des onglets : elle défile quel que soit le nombre de cartes. Chaque
ligne porte une pastille d'état (connectée, pilotée ou lue par le cockpit, en erreur),
dessinée par gui/briques.DelegueLigneInstrument comme la liste de la page Simulateur.
"""

import html
import logging
import sys

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from ..hw import usb
from . import erreurs, theme
from ..langues import tr
from ..hw.hub import DeviceHub
from ..hw.names import Names
from .briques import ROLE_DETAIL, ROLE_ETAT, DelegueLigneInstrument, LegendeEtats
from .carte import ETAT_BRIQUE, CardView
from .relais_view import RelaisView
from .qtenv import prepare
from .winstate import remember

ROLE_KEY = Qt.UserRole      # clé de la carte portée par la ligne
LARGEUR_LISTE = 210

log = logging.getLogger(__name__)


def card_key(detected):
    """Produit et port USB : stables d'un branchement à l'autre (le nœud hidraw, non)."""
    return f"{detected.info.product}@{detected.info.usb_port}"


class MainWindow(QMainWindow):
    def __init__(self, hub=None, contexte=None):
        super().__init__()
        self.hub = hub if hub is not None else DeviceHub()   # partagé avec le cockpit
        self.contexte = contexte  # assistant « Assigner » : profil, cockpit, X-Plane (app/main.py)
        self.setWindowTitle(tr("Pepit — cartes"))
        remember(self, "banc_de_test", (1200, 700))   # position et taille mémorisées
        self.settings = QSettings("pepit", "app")
        self.views = {}  # clé de la carte -> CardView
        self.names = Names()     # noms donnés dans la page Périphériques
        self._coque = False      # dans la fenêtre de Pepit (dans_la_coque)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.barre_page = QWidget()                # sous la barre du haut de la coque
        self.barre_page.setObjectName("barre_page")
        self.barre_page.setAttribute(Qt.WA_StyledBackground, True)
        self.barre_page.setFixedHeight(44)
        bar = QHBoxLayout(self.barre_page)
        bar.setContentsMargins(16, 0, 16, 0)
        bar.setSpacing(8)
        # le profil où « Assigner » écrit : choisi dans la page Simulateur (page seule :
        # la coque le montre déjà dans sa barre du haut)
        self.profil = QLabel()
        self.profil.setTextFormat(Qt.RichText)
        self.profil.setToolTip(tr("Les assignations s'écrivent dans ce profil. Il se choisit dans"
                                  " la page Simulateur (ou tout seul, selon l'avion d'X-Plane)."))
        self.profil.linkActivated.connect(lambda _l: self.contexte and self.contexte.changer_profil())
        bar.addWidget(self.profil)
        self.found = QLabel()
        refresh = QPushButton(tr("Actualiser"))
        refresh.setProperty("role", "discret")
        refresh.setToolTip(tr("Les cartes branchées apparaissent toutes seules. Ce bouton refait la"
                              " recherche, et réinterroge les Arduino qui n'ont pas répondu (une"
                              " carte qui démarrait au moment du branchement)."))
        refresh.clicked.connect(self.rechercher)
        self.follow = QCheckBox(tr("Suivre la carte actionnée"))
        self.follow.setToolTip(tr("Affiche la carte dont on vient d'actionner une commande."
                                  " Décochez si une carte a des entrées instables."))
        self.follow.setChecked(True)
        self.assigner = QPushButton(tr("Assigner une commande…"))
        self.assigner.setProperty("role", "principal")
        self.assigner.setToolTip(tr("Actionnez une commande de la carte affichée, choisissez ce"
                                    " qu'elle fait dans X-Plane : Pepit écrit la configuration."))
        self.assigner.clicked.connect(self.assign)
        self.liste_btn = QPushButton(tr("Voir les assignations…"))
        self.liste_btn.setToolTip(tr("Ce que fait déjà chaque entrée de la carte affichée, dans le"
                                     " profil chargé : la lire, ouvrir son fichier, supprimer ce que"
                                     " l'assistant a écrit. Pour en créer une : « Assigner une"
                                     " commande… »."))
        self.liste_btn.clicked.connect(self.assignations)
        if contexte is None:
            self.liste_btn.setEnabled(False)
            self.assigner.setEnabled(False)
            self.assigner.setToolTip(tr("Disponible dans l'application Pepit (bin/pepit-cartes),"
                                        " avec le profil de l'avion chargé"))
        self.found.setProperty("role", "secondaire")
        bar.addWidget(self.follow)
        bar.addSpacing(8)
        bar.addWidget(self.found)
        bar.addStretch()
        bar.addWidget(self.liste_btn)
        bar.addWidget(self.assigner)
        bar.addWidget(refresh)
        lay.addWidget(self.barre_page)

        self.list = QListWidget()
        self.list.setProperty("role", "cote")
        self.list.setItemDelegate(DelegueLigneInstrument(self.list))
        self.list.setMouseTracking(True)                    # survol des lignes
        self.list.setMinimumWidth(160)
        self.stack = QStackedWidget()
        self.empty = QLabel(tr("Aucune carte de cockpit détectée.\n"
                               "Branchez-la : elle apparaît toute seule (ou « Actualiser »)."))
        self.empty.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(self.empty)
        self.list.currentItemChanged.connect(self._select)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu_carte)
        side = QWidget()
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.setSpacing(0)
        side_lay.addWidget(self.list, 1)
        # page seule : la légende des pastilles (dans la coque, le pied la montre)
        self.legende = LegendeEtats(["ok", "pilote", "lu", "erreur"])
        side_lay.addWidget(self.legende)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(side)
        self.split.addWidget(self.stack)
        self.split.setStretchFactor(1, 1)
        state = self.settings.value("cartes/separateur")
        self._largeur_a_poser = state is None      # posée au premier affichage (showEvent)
        if state is not None:
            self.split.restoreState(state)
        self.split.splitterMoved.connect(
            lambda *_: self.settings.setValue("cartes/separateur", self.split.saveState()))
        lay.addWidget(self.split, 1)
        self.setCentralWidget(central)
        self.rescan()

    # ------------------------------------------------------------ cartes
    def rechercher(self):
        """« Actualiser » : les Arduino qui n'ont pas répondu sont ressondés."""
        from ..hw import nano
        nano.sondeur().resonder()
        self.rescan()
        QTimer.singleShot(4000, self.rescan)     # le sondage prend quelques secondes

    def maj_profil(self):
        """« Profil : c172 (C172) — changer » en tête de la page."""
        if self.contexte is None or not hasattr(self.contexte, "profil"):
            self.profil.hide()
            return
        try:
            nom, avions, erreur = self.contexte.profil()
        except Exception:
            log.warning("profil chargé illisible", exc_info=True)
            self.profil.hide()
            return
        texte = tr("Profil : <b>{nom}</b>").format(nom=html.escape(nom))
        if avions:
            texte += f" ({html.escape(', '.join(avions))})"
        if erreur:
            texte += " " + tr("<span style='color:{couleur}'>invalide</span>").format(
                couleur=theme.couleur("etat_erreur").name())
        self.profil.setText(texte + " — " + tr("<a href='changer'>changer</a>"))
        self.profil.setVisible(not self._coque)

    def rescan(self):
        self.maj_profil()
        chosen = self.current_key() or self.settings.value("cartes/choisie")
        for view in self.views.values():          # chacun se désabonne ; les cartes restent
            view.stop()                            # ouvertes par le concentrateur
            self.stack.removeWidget(view)
            view.deleteLater()
        self.views.clear()
        self.list.blockSignals(True)
        self.list.clear()
        self.list.blockSignals(False)
        self.names.load()
        cards = self.hub.refresh()
        relais = []
        if self.contexte is not None and hasattr(self.contexte, "relais"):
            try:
                relais = self.contexte.relais()
            except Exception:                 # profil en erreur : rien à montrer
                log.warning("cartes reliées par le cockpit illisibles", exc_info=True)
                relais = []
        if not cards and not relais:
            self.found.setText(tr("Aucune carte de cockpit détectée."))
            self.stack.setCurrentWidget(self.empty)
            return
        self.found.clear()                         # le compte est dans le titre de la liste
        if cards:
            self._titre(tr("CARTES BRANCHÉES"), len(cards),
                        tr("Cartes reliées à ce PC par le câble USB"))
        for d in sorted(cards, key=lambda d: (d.label, d.info.usb_port or "")):
            key = card_key(d)
            if key in self.views:                  # deux nœuds sur un même port
                key = f"{key}@{d.info.path}"
            view = CardView(d, self.hub)
            self.stack.addWidget(view)
            self.views[key] = view
            item = QListWidgetItem()
            item.setData(ROLE_KEY, key)
            self._nommer(view, item)
            self.list.addItem(item)
            view.activity.connect(lambda v=view: self._follow(v))
            view.health_changed.connect(lambda v=view, i=item: self._paint(v, i))
            view.refaire.connect(lambda: QTimer.singleShot(0, self.rescan),
                                 Qt.QueuedConnection)
            view.start()
            self._paint(view, item)
            self._accueillir(key, view)
        if relais:                                # cartes série, IOCP, tablette : à part
            self._titre(tr("RELIÉES PAR LE COCKPIT"), len(relais),
                        tr("Cartes du profil chargé que le cockpit relie lui-même (port"
                           " série, IOCP, tablette, écran du PC)"))
        for c in relais:
            key = f"relais:{c['id']}"
            view = RelaisView(c["id"], self.contexte)
            self.stack.addWidget(view)
            self.views[key] = view
            item = QListWidgetItem(c["id"])
            item.setData(ROLE_DETAIL, c["liaison"])
            item.setData(ROLE_KEY, key)
            self.list.addItem(item)
            view.health_changed.connect(lambda v=view, i=item: self._paint_relais(v, i))
            view.start()
            self._paint_relais(view, item)
        rows = [self.list.item(r).data(ROLE_KEY) for r in range(self.list.count())
                if self.list.item(r).data(ROLE_KEY) is not None]
        if not rows:
            return
        voulu = chosen if chosen in rows else rows[0]
        self.list.setCurrentRow(next(r for r in range(self.list.count())
                                     if self.list.item(r).data(ROLE_KEY) == voulu))

    def current_key(self):
        item = self.list.currentItem()
        return item.data(ROLE_KEY) if item is not None else None

    def _titre(self, texte, n, infobulle):
        """Titre de groupe de la liste (non sélectionnable), le compte à droite."""
        titre = QListWidgetItem(texte)
        titre.setFlags(Qt.NoItemFlags)
        titre.setData(ROLE_DETAIL, str(n))
        titre.setToolTip(infobulle)
        self.list.addItem(titre)

    def _nommer(self, view, item):
        """Nom donné dans la page Périphériques, sinon le type de carte ; dessous, la prise."""
        d = view.detected
        nom = self.names.get(usb.key_for(d.info.vid_pid, d.info.usb_port))
        nom = nom or d.label.split(" (")[0]
        item.setText(nom)
        item.setData(ROLE_DETAIL, tr("port {port}").format(port=d.info.usb_port))
        view.nommer(nom)

    def refresh_names(self, _key=None):
        """Un périphérique a été renommé : les lignes reprennent leurs noms."""
        self.names.load()
        for r in range(self.list.count()):
            item = self.list.item(r)
            view = self.views.get(item.data(ROLE_KEY))
            if isinstance(view, CardView):
                self._nommer(view, item)
                self._paint(view, item)

    def _paint(self, view, item):
        state, detail = view.health()
        item.setData(ROLE_ETAT, ETAT_BRIQUE[state])
        d = view.detected
        item.setToolTip(tr("{carte}\n{chemin}, port {port}\n{detail}"
                           "\n(nom : clic droit dans la page Périphériques)").format(
                               carte=d.label, chemin=d.info.path, port=d.info.usb_port,
                               detail=detail))

    def _paint_relais(self, view, item):
        state, detail = view.health()
        item.setData(ROLE_ETAT, ETAT_BRIQUE[state])
        item.setToolTip(tr("Carte « {carte} » du profil, reliée par le cockpit\n{detail}").format(
            carte=view.cid, detail=detail))

    def _select(self, item, _previous=None):
        if item is None or item.data(ROLE_KEY) is None:
            return
        key = item.data(ROLE_KEY)
        self.stack.setCurrentWidget(self.views[key])
        self.settings.setValue("cartes/choisie", key)

    def _follow(self, view):
        if not self.follow.isChecked() or self.stack.currentWidget() is view:
            return
        for r in range(self.list.count()):
            if self.views.get(self.list.item(r).data(ROLE_KEY)) is view:
                self.list.setCurrentRow(r)
                return

    def dans_la_coque(self):
        """Dans la fenêtre de Pepit, la barre du haut montre le profil et le pied la légende :
        la page cache les siens."""
        self.profil.hide()
        self.legende.hide()
        self._coque = True

    def surligner(self, cible):
        """Repère de l'assistant : « entree_13 » (carte affichée) ou « clé.entree_13 »
        (clé de la carte dans la liste) : la case prend le contour accent. Faux si rien ne
        porte ce nom."""
        self.effacer_surlignage()
        cle, _, nom = str(cible).rpartition(".")
        if cle:
            rang = next((r for r in range(self.list.count())
                         if self.list.item(r).data(ROLE_KEY) == cle), None)
            if rang is None:
                return False
            self.list.setCurrentRow(rang)
        view = self.stack.currentWidget()
        if not isinstance(view, CardView) or not nom.startswith("entree_"):
            return False
        try:
            return view.surligner([int(nom[len("entree_"):])], duree=None)
        except ValueError:
            return False

    def effacer_surlignage(self):
        for view in self.views.values():
            if isinstance(view, CardView):
                view.effacer_surlignage()

    def assign(self):
        """Assistant « Assigner une commande » sur la carte affichée."""
        from .assistant import AssignDialog
        view = self.stack.currentWidget()
        if not isinstance(view, CardView):
            return
        if view.detected.type.protocol not in ("mastercard", "bitmap", "dme", "evdev", "pepit_nano"):
            QMessageBox.information(self, tr("Assigner une commande"),
                                    tr("Cette carte n'a pas d'entrées à assigner de cette façon"
                                       " (clavier du CDU, jauges, carte non prise en charge)."))
            return
        self.follow.setChecked(False)         # ne pas changer de carte pendant l'assistant
        dialog = AssignDialog(view, self.contexte, self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.show()

    # ------------------------------------------------------------ clic droit, accueil
    def _menu_carte(self, pos):
        """Clic droit sur une carte de la liste : ce qu'on peut faire avec elle."""
        item = self.list.itemAt(pos)
        if item is None:
            return
        self.list.setCurrentItem(item)
        view = self.views.get(item.data(ROLE_KEY))
        if not isinstance(view, CardView):
            return
        menu = QMenu(self)
        a = menu.addAction(tr("Assigner une commande…"), self.assign)
        a.setEnabled(self.contexte is not None)
        a = menu.addAction(tr("Voir les assignations…"), self.assignations)
        a.setEnabled(self.contexte is not None)
        if view.detected.type.protocol == "pepit_nano":
            menu.addAction(tr("Programmer cette carte…"), view._programmer)
        menu.addSeparator()
        menu.addAction(tr("Renommer…"), lambda: self._renommer(view))
        menu.addAction(tr("Actualiser la liste"), self.rechercher)
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def _renommer(self, view):
        d = view.detected
        key = usb.key_for(d.info.vid_pid, d.info.usb_port)
        nom, ok = QInputDialog.getText(self, tr("Renommer la carte"),
                                       tr("Nom de « {carte} » (vide : le nom d'origine) :").format(
                                           carte=d.label.split(' (')[0]),
                                       text=self.names.get(key))
        if ok:
            try:
                self.names.set(key, nom.strip())
            except OSError as e:
                erreurs.signaler(tr("nom non enregistré : {erreur}").format(erreur=e),
                                 titre=tr("Renommer la carte"))
                return
            self.refresh_names(key)

    def _accueillir(self, key, view):
        """Première fois qu'une carte apparaît : un encadré dit quoi faire ensuite."""
        if not view.detected.known or self.contexte is None:
            return
        if view.card is not None and "cockpit" in self.hub.drivers(view.card):
            return                                 # déjà dans le profil chargé : pas nouvelle
        vues = self.settings.value("cartes/accueillies", []) or []
        vues = [vues] if isinstance(vues, str) else list(vues)
        if key in vues:
            return
        proto = view.detected.type.protocol
        etapes = [tr("<b>Essayez-la</b> : actionnez ses boutons, interrupteurs et encodeurs, les"
                     " cases correspondantes s'allument ici.")]
        if proto == "pepit_nano":
            etapes.append(tr("<b>Son écran</b>, s'il y en a un sans module I2C, se règle dans la"
                             " section « Écran » à droite ; « Programme de la carte » dit si elle"
                             " est à jour."))
        if proto == "evdev" and view.axes:
            etapes.append(tr("<b>Ses manettes</b> (axes) se règlent dans le profil : voir la doc,"
                             " « Manettes des gaz »."))
        etapes += [tr("<b>Reliez-la à X-Plane</b> : « Assigner une commande… », actionnez une"
                      " commande de la carte, puis cliquez le bouton voulu dans le cockpit 3D"
                      " d'X-Plane."),
                   tr("<b>Relisez</b> ce qui est assigné avec « Voir les assignations… », ou le"
                      " clic droit sur la carte dans la liste.")]
        texte = "<ol>" + "".join(f"<li>{e}</li>" for e in etapes) + "</ol>"

        def compris():
            self.settings.setValue("cartes/accueillies", vues + [key])
        view.montrer_accueil(texte, [(tr("Assigner une commande…"), self.assign)], compris)

    def assignations(self):
        """Liste des assignations de la carte affichée."""
        from .assignations_dialog import AssignationsDialog
        view = self.stack.currentWidget()
        if not isinstance(view, CardView):
            return
        self.follow.setChecked(False)         # rester sur cette carte pendant la lecture
        dialog = AssignationsDialog(view, self.contexte, self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.show()

    def showEvent(self, event):
        super().showEvent(event)
        if self._largeur_a_poser:                  # avant : la largeur serait mise à l'échelle
            self._largeur_a_poser = False
            total = sum(self.split.sizes())
            self.split.setSizes([LARGEUR_LISTE, max(total - LARGEUR_LISTE, 1)])

    def closeEvent(self, event):
        for view in self.views.values():
            view.stop()
        super().closeEvent(event)


def main():
    prepare()
    app = QApplication(sys.argv)
    from . import theme
    theme.appliquer(app, theme.lire(QSettings("pepit", "app")))
    hub = DeviceHub()
    win = MainWindow(hub)
    win.show()
    code = app.exec()
    hub.close()
    return code
