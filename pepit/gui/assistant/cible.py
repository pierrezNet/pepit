"""Étape 2 de l'assistant : la cible dans X-Plane — recherche, modes de la carte,
plusieurs commandes sur une entrée."""

import html
import logging
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from ... import langues
from ...langues import tr
from ...logic import assign
from ...logic.catalogue import (AVION, COMMANDE, DATAREF, FONCTION, ORIGINES, PEPIT, XPLANE,
                                Catalogue, acceptables, est_bascule)
from ...sim import xplane_catalog
from ...sim.adresse import est_locale

from .. import jetons
from .communs import AFFICHES, ETIQUETTES, FILTRES, ORIGINES_AFFICHEES, SORTES, _affiche, _court
from .vues import ROLE_NOTE, ROLE_ORIGINE, ROLE_REFUS, DelegueResultat, Encadre, dire

ESP = jetons.ESPACES


def _origine(e):
    """« Pepit · fonction », « X-Plane · commande » : d'où vient l'élément, ce qu'il est."""
    return f"{_affiche(ORIGINES_AFFICHEES, e.origine)} · {_affiche(ETIQUETTES, e.kind)}"

log = logging.getLogger(__name__)


class PageCible:
    # ------------------------------------------------------------ 2. la cible
    def _page_cible(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText(tr("Mots-clés : « landing light », « transpondeur »,"
                                             " « beacon »…"))
        self._recherche_timer = QTimer(self, singleShot=True, interval=250, timeout=self._chercher)
        self.recherche.textChanged.connect(lambda _t: self._recherche_timer.start())
        self.recherche.setToolTip(tr("Les commandes cliquées dans le cockpit d'X-Plane apparaissent"
                                     " toutes seules. Les valeurs (datarefs) de la recherche sont"
                                     " écoutées, 60 au plus : celles qui bougent quand on actionne"
                                     " la commande à la souris passent en tête."))
        # écoute des valeurs : relancée quand la recherche change (quand on s'arrête de taper)
        self._ecoute_timer = QTimer(self, singleShot=True, interval=800, timeout=self._ecouter)
        self.recherche.textChanged.connect(lambda _t: self._ecoute_timer.start())
        lay.addWidget(self.recherche)
        # X-Plane absent à l'ouverture : dit clairement, et nouvel essai toutes les 5 s
        self.xplane_absent = Encadre()
        lay.addWidget(self.xplane_absent)
        self._catalogue_timer = QTimer(self, singleShot=True, interval=5000,
                                       timeout=self._charger_catalogue)
        filtres = QHBoxLayout()
        filtres.setSpacing(ESP["marge_panneau"])
        montrer = QLabel(tr("Montrer :"))
        montrer.setProperty("role", "secondaire")
        filtres.addWidget(montrer)
        gardees = self.settings.value("assistant/origines", list(ORIGINES))
        gardees = [gardees] if isinstance(gardees, str) else list(gardees or [])
        self.origines = {}
        for o in ORIGINES:
            case = QCheckBox(langues.tr(FILTRES[o]))
            case.setChecked(o in gardees)
            case.toggled.connect(self._filtre_change)
            filtres.addWidget(case)
            self.origines[o] = case
        filtres.addStretch()
        lay.addLayout(filtres)
        # carte à modes (radio, pilote…) : dans quel mode la commande sert
        self.mode_ligne = QWidget()
        ml = QHBoxLayout(self.mode_ligne)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(QLabel(tr("Dans le mode :")))
        self.mode_box = QComboBox()
        self.mode_box.currentIndexChanged.connect(lambda _i: self._mode_change())
        ml.addWidget(self.mode_box)
        self.mode_note = QLabel()
        self.mode_note.setProperty("role", "attention")
        ml.addWidget(self.mode_note, 1)
        self.mode_ligne.hide()
        lay.addWidget(self.mode_ligne)
        self._suivi = None            # XPlaneWeb pendant un repérage
        self._cmd_suivi = None        # XPlaneCommandes pendant l'étape 2 : commandes cliquées
        self._cmd_timer = QTimer(self, interval=200, timeout=self._cmd_poll)
        self._suivi_timer = QTimer(self, interval=200, timeout=self._suivi_poll)
        self.source = QLabel(tr("Lecture de la liste d'X-Plane…"))
        self.source.setProperty("role", "discret")
        self.source.setWordWrap(True)            # une longue explication ne doit pas élargir la fenêtre
        lay.addWidget(self.source)
        # repérage : ce qui a bougé, épinglé au-dessus des résultats (le plus récent en haut)
        self.bouge_titre = QLabel(tr("<b>Ce qui a bougé dans le cockpit 3D</b> (le plus récent en"
                                       " haut) :"))
        self.bouge_liste = QListWidget()
        self.bouge_liste.setProperty("role", "resultats")
        self.bouge_liste.setItemDelegate(DelegueResultat(self.bouge_liste))
        self.bouge_liste.currentItemChanged.connect(
            lambda item, _p: self._choix_dans(self.bouge_liste, item))
        self.bouge_titre.hide()
        self.bouge_liste.hide()
        lay.addWidget(self.bouge_titre)
        lay.addWidget(self.bouge_liste)
        self.resultats = QListWidget()
        self.resultats.setProperty("role", "resultats")
        self.resultats.setItemDelegate(DelegueResultat(self.resultats))
        self.resultats.setUniformItemSizes(True)
        self.resultats.currentItemChanged.connect(
            lambda item, _p: self._choix_dans(self.resultats, item))
        lay.addWidget(self.resultats, 1)
        self.compte = QLabel()
        self.compte.setProperty("role", "discret")
        self.compte.setWordWrap(True)
        lay.addWidget(self.compte)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.detail)
        self.options = QWidget()
        self.options_lay = QFormLayout(self.options)
        lay.addWidget(self.options)
        # plusieurs commandes pour la même entrée (les deux phares sur un interrupteur)
        plus = QHBoxLayout()
        self.plus_info = QLabel()
        self.plus_info.setWordWrap(True)
        plus.addWidget(self.plus_info, 1)
        self.plus_btn = QPushButton(tr("Ajouter une autre commande"))
        self.plus_btn.setAutoDefault(False)
        self.plus_btn.setToolTip(tr("Garde la commande choisie et en fait choisir une autre :"
                                    " l'entrée enverra les deux, dans l'ordre (les deux phares sur"
                                    " un seul interrupteur)"))
        self.plus_btn.clicked.connect(self._ajouter_commande)
        self.plus_effacer = QPushButton(tr("Retirer les commandes ajoutées"))
        self.plus_effacer.setAutoDefault(False)
        self.plus_effacer.clicked.connect(lambda: self._vider_en_plus())
        plus.addWidget(self.plus_btn)
        plus.addWidget(self.plus_effacer)
        lay.addLayout(plus)
        self.en_plus = []
        self._maj_plus()
        return w

    # ------------------------------------------------------------ modes de la carte
    def _remplir_modes(self):
        """Carte à modes : la liste des modes, le mode en cours du boîtier choisi d'office
        (on se met dans le mode sur le boîtier, puis on assigne)."""
        cockpit = self.ctx.cockpit() if self.ctx else None
        cid = self._carte()
        modes = assign.modes_de_la_carte(cockpit, cid) if cockpit and cid else None
        self._avec_modes = modes is not None
        self.mode_ligne.setVisible(modes is not None)
        if modes is None:
            return
        self.mode_box.blockSignals(True)
        self.mode_box.clear()
        for m in modes.modes:
            self.mode_box.addItem(m, m)
        self.mode_box.addItem(tr("tous les modes"), None)
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(modes.value)))
        self.mode_box.blockSignals(False)
        self._mode_change()

    def _mode_change(self):
        conflits = self._conflits("choisi")
        self.mode_note.setText(tr("Déjà prise dans ce mode par {qui} : choisissez un autre mode.")
                               .format(qui=", ".join(tr("{qui} (entrée {n})").format(qui=qui, n=i)
                                                     for i, qui in conflits))
                               if conflits else "")
        self._etat_suivant()

    # ------------------------------------------------------------ plusieurs commandes
    def _entree_en_plus(self):
        """(la commande choisie et sa paire, telle que construire() l'attend dans en_plus,
        ou None ; la raison quand elle ne peut pas s'ajouter à d'autres)."""
        e, d = self.cible, self.detection
        if e is None or d is None:
            return None, tr("Choisissez d'abord une commande.")
        if not e.is_command or e.is_switch_function:
            return None, tr("Seules des commandes X-Plane peuvent s'enchaîner, pas une valeur"
                            " écrite ni une fonction d'interrupteur du dictionnaire.")
        o = self._lire_options()
        if d.kind == "poussoir":
            return {"commande": e.name}, ""
        if d.kind == "interrupteur":
            if not o.get("commande_off") and (o.get("etat") or est_bascule(e.name)):
                return None, tr("« {nom} » est une bascule sans paire ON / OFF : elle ne s'enchaîne"
                                " pas. Mettez une commande dans « Commande pour OFF » (une paire"
                                " …_on / …_off), ou choisissez une commande qui a sa"
                                " paire.").format(nom=e.name.rsplit('/', 1)[-1])
            return {"commande_on": o.get("commande_on") or e.name,
                    "commande_off": o.get("commande_off")}, ""
        if d.kind == "encodeur":
            if not o.get("commande_moins"):
                return None, tr("Remplissez d'abord la commande du sens inverse.")
            return {"commande_plus": o.get("commande_plus") or e.name,
                    "commande_moins": o["commande_moins"]}, ""
        return None, tr("Un sélecteur écrit une valeur : une seule par position.")

    def _maj_plus(self):
        if not hasattr(self, "plus_btn"):
            return
        self.plus_btn.setEnabled(self.cible is not None and self.detection is not None
                                 and self.detection.kind != "selecteur")
        self.plus_effacer.setVisible(bool(self.en_plus))
        if self.en_plus:
            noms = []
            for p in self.en_plus:
                paire = [v.rsplit("/", 1)[-1] for v in p.values() if v]
                noms.append(" / ".join(paire))
            dire(self.plus_info, tr("<b>Déjà choisies</b> (envoyées avant celle-ci, dans"
                                    " l'ordre) : {noms}. Choisissez la suivante, ou"
                                    " « Suivant ».").format(noms=" ; ".join(noms)))
        else:
            dire(self.plus_info, "")

    def _ajouter_commande(self):
        entree, raison = self._entree_en_plus()
        if entree is None:
            dire(self.plus_info, html.escape(raison), "attention")
            return
        self.en_plus.append(entree)
        for liste in (self.bouge_liste, self.resultats):   # à choisir : la suivante
            liste.blockSignals(True)
            liste.setCurrentRow(-1)
            liste.clearSelection()
            liste.blockSignals(False)
        self._choisir(None)
        self._maj_plus()

    def _vider_en_plus(self):
        self.en_plus = []
        self._maj_plus()

    def _charger_catalogue(self):
        ctx = self.ctx
        cockpit = ctx.cockpit() if ctx else None
        host, port = ctx.web_address() if ctx else ("127.0.0.1", 8086)

        def lire():
            try:
                commandes, datarefs = xplane_catalog.lister(host, port)
                msg = ""
            except OSError as e:
                commandes, datarefs = [], []
                if est_locale(host):
                    msg = tr("X-Plane ne répond pas ({erreur}) : seules les fonctions du"
                             " dictionnaire sont proposées.").format(erreur=e)
                else:                    # l'API web d'X-Plane n'écoute que sa machine
                    msg = tr("X-Plane tourne sur une autre machine ({hote}) : sa liste de"
                             " commandes n'est lisible que de là-bas. Seules les fonctions du"
                             " dictionnaire sont proposées.").format(hote=host)
            except Exception as e:                # réponse inattendue : pas de « chargement… » sans fin
                log.exception("liste d'X-Plane illisible")
                commandes, datarefs = [], []
                msg = tr("Liste d'X-Plane illisible ({erreur}) : seules les fonctions du dictionnaire"
                         " sont proposées.").format(erreur=e)
            try:
                cat = Catalogue.construire(cockpit.dictionary if cockpit else None, commandes,
                                           datarefs)
            except Exception as e:
                log.exception("catalogue impossible à construire")
                cat = Catalogue.construire(None, [], [])
                msg = tr("Catalogue incomplet ({erreur}), voir le journal.").format(erreur=e)
            self._arrivee.catalogue.emit(cat, msg)

        threading.Thread(target=lire, daemon=True).start()

    def _catalogue_pret(self, cat, msg):
        if msg and getattr(self, "_xplane_ok", False):
            return                       # X-Plane déjà lu : un échec plus tard n'y change rien
        self.catalogue = cat
        self._xplane_ok = not msg
        if msg:                          # X-Plane absent (ou l'avion en chargement) : réessayer
            self.xplane_absent.regler(html.escape(tr("{message} Nouvel essai toutes les 5"
                                                     " secondes…").format(message=msg)))
            if self.isVisible():
                self._catalogue_timer.start()
        else:
            self.xplane_absent.regler("")
        if self.pages.currentIndex() == 1:
            self._suivre_commandes()
            self._ecoute_timer.start()
            self._suggerer()                     # le catalogue arrive après l'étape 2
        n = {k: sum(1 for e in cat.elements if e.kind == k) for k in (FONCTION, COMMANDE, DATAREF)}
        if not msg:
            self.source.setText(tr("{fonctions} fonctions du dictionnaire, {commandes} commandes et"
                                   " {datarefs} datarefs de l'avion chargé. Cliquez la commande"
                                   " dans le cockpit d'X-Plane : elle apparaît en tête.").format(
                                       fonctions=n[FONCTION], commandes=n[COMMANDE],
                                       datarefs=n[DATAREF]))
        self._chercher()

    def _origines(self):
        return {o for o, case in self.origines.items() if case.isChecked()}

    def _filtre_change(self, _on=None):
        self.settings.setValue("assistant/origines", sorted(self._origines()))
        self._chercher()

    def _chercher(self):
        """Refait les listes (recherche, filtre, repérage) en gardant l'élément choisi s'il y
        est encore : ses valeurs, déjà saisies ou relevées, ne sont pas perdues."""
        avant = self.cible
        listes = (self.bouge_liste, self.resultats)
        for liste in listes:
            liste.blockSignals(True)
        garde = None
        try:
            self._remplir_bouges()
            self._remplir()
            for liste in listes:
                r = next((r for r in range(liste.count()) if avant is not None and getattr(
                    liste.item(r).data(Qt.UserRole), "name", None) == avant.name), None)
                if r is not None and garde is None:
                    liste.setCurrentRow(r)
                    garde = liste
        finally:
            for liste in listes:
                liste.blockSignals(False)
        if garde is None and avant is not None:
            self._choisir(None)                      # plus dans les listes

    def _choix_dans(self, liste, item):
        """Un choix dans une liste (ce qui a bougé, ou les résultats) efface celui de l'autre."""
        if item is None:
            return
        autre = self.resultats if liste is self.bouge_liste else self.bouge_liste
        autre.blockSignals(True)
        autre.setCurrentRow(-1)
        autre.clearSelection()
        autre.blockSignals(False)
        self._choisir(item)

    def _remplir_bouges(self):
        self.bouge_liste.clear()
        if self.catalogue is None or self.detection is None or not self.reperage.recents:
            self.bouge_titre.hide()
            self.bouge_liste.hide()
            return
        accepte = acceptables(self.detection.kind)
        datarefs = {e.name: e for e in self.catalogue.elements if e.kind == DATAREF}
        commandes = {e.name: e for e in self.catalogue.elements if e.kind == COMMANDE}
        for ref in self.reperage.recents:
            if isinstance(ref, tuple):               # commande cliquée dans le cockpit
                e = commandes.get(ref[1])
                if e is None:
                    continue
                n = self.reperage.clics.get(ref[1], 1)
                quoi = (tr("cliquée dans le cockpit ({n} fois)").format(n=n) if n > 1
                        else tr("cliquée dans le cockpit"))
                refus = "   — " + tr("ne convient pas à un {sorte}").format(
                    sorte=_affiche(SORTES, self.detection.kind))
            else:
                e = datarefs.get(ref)
                if e is None:
                    continue
                avant, apres = self.reperage.bouges[ref]
                quoi = tr("a bougé, revenu à {valeur}").format(valeur=_court(apres)) \
                    if avant == apres else \
                    tr("a bougé ({avant} → {apres})").format(avant=_court(avant),
                                                            apres=_court(apres))
                refus = "   — " + tr("lecture seule : ne peut pas être écrit")
            item = QListWidgetItem(f"★ {quoi}   ·   {e.name}   [{_origine(e)}]"
                                   + ("" if accepte(e) else refus))
            item.setData(Qt.UserRole, e)
            item.setData(ROLE_NOTE, "★ " + quoi)
            item.setData(ROLE_ORIGINE, _origine(e))
            if not accepte(e):
                item.setData(ROLE_REFUS, refus.strip(" —"))
            self.bouge_liste.addItem(item)
        n = self.bouge_liste.count()
        haut = self.bouge_liste.sizeHintForRow(0) if n else 20
        self.bouge_liste.setFixedHeight(min(max(n, 1), 5) * haut + 6)
        self.bouge_titre.setVisible(bool(n))
        self.bouge_liste.setVisible(bool(n))

    def _remplir(self):
        self.resultats.clear()
        self.compte.clear()
        if self.catalogue is None or self.detection is None:
            return
        texte = self.recherche.text()
        accepte = acceptables(self.detection.kind)
        tous = self.catalogue.rechercher(texte, accepte, limite=None, origines=self._origines())
        found = tous[:AFFICHES]
        colle = self.catalogue.exact(texte)          # nom complet collé : en tête, quoi qu'il soit
        if colle is not None:
            found = [colle] + [e for e in found if e is not colle]
            if not accepte(colle):
                refus = tr("ne convient pas à un {sorte}").format(
                    sorte=_affiche(SORTES, self.detection.kind)) \
                    + (" " + tr("(lecture seule)") if colle.kind == DATAREF
                       and not colle.writable else "")
                item = QListWidgetItem(f"{colle.name}   [{_origine(colle)}]   —   {refus}")
                item.setData(Qt.UserRole, colle)
                item.setData(ROLE_REFUS, refus)
                item.setFlags(Qt.NoItemFlags)
                self.resultats.addItem(item)
                found = found[1:]
        if len(tous) > AFFICHES:
            self.compte.setText(tr("{n} premiers résultats sur {total} : précisez la recherche.").format(
                n=AFFICHES, total=len(tous)))
        elif tous:
            self.compte.setText(tr("{n} résultat(s).").format(n=len(tous)))
        cachees = set(ORIGINES) - self._origines()
        if cachees:
            self.compte.setText((self.compte.text() + " " if self.compte.text() else "")
                                + tr("Cachés : {liste}.").format(liste=", ".join(
                                    _affiche(ORIGINES_AFFICHEES, o) for o in sorted(cachees))))
        self._trouves = found
        # ce qui a bougé est épinglé au-dessus (_remplir_bouges) : pas en double ici
        found = [e for e in found if not (e.kind == DATAREF and self.reperage.a_bouge(e.name))
                 and not (e.kind == COMMANDE and self.reperage.commande_cliquee(e.name))]
        for e in found[:AFFICHES + 1]:
            texte = (f"{e.description}   ·   {e.name}" if e.description else e.name) \
                + f"   [{_origine(e)}]"
            item = QListWidgetItem(texte)
            item.setData(ROLE_ORIGINE, _origine(e))
            item.setToolTip({PEPIT: tr("Fonction du dictionnaire de Pepit : branchement déjà vérifié"),
                             AVION: tr("Propre à l'avion chargé (sa logique à lui)"),
                             XPLANE: tr("Générique d'X-Plane : peut rester sans effet sur un"
                                        " avion qui a sa propre logique")}[e.origine])
            item.setData(Qt.UserRole, e)
            self.resultats.addItem(item)
        if not found and self.recherche.text().strip():
            self.resultats.addItem(tr("Rien trouvé : essayez d'autres mots (en anglais pour X-Plane)."))
