"""Vue d'une carte dans la page Cartes : grille des entrées, axes, sorties, journal.

Découpée par sujet : construction, équipements (CDU, radio, DME), cartes Pepit, sorties."""

import queue
import time

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ...hw import mastercard, nano
from ...hw.device import Card
from .. import erreurs
from ..envoi import FileEnvoi
from ..fdbus_view import FdbusView
from ..briques import EnteteDetail
from ..journal import Journal
from ... import langues
from ...langues import N_, tr

from .communs import WRITE_GAP, nano_pin
from .construction import Construction
from .equipements import Equipements
from .nano_vue import VueNano
from .sorties import Sorties


# état de la carte (health) → pastille (gui/briques.ETATS) et mot de l'en-tête
ETAT_BRIQUE = {"connectée": "ok", "pilotée": "pilote", "lue": "lu", "erreur": "erreur",
               "attente": "attente"}            # en attente : carte reliée par le cockpit
MOTS = {"connectée": N_("connectée"), "pilotée": N_("pilotée par le cockpit"),
        "lue": N_("lue par le cockpit"), "erreur": N_("erreur")}


class CardView(Construction, Equipements, VueNano, Sorties, QWidget):
    # une commande de la carte vient d'être actionnée (entrée ou touche ; pas les axes)
    activity = Signal()
    # l'état de la carte a changé (voir health()) : pastille de la liste des cartes
    health_changed = Signal()
    refaire = Signal()          # la carte s'est présentée autrement (D1 mini) : vue à refaire
    # une entrée a changé (n°, valeur, instant) : assistant « Assigner »
    input_seen = Signal(int, int, float)

    def __init__(self, detected, hub, parent=None):
        super().__init__(parent)
        self.detected = detected
        self.hub = hub
        self.events = None        # abonnement à la carte (partagée avec le cockpit)
        self._drivers = None
        self.problem = None       # texte de l'erreur en cours (ouverture, carte perdue, bus)
        self.problem_detail = ""  # ce qu'il faut faire : sous le titre de l'encadré rouge
        self.titre = detected.label.split(" (")[0]   # ou le nom donné (nommer)
        self.accueil = None
        try:                      # la carte est ouverte par le concentrateur, une seule fois
            self.card, self.open_error = hub.open(detected), None
        except OSError as e:      # PermissionError comprise : affichée par start()
            self.card, self.open_error = Card(detected.info, detected.type), e
        self.state = [None] * mastercard.INPUTS
        self.rest = None          # état de repos mémorisé : « actionnée » = différente du repos
        self.changed_at = [0.0] * mastercard.INPUTS
        self.counts = [0] * mastercard.INPUTS
        self.sorties = mastercard.MasqueSorties()
        self.cells, self.out_cells = [], []
        self._last_raw, self._raw_count = None, 0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        # trames vers la carte, espacées de WRITE_GAP sans figer l'interface
        self.envoi = FileEnvoi(lambda t: self.card.write(t), lambda e: self._erreur(e),
                               WRITE_GAP, self)
        self._cadre()
        self.health_changed.connect(self._maj_entete)
        if not detected.known:
            self._build_passive()
        elif detected.type.protocol == "fdbus":
            self._build_fdbus()
        else:
            self._build_carte()
        self._maj_entete()

    def _cadre(self):
        """En-tête (titre, état, détails techniques, bandeau d'aide) au-dessus du contenu."""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        haut = QWidget()
        self.haut = QVBoxLayout(haut)
        self.haut.setContentsMargins(20, 16, 20, 4)
        self.haut.setSpacing(10)
        self.entete = EnteteDetail(tr("Détails techniques : chemin, port, VID:PID"))
        self.haut.addWidget(self.entete)
        root.addWidget(haut)
        self.status = QLabel()                     # état de la lecture : dans les détails
        self.status.setProperty("role", "secondaire")
        self.status.setWordWrap(True)
        self.entete.ajouter_detail(self.status)

    def _defilant(self):
        """Contenu sous l'en-tête, qui défile ; rend sa mise en page."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        contenu = QWidget()
        lay = QVBoxLayout(contenu)
        lay.setContentsMargins(20, 4, 20, 16)
        lay.setSpacing(12)
        scroll.setWidget(contenu)
        self.layout().addWidget(scroll, 1)
        self._defile = scroll
        return lay

    def _journal(self, lay, titre, attente):
        """« Journal des trames » et, à droite, le dernier événement (self.last)."""
        tete = QHBoxLayout()
        nom = QLabel(titre)
        nom.setProperty("role", "section")
        tete.addWidget(nom)
        tete.addStretch()
        self.last = QLabel(attente)
        self.last.setProperty("role", "secondaire")
        tete.addWidget(self.last)
        lay.addLayout(tete)
        self.log = Journal(monospace=True)
        self.log.setMinimumHeight(160)
        lay.addWidget(self.log, 1)

    def _build_carte(self):
        """Carte connue : entrées à gauche, axes, sorties, afficheurs, voyants à droite,
        journal des trames dessous."""
        detected = self.detected
        corps = self._defilant()
        # deux colonnes, l'une sous l'autre quand la place manque (assistant ouvert, petit
        # écran) : jamais de colonne coupée ni de défilement de côté
        top = QBoxLayout(QBoxLayout.LeftToRight)
        top.setSpacing(28)
        corps.addLayout(top)
        gauche = QVBoxLayout()
        top.addLayout(gauche)

        # Nano ou D1 mini : selon la présentation reçue par la carte, sinon par le sondeur
        is_nano = detected.type.protocol == "pepit_nano"
        self.carte = (((getattr(self.card, "nano", None) or {}).get("carte")
                       or nano.carte_de(detected.info.hid_name)) if is_nano else None)
        gauche.addWidget(self._build_keys() if detected.type.protocol == "keys"
                         else self._build_entrees())
        gauche.addStretch()
        side = QVBoxLayout()
        top.addLayout(side, 1)
        abox = self._build_axes()
        side.addWidget(abox)
        abox.setVisible(bool(self.axes))
        if is_nano:
            side.addWidget(self._build_programme())
            side.addWidget(self._build_ecran())
            side.addWidget(self._build_console())
        obox = self._build_sorties()
        side.addWidget(obox)
        obox.setVisible(detected.type.outputs > 0)
        dbox = self._build_afficheurs()
        side.addWidget(dbox)
        dbox.setVisible(detected.type.displays > 0)
        self.mcp_out = None
        if detected.type.out_protocol == "mcp":
            side.addWidget(self._build_mcp())
        if detected.type.out_protocol == "dme":
            side.addWidget(self._build_dme())
        if detected.type.out_protocol == "usbfmc":
            side.addWidget(self._build_fmc_leds())
        if detected.type.out_protocol == "radio_airbus":
            side.addWidget(self._build_radio())

        side.addStretch()
        self._colonnes = (top, gauche, side)
        self._defile.viewport().installEventFilter(self)
        self._ajuster_colonnes()
        self._journal(corps, tr("Journal des trames"),
                      tr("Appuyez sur une touche…") if detected.type.protocol == "keys"
                      else tr("Actionnez un bouton du panneau…"))

    def _ajuster_colonnes(self):
        """Côte à côte si les deux colonnes tiennent dans la largeur visible, sinon empilées."""
        top, gauche, side = self._colonnes
        marges = top.parentWidget().layout().contentsMargins() if top.parentWidget() else None
        dispo = self._defile.viewport().width() - (marges.left() + marges.right() if marges else 0)
        besoin = gauche.minimumSize().width() + top.spacing() + side.minimumSize().width()
        sens = QBoxLayout.LeftToRight if besoin <= dispo else QBoxLayout.TopToBottom
        if top.direction() != sens:
            top.setDirection(sens)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and getattr(self, "_defile", None) is not None \
                and obj is self._defile.viewport() and getattr(self, "_colonnes", None):
            self._ajuster_colonnes()
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------ FDBUS (jauges EFDE)
    def _build_fdbus(self):
        """Bus des jauges : tout l'onglet est dans gui/fdbus_view.py."""
        self.fd_view = FdbusView(self.card, self)
        self.fd_view.driven = self.driven
        self.layout().addWidget(self.fd_view, 1)
        self.entete.boite_details.removeWidget(self.status)
        self.status.deleteLater()
        self.last, self.log, self.status = self.fd_view.last, self.fd_view.log, self.fd_view.status

    def _build_passive(self):
        """Carte d'un fabricant connu mais modèle non pris en charge : trames brutes seulement."""
        corps = self._defilant()
        msg = QLabel(tr("Ce modèle n'est pas encore pris en charge : la carte est ouverte en"
                        " <b>écoute seule</b>, rien ne lui est envoyé. Les trames qu'elle émet"
                        " d'elle-même s'affichent ci-dessous (les répétitions identiques sont"
                        " regroupées)."))
        msg.setWordWrap(True)
        corps.addWidget(msg)
        self._journal(corps, tr("Journal des trames"), tr("En attente de trames…"))

    # ------------------------------------------------------------------ première fois
    def montrer_accueil(self, texte, actions, compris):
        """Encadré « Nouvelle carte : et maintenant ? » en haut de la vue : le texte, des
        boutons [(libellé, action)], et « Compris » qui le ferme pour de bon (`compris`)."""
        cadre = QFrame()
        cadre.setObjectName("bandeau_aide")
        lay = QVBoxLayout(cadre)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(6)
        titre = QLabel(tr("Nouvelle carte : et maintenant ?"))
        titre.setProperty("role", "element_nom")
        lay.addWidget(titre)
        aide = QLabel(texte)
        aide.setWordWrap(True)
        aide.setTextFormat(Qt.RichText)
        lay.addWidget(aide)
        ligne = QHBoxLayout()
        for libelle, action in actions:
            b = QPushButton(libelle)
            b.clicked.connect(action)
            ligne.addWidget(b)
        ligne.addStretch()
        ok = QPushButton(tr("Compris"))
        ok.setProperty("role", "discret")

        def fermer():
            cadre.hide()
            compris()
        ok.clicked.connect(fermer)
        ligne.addWidget(ok)
        lay.addLayout(ligne)
        self.haut.addWidget(cadre)
        self.accueil = cadre

    # ------------------------------------------------------------------ cycle de vie
    def start(self):
        try:
            if self.open_error is not None:
                raise self.open_error
        except PermissionError:
            self.status.setText(tr(
                "Accès refusé à {chemin} : installez la règle udev"
                " (voir udev/99-pepit.rules) puis débranchez/rebranchez la carte."
            ).format(chemin=self.detected.info.path))
            self._set_problem(tr("accès refusé (règle udev manquante)"), self.status.text())
            if not self.detected.known:
                self.last.setText(tr("Accès refusé (règle udev manquante)"))
            return
        except OSError as e:
            self.status.setText(tr("Impossible d'ouvrir {chemin} : {erreur}").format(
                chemin=self.detected.info.path, erreur=e))
            self._set_problem(tr("impossible d'ouvrir : {erreur}").format(erreur=e),
                              tr("Débranchez puis rebranchez la carte, puis « Actualiser »."))
            return
        self.status.setText(tr("{nom} — {chemin} — en attente de l'état…").format(
            nom=self.card.name, chemin=self.detected.info.path))
        self.events = self.card.listen()      # l'état courant arrive en premier
        self._show_drivers()
        self.timer.start(20)

    def stop(self):
        """Se désabonne ; la carte reste ouverte pour le cockpit (le concentrateur la ferme)."""
        self.timer.stop()
        self.envoi.vider()
        if hasattr(self, "fd_view"):
            self.fd_view.stop()
        if self.events is not None:
            self.card.unlisten(self.events)
            self.events = None

    def driven(self):
        """Le cockpit pilote-t-il cette carte ? (ses sorties, ses afficheurs)"""
        return "cockpit" in self.hub.drivers(self.card)

    def health(self):
        """(état, détail) : « erreur », « pilotée » (écrite par le cockpit), « lue » (par le
        cockpit, carte à laquelle rien n'est écrit) ou « connectée »."""
        if self.problem:
            return "erreur", self.problem
        if self._drivers and "cockpit" in self._drivers:
            if self.card.type.send_init:
                return "pilotée", tr("pilotée par le cockpit")
            return "lue", tr("lue par le cockpit")
        return "connectée", tr("connectée")

    def _set_problem(self, text, detail=""):
        """Le problème en cours (None : plus rien) : pastille rouge et encadré de
        l'en-tête, avec `detail` (ce qu'il faut faire) sous son titre."""
        if (text, detail) != (self.problem, self.problem_detail):
            self.problem, self.problem_detail = text, detail if text else ""
            self.health_changed.emit()

    def nommer(self, titre):
        """Le nom donné à la carte dans la page Périphériques (titre de l'en-tête)."""
        self.titre = titre
        self._maj_entete()

    def _maj_entete(self):
        etat, _detail = self.health()
        precision = {"pilotée": tr("le cockpit remplace ce que vous écrivez ici par ses"
                                   " propres sorties"),
                     "lue": tr("le cockpit voit les mêmes boutons et axes qu'ici")}.get(etat, "")
        probleme = None
        if self.problem:
            probleme = (self.problem[:1].upper() + self.problem[1:], self.problem_detail)
        info = self.detected.info
        details = tr("{carte}\n{chemin}, port {port}, VID:PID {vidpid}\n"
                     "produit « {produit} » de {fabricant}").format(
            carte=self.detected.label, chemin=info.path, port=info.usb_port,
            vidpid=info.vid_pid, produit=info.product, fabricant=info.manufacturer)
        self.entete.regler(self.titre, ETAT_BRIQUE[etat], langues.tr(MOTS[etat]), precision,
                           details, probleme)

    def _show_drivers(self):
        drivers = self.hub.drivers(self.card)
        if drivers == self._drivers:
            return
        self._drivers = drivers
        self.health_changed.emit()          # en-tête : « pilotée » ou « lue par le cockpit »

    # ------------------------------------------------------------------ événements
    def _poll(self):
        now = time.monotonic() - self.card.t0
        self._show_drivers()
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                break
            self.handle(ev)
        for code, t in list(getattr(self, "key_pressed_at", {}).items()):   # touche : 0,6 s en vert
            if now - t > 0.6:
                del self.key_pressed_at[code]
                self._paint_key(code, False)
        for i, cell in enumerate(self.cells):  # estompe l'orange après 1 s
            if self.changed_at[i] and now - self.changed_at[i] > 1.0:
                self.changed_at[i] = 0.0
                self._paint(i)

    def handle(self, ev):
        if ev.kind == "error":
            self._set_problem(tr("carte perdue : {erreur}").format(erreur=ev.value),
                              tr("Rebranchez la carte, puis « Actualiser »."))
        elif ev.kind == "init_failed":
            self._set_problem(tr("bus : {erreur}").format(erreur=ev.value))
        elif ev.kind == "ready":
            self._set_problem(None)
        if self.detected.type.protocol == "fdbus":
            self.fd_view.handle(ev)
            return
        if ev.kind == "raw":
            hexa = ev.value.hex(" ")
            self._raw_count += 1
            self.last.setText(tr("{n} trame(s) reçue(s) — dernière : {hexa}").format(
                n=self._raw_count, hexa=hexa))
            if hexa == self._last_raw and self.log.count():
                n = getattr(self, "_repeat", 1) + 1
                self._repeat = n
                self.log.remplacer_derniere(f"{ev.t:8.3f} s   RX {hexa}   (×{n})")
            else:
                self._last_raw, self._repeat = hexa, 1
                self._log(f"{ev.t:8.3f} s   RX {hexa}")
            return
        if ev.kind == "key":
            self.activity.emit()
            self.last.setText(tr("Touche {touche}  (n° {n})").format(touche=ev.value, n=ev.index))
            self._log(tr("{t:8.2f} s   touche {touche} (n° {n})").format(
                t=ev.t, touche=ev.value, n=ev.index))
            if ev.index in self.key_cells:
                self.key_pressed_at[ev.index] = ev.t
                self._paint_key(ev.index, True)
            return
        if ev.kind == "ligne":
            if hasattr(self, "console"):
                self._console_recue(ev.value)
            return
        if ev.kind == "ecran" and hasattr(self, "ecran_etat"):
            self.ecran_etat.setText({
                "direct": tr("L'écran a reçu ses broches : il doit afficher « Pepit : ecran OK »."),
                "st7920": tr("L'écran a reçu ses broches : il doit afficher « Pepit : ecran OK »."),
                "i2c": tr("La carte a un module I2C : le câblage en direct est ignoré."),
                "erreur": tr("La carte refuse une de ces broches.")}.get(ev.value, ev.value))
            self._log(tr("{t:8.2f} s   écran : {etat}").format(t=ev.t, etat=ev.value))
            return
        if ev.kind == "ready":
            self.state = list(ev.value)
            self._memorize_rest()
            carte = (getattr(self.card, "nano", None) or {}).get("carte")
            if self.detected.type.protocol == "pepit_nano" and carte and carte != self.carte:
                self.refaire.emit()                # Nano ou D1 mini : la carte l'a dit
                return
            if hasattr(self, "ecran_etat"):
                self._ecran_presentation()
            if hasattr(self, "programme_etat"):
                self._programme_version()
        elif ev.kind == "input":
            self.activity.emit()
            self.input_seen.emit(ev.index, ev.value, ev.t)
            self.state[ev.index] = ev.value
            self.changed_at[ev.index] = ev.t
            active = self._is_actuated(ev.index)
            if active:
                self.counts[ev.index] += 1
            self._paint(ev.index)
            verb = tr("ACTIONNÉE") if active else tr("relâchée")
            broche = (f" ({nano_pin(ev.index, self.carte)})"
                      if self.detected.type.protocol == "pepit_nano" else "")
            self.last.setText(tr("Entrée {n}{broche} {etat}").format(
                n=ev.index, broche=broche, etat=verb))
            self._log(tr("{t:8.2f} s   entrée {n:2d}{broche} {etat}").format(
                t=ev.t, n=ev.index, broche=broche, etat=verb))
        elif ev.kind == "axis" and ev.index in self.axes:
            bar = self.axes[ev.index]
            if isinstance(ev.value, float):        # joystick : 0..1, trois décimales
                bar.setValue(round(ev.value * 1000))
                bar.setFormat(f"{ev.value:.3f}")
            else:
                bar.setValue(ev.value)
        elif ev.kind == "error":
            self.timer.stop()
            self.status.setText(tr("Carte perdue ({erreur}). Rebranchez puis « Actualiser ».")
                                .format(erreur=ev.value))
            self._erreur(tr("carte perdue : {erreur}").format(erreur=ev.value))

    def _memorize_rest(self):
        """L'état actuel devient l'état de repos (au démarrage, puis à la demande)."""
        self.rest = list(self.state)
        for i in range(len(self.cells)):
            self._paint(i)
        high = [i for i in range(len(self.cells)) if self.rest[i]]
        self.status.setText(tr("{nom} — {chemin} — prête. Repos mémorisé ;"
                               " entrées à 1 au repos : {entrees}").format(
            nom=self.card.name, chemin=self.detected.info.path, entrees=high or tr("aucune")))

    def _is_actuated(self, i):
        v = self.state[i]
        if v is None or self.rest is None:
            return False
        return v != self.rest[i]

    def _paint(self, i):
        self.cells[i].regler("change" if self.changed_at[i] else
                             "active" if self._is_actuated(i) else "repos")
        rest = "?" if self.rest is None else self.rest[i]
        self.cells[i].setToolTip(tr("Entrée {n} — valeur {valeur}, repos {repos} —"
                                    " actionnée {fois} fois").format(
            n=i, valeur=self.state[i], repos=rest, fois=self.counts[i]))

    def surligner(self, entrees, duree=2500):
        """Contour accent sur les cases de ces entrées, quelques secondes (liste des
        assignations : où est branchée cette commande ; duree=None : jusqu'à
        effacer_surlignage)."""
        cases = [self.cells[i] for i in entrees if 0 <= i < len(self.cells)]
        for c in cases:
            c.cibler(True)
        if duree is not None:
            QTimer.singleShot(duree, self, lambda: [c.cibler(False) for c in cases])
        return bool(cases)

    def effacer_surlignage(self):
        for c in self.cells:
            c.cibler(False)

    def nom_entree(self, i):
        """« 14 (D5) » sur un Nano Pepit, « 14 » ailleurs."""
        if self.detected.type.protocol == "pepit_nano":
            return f"{i} ({nano_pin(i, self.carte)})"
        return str(i)

    def _log(self, text):
        self.log.ajouter(text)

    def _erreur(self, texte):
        """Une erreur de la carte : au journal de la page, et dans le bandeau de Pepit."""
        nom = getattr(self.card, "name", None) or tr("carte")
        self._log(tr("ERREUR {texte}").format(texte=texte))
        erreurs.signaler(texte, titre=nom)
