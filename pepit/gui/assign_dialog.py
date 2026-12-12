"""Assistant « Assigner une commande » de la page Cartes : on actionne une commande du
cockpit, on choisit ce qu'elle fait dans X-Plane, Pepit écrit le YAML.

L'affichage seulement : la reconnaissance (logic/learn.py), la recherche
(logic/catalogue.py) et l'écriture (logic/assign.py) sont ailleurs.
"""

import logging
import os
import threading
import time
from dataclasses import replace

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
                               QFormLayout,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QRadioButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..logic import assign
from ..logic.catalogue import (AVION, COMMANDE, DATAREF, FONCTION, ORIGINES, PEPIT, XPLANE,
                               Catalogue, acceptables, est_bascule)
from ..logic.learn import Learner
from ..logic.sim_controls import cadence
from ..sim import xplane_catalog
from ..sim.adresse import est_locale
from ..sim.xplane_web import XPlaneCommandes, XPlaneWeb

log = logging.getLogger(__name__)

REPERAGE_MAX = 60        # datarefs suivis au plus pendant un repérage (jamais tout l'avion)
CALAGE = 1.5             # s : au début du repérage, ce qui bouge tout seul (mesures) est écarté

CONSIGNES = {
    None: "Actionnez la commande du cockpit à assigner.",
    "interrupteur": "Interrupteur : basculez-le, puis dites dans quelle position il est (ON ou OFF).",
    "poussoir": "Poussoir : un appui bref suffit.",
    "encodeur": "Encodeur : tournez de quelques crans vers la droite (sens horaire).",
    "selecteur": "Sélecteur : passez par toutes ses positions, dans l'ordre.",
}
ETIQUETTES = {FONCTION: "fonction", COMMANDE: "commande", DATAREF: "dataref"}
FILTRES = {PEPIT: "Pepit (dictionnaire, vérifié)", AVION: "Avion", XPLANE: "X-Plane (sim/…)"}
AFFICHES = 60            # résultats montrés au plus



def _usb(detected):
    """VID:PID d'une manette USB (toutes « JOYSTICK » : c'est sa puce qui la reconnaît),
    None pour une carte reconnue par son nom."""
    return detected.info.vid_pid if detected.type.key == "joystick" else None


def _commandes(v):
    """Une commande ou une liste de commandes → liste (vide si rien)."""
    if not v:
        return []
    return [v] if isinstance(v, str) else [c for c in v if c]

class _Arrivee(QObject):
    """Résultats des lectures faites dans un fil (liste d'X-Plane, valeur en direct)."""
    catalogue = Signal(object, str)        # Catalogue, message d'erreur
    valeur = Signal(str, object)           # nom, valeur (ou texte d'erreur)
    releve = Signal(object, object)        # champ à remplir, valeur relevée (ou texte d'erreur)


class AssignDialog(QDialog):
    """`view` : la vue de la carte (gui/card_view.CardView) ; `contexte` : ce qu'offre
    l'application (profil, cockpit chargé, X-Plane), voir app/main.AssignContext."""

    def __init__(self, view, contexte, parent=None):
        super().__init__(parent)
        self.view, self.ctx = view, contexte
        d = view.detected
        self.setWindowTitle(f"Assigner une commande — {d.label.split(' (')[0]} [{d.info.usb_port}]")
        self.resize(820, 560)
        self.learner = Learner([v if v is not None else 0 for v in view.state])
        self.detection = None
        self.cible = None
        self.catalogue = None
        self._cmd_vues = {}           # commande cliquée → nombre de clics (étape 2)
        self._arrivee = _Arrivee()
        self._arrivee.catalogue.connect(self._catalogue_pret)
        self._arrivee.valeur.connect(self._valeur_lue)
        self._arrivee.releve.connect(self._releve)
        self.settings = QSettings("pepit", "app")
        self.pages = QStackedWidget()
        lay = QVBoxLayout(self)
        self.titre = QLabel()
        f = self.titre.font()
        f.setPointSize(f.pointSize() + 4)
        f.setBold(True)
        self.titre.setFont(f)
        lay.addWidget(self.titre)
        lay.addWidget(self.pages, 1)
        boutons = QHBoxLayout()
        self.precedent = QPushButton("Précédent")
        self.suivant = QPushButton("Suivant")
        fermer = QPushButton("Fermer")
        self.precedent.clicked.connect(lambda: self._aller(self.pages.currentIndex() - 1))
        self.suivant.clicked.connect(lambda: self._aller(self.pages.currentIndex() + 1))
        fermer.clicked.connect(self.close)
        boutons.addWidget(fermer)
        boutons.addStretch()
        boutons.addWidget(self.precedent)
        boutons.addWidget(self.suivant)
        lay.addLayout(boutons)
        self.pages.addWidget(self._page_geste())
        self.pages.addWidget(self._page_cible())
        self.pages.addWidget(self._page_fin())
        view.input_seen.connect(self._entree)
        self._valeur_timer = QTimer(self, interval=700, timeout=self._lire_valeur)
        self._charger_catalogue()
        self._aller(0)

    # ------------------------------------------------------------ navigation
    def _aller(self, n):
        n = max(0, min(n, self.pages.count() - 1))
        if n == 2 and not self._preparer_fin():
            return
        if n == 0:
            self._recommencer()                      # une nouvelle commande à reconnaître
        if n == 1:
            self._suivre_commandes()
            self._remplir_modes()
            self._ecoute_timer.start()               # les valeurs de la recherche
        else:
            self._arreter_commandes()
            self._arreter_suivi()                    # l'écoute ne survit pas à l'étape 2
        self.pages.setCurrentIndex(n)
        self.titre.setText(["1. Actionnez la commande", "2. Que doit-elle faire dans X-Plane ?",
                            "3. Vérifier et enregistrer"][n])
        self.precedent.setEnabled(n > 0)
        self.suivant.setVisible(n < 2)
        self._etat_suivant()
        if n == 1:
            self.recherche.setFocus()
            self._chercher()

    def _etat_suivant(self):
        n = self.pages.currentIndex()
        libre = self.detection is not None and not self._conflits(None if n == 0 else "choisi")
        self.suivant.setEnabled((n == 0 and libre) or (n == 1 and self.cible is not None
                                                       and libre))

    def _conflits(self, mode="choisi"):
        """Commandes écrites à la main qui lisent déjà ces entrées : à l'étape 1 (mode
        None), celles qui les lisent dans tous les modes ; à l'étape 2, celles qui les
        lisent dans le mode choisi. [(entrée, « instrument.commande »)]"""
        cockpit = self.ctx.cockpit() if self.ctx else None
        cid = self._carte()
        if cockpit is None or cid is None or self.detection is None:
            return []
        voulu = self._mode_choisi() if mode == "choisi" else "*"
        voulus = None if voulu is None else ({voulu} if voulu != "*" else None)
        modes = assign.modes_de_la_carte(cockpit, cid)
        tous = set(modes.modes) if modes is not None else set()
        out = []
        for i in self.detection.inputs:
            for qui, quand in assign.occupants(cockpit, cid).get(i, []):
                if qui.startswith("assignations_"):
                    continue                          # l'assistant remplace les siennes
                if mode is None and quand is not None and set(quand) != tous:
                    continue                          # prise dans certains modes : à l'étape 2
                if assign.se_chevauchent(quand, voulus):
                    out.append((i, qui))
        return out

    def _mode_choisi(self):
        """Le mode choisi à l'étape 2 (carte à modes), ou None (tous les modes)."""
        box = getattr(self, "mode_box", None)
        return box.currentData() if box is not None and getattr(self, "_avec_modes", False) \
            else None

    def closeEvent(self, event):
        self._valeur_timer.stop()
        self._catalogue_timer.stop()
        self._ecoute_timer.stop()
        self._arreter_suivi()
        self._arreter_commandes()
        try:
            self.view.input_seen.disconnect(self._entree)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(event)

    # ------------------------------------------------------------ 1. le geste
    def _page_geste(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.profil_info = QLabel()                  # dans quel profil l'assistant écrit
        self.profil_info.setWordWrap(True)
        lay.addWidget(self.profil_info)
        self.consigne = QLabel(CONSIGNES[None] + "\n\n" + "\n".join(
            v for k, v in CONSIGNES.items() if k))
        self.consigne.setWordWrap(True)
        lay.addWidget(self.consigne)
        self.reconnu = QLabel("En attente…")
        self.reconnu.setWordWrap(True)
        f = self.reconnu.font()
        f.setPointSize(f.pointSize() + 6)
        f.setBold(True)
        self.reconnu.setFont(f)
        self.reconnu.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.reconnu, 1)
        # interrupteur ou poussoir : la durée ne suffit pas toujours (un interrupteur basculé
        # puis remis vite ressemble à un appui) ; on peut corriger
        self.type_choix = QWidget()
        tl = QHBoxLayout(self.type_choix)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(QLabel("C'est :"))
        self.type_inter = QRadioButton("un interrupteur (il reste dans sa position)")
        self.type_pous = QRadioButton("un poussoir (il revient seul)")
        groupe_type = QButtonGroup(self.type_choix)
        for b in (self.type_inter, self.type_pous):
            groupe_type.addButton(b)
            tl.addWidget(b)
        tl.addStretch()
        self.type_inter.toggled.connect(self._type_corrige)
        self.type_choix.hide()
        lay.addWidget(self.type_choix)
        # interrupteur : sa position actuelle, pour ne pas inverser ON et OFF
        self.position = QWidget()
        pl = QHBoxLayout(self.position)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(QLabel("Dans quelle position est-il maintenant ?"))
        self.pos_on, self.pos_off = QRadioButton("ON"), QRadioButton("OFF")
        self.pos_on.setChecked(True)
        groupe = QButtonGroup(self.position)
        for b in (self.pos_on, self.pos_off):
            groupe.addButton(b)
            pl.addWidget(b)
        pl.addStretch()
        self.position.hide()
        lay.addWidget(self.position)
        self.avertissement = QLabel()
        self.avertissement.setWordWrap(True)
        self.avertissement.setStyleSheet("color:#e0a030; font-weight:bold;")
        lay.addWidget(self.avertissement)
        self.supprimer_btn = QPushButton("Supprimer cette affectation")
        self.supprimer_btn.setToolTip("Retire de assignations.yaml la commande que l'assistant"
                                      " avait mise sur cette entrée, et recharge le profil")
        self.supprimer_btn.clicked.connect(self._supprimer)
        self.supprimer_btn.hide()
        lay.addWidget(self.supprimer_btn, 0, Qt.AlignLeft)
        again = QPushButton("Recommencer")
        again.clicked.connect(self._recommencer)
        lay.addWidget(again, 0, Qt.AlignLeft)
        return w

    def _profil_texte(self):
        """« Profil : ma-radio » ; avertit si ce n'est pas le profil de l'avion chargé."""
        if not self.ctx:
            return ""
        nom = os.path.basename(os.path.normpath(self.ctx.profile_path()))
        cockpit = self.ctx.cockpit()
        declares = (cockpit.sim or {}).get("aircraft", ()) if cockpit else ()
        avion = self.ctx.aircraft() if hasattr(self.ctx, "aircraft") else ""
        texte = f"La commande sera enregistrée dans le profil <b>{nom}</b>."
        if avion and declares and avion not in declares:
            texte += (f" <span style='color:#e0a030'>X-Plane a chargé le {avion}, mais ce profil"
                      f" est celui du {', '.join(declares)}.</span>")
        elif avion and not declares:
            texte += (f" <span style='color:#e0a030'>Ce profil ne déclare pas d'avion ; X-Plane a"
                      f" chargé le {avion}. Pour un profil propre au {avion} : page Simulateur,"
                      f" « Créer le profil du {avion} ».</span>")
        return texte

    def _type_corrige(self, _on=None):
        """L'utilisateur corrige : interrupteur ou poussoir."""
        if self.detection is None or self.detection.kind not in ("interrupteur", "poussoir"):
            return
        kind = "interrupteur" if self.type_inter.isChecked() else "poussoir"
        self._type_force = kind
        if kind == self.detection.kind:
            return
        self.detection = replace(self.detection, kind=kind, message="")
        self.reconnu.setText(self.detection.describe().capitalize())
        self.position.setVisible(kind == "interrupteur")

    def _recommencer(self):
        self.profil_info.setText(self._profil_texte())
        if hasattr(self, "type_choix"):
            self.type_choix.hide()
        self._type_force = None
        if hasattr(self, "en_plus"):
            self._vider_en_plus()
        self.learner.reset([v if v is not None else 0 for v in self.view.state])
        self.detection = None
        self.reconnu.setText("En attente…")
        self.avertissement.clear()
        self.supprimer_btn.hide()
        self.position.hide()
        self.pos_on.setChecked(True)
        # une nouvelle commande : ce qui avait bougé pour la précédente est oublié
        self._bouges, self._vus, self._depart = {}, {}, {}
        self._recents = []
        self._etat_suivant()

    def _entree(self, index, value, t):
        if self.pages.currentIndex() != 0:
            return
        self.learner.feed(index, value, t)
        self.detection = self.learner.result()
        if self.detection is None:
            return
        force = getattr(self, "_type_force", None)   # choix de l'utilisateur : il reste
        if force and self.detection.kind in ("interrupteur", "poussoir") \
                and self.detection.kind != force:
            self.detection = replace(self.detection, kind=force, message="")
        self.reconnu.setText(self.detection.describe().capitalize())
        self.position.setVisible(self.detection.kind == "interrupteur")
        simple = self.detection.kind in ("interrupteur", "poussoir")
        self.type_choix.setVisible(simple)
        if simple:
            bouton = self.type_inter if self.detection.kind == "interrupteur" else self.type_pous
            bouton.blockSignals(True)
            bouton.setChecked(True)
            bouton.blockSignals(False)
        notes = [self.detection.message] if self.detection.message else []
        prises = self._entrees_prises()
        self._miennes = self._affectations()
        details = self._details()
        if self._miennes:
            notes.append("Déjà affectée par l'assistant : " + "; ".join(
                f"{n} → {details.get(('assignations.yaml', n), '?')}" for _i, n in self._miennes)
                + ". En continuant, la nouvelle affectation la remplacera.")
        bloquants = self._conflits(None)
        if bloquants:
            notes.append("Utilisée dans un fichier du profil écrit à la main : " + "; ".join(
                f"entrée {i} : {qui} → {details.get(qui, '?')}" for i, qui in bloquants)
                + ". L'assistant ne peut pas l'assigner ; modifiez ce fichier.")
        elif any(not qui.startswith("assignations_") for qui in prises.values()):
            notes.append("Cette entrée sert déjà dans certains modes de la carte : à l'étape"
                         " suivante, choisissez un mode où elle est libre.")
        self.avertissement.setText("\n".join(notes))
        self.supprimer_btn.setVisible(bool(self._miennes))
        self._etat_suivant()

    def _details(self):
        """Ce que font les commandes de la carte (commandes X-Plane, datarefs), par
        (fichier, nom) pour celles de l'assistant et par « instrument.nom » pour toutes."""
        cid = self._carte()
        if cid is None or not self.ctx:
            return {}
        out = {}
        for l in assign.liste(self.ctx.profile_path(), cid, self.ctx.cockpit()):
            texte = f"{l.resume} ({l.fichier})"
            out[(l.fichier, l.nom)] = texte
            out[f"{l.instrument}.{l.nom}"] = texte
        return out

    def _carte(self):
        """Nom de la carte dans config/materiel.yaml (toutes les cartes), ou None."""
        if not self.ctx:
            return None
        d = self.view.detected
        return assign.carte_du_materiel(self.ctx.materiel_path(), d.info.product, d.info.usb_port,
                                        _usb(d))

    def _affectations(self):
        cid = self._carte()
        if cid is None or self.detection is None:
            return []
        return assign.assignations(self.ctx.profile_path(), self.detection.inputs, cid)

    def _supprimer(self):
        noms = []
        for iid, nom in self._affectations():
            if assign.supprimer(self.ctx.profile_path(), iid, nom):
                noms.append(nom)
        self.ctx.reload()
        self._recommencer()
        self.avertissement.setText(f"Supprimée : {', '.join(noms)}. Le profil est rechargé."
                                   if noms else "Rien à supprimer.")

    def _entrees_prises(self):
        cockpit = self.ctx.cockpit() if self.ctx else None
        if cockpit is None or self.detection is None:
            return {}
        cid = self._carte()
        if cid is None:
            return {}
        utilisees = assign.entrees_utilisees(cockpit, cid)
        return {i: utilisees[i] for i in self.detection.inputs if i in utilisees}

    # ------------------------------------------------------------ 2. la cible
    def _page_cible(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Mots-clés : « landing light », « transpondeur », « beacon »…")
        self._recherche_timer = QTimer(self, singleShot=True, interval=250, timeout=self._chercher)
        self.recherche.textChanged.connect(lambda _t: self._recherche_timer.start())
        self.recherche.setToolTip("Les commandes cliquées dans le cockpit d'X-Plane apparaissent"
                                  " toutes seules. Les valeurs (datarefs) de la recherche sont"
                                  " écoutées, 60 au plus : celles qui bougent quand on actionne"
                                  " la commande à la souris passent en tête.")
        # écoute des valeurs : relancée quand la recherche change (quand on s'arrête de taper)
        self._ecoute_timer = QTimer(self, singleShot=True, interval=800, timeout=self._ecouter)
        self.recherche.textChanged.connect(lambda _t: self._ecoute_timer.start())
        lay.addWidget(self.recherche)
        # X-Plane absent à l'ouverture : dit clairement, et nouvel essai toutes les 5 s
        self.xplane_absent = QLabel()
        self.xplane_absent.setWordWrap(True)
        self.xplane_absent.setStyleSheet("color:#e0a030; font-weight:bold;")
        self.xplane_absent.hide()
        lay.addWidget(self.xplane_absent)
        self._catalogue_timer = QTimer(self, singleShot=True, interval=5000,
                                       timeout=self._charger_catalogue)
        filtres = QHBoxLayout()
        filtres.addWidget(QLabel("Montrer :"))
        gardees = self.settings.value("assistant/origines", list(ORIGINES))
        gardees = [gardees] if isinstance(gardees, str) else list(gardees or [])
        self.origines = {}
        for o in ORIGINES:
            case = QCheckBox(FILTRES[o])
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
        ml.addWidget(QLabel("Dans le mode :"))
        self.mode_box = QComboBox()
        self.mode_box.currentIndexChanged.connect(lambda _i: self._mode_change())
        ml.addWidget(self.mode_box)
        self.mode_note = QLabel()
        self.mode_note.setStyleSheet("color:#e0a030;")
        ml.addWidget(self.mode_note, 1)
        self.mode_ligne.hide()
        lay.addWidget(self.mode_ligne)
        self._suivi = None            # XPlaneWeb pendant un repérage
        self._cmd_suivi = None        # XPlaneCommandes pendant l'étape 2 : commandes cliquées
        self._cmd_timer = QTimer(self, interval=200, timeout=self._cmd_poll)
        self._depart, self._bouges = {}, {}
        self._suivi_timer = QTimer(self, interval=200, timeout=self._suivi_poll)
        self.source = QLabel("Lecture de la liste d'X-Plane…")
        self.source.setStyleSheet("color:#999;")
        self.source.setWordWrap(True)            # une longue explication ne doit pas élargir la fenêtre
        lay.addWidget(self.source)
        # repérage : ce qui a bougé, épinglé au-dessus des résultats (le plus récent en haut)
        self.bouge_titre = QLabel("<b>Ce qui a bougé dans le cockpit 3D</b> (le plus récent en haut) :")
        self.bouge_liste = QListWidget()
        self.bouge_liste.currentItemChanged.connect(
            lambda item, _p: self._choix_dans(self.bouge_liste, item))
        self.bouge_titre.hide()
        self.bouge_liste.hide()
        lay.addWidget(self.bouge_titre)
        lay.addWidget(self.bouge_liste)
        self._recents = []            # ce qui a bougé, le dernier en tête : un dataref (nom), ou
        #                               ("cmd", nom) pour une commande cliquée dans le cockpit
        self.resultats = QListWidget()
        self.resultats.currentItemChanged.connect(
            lambda item, _p: self._choix_dans(self.resultats, item))
        lay.addWidget(self.resultats, 1)
        self.compte = QLabel()
        self.compte.setStyleSheet("color:#999;")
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
        self.plus_btn = QPushButton("Ajouter une autre commande")
        self.plus_btn.setToolTip("Garde la commande choisie et en fait choisir une autre :"
                                 " l'entrée enverra les deux, dans l'ordre (les deux phares sur"
                                 " un seul interrupteur)")
        self.plus_btn.clicked.connect(self._ajouter_commande)
        self.plus_effacer = QPushButton("Retirer les commandes ajoutées")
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
        self.mode_box.addItem("tous les modes", None)
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(modes.value)))
        self.mode_box.blockSignals(False)
        self._mode_change()

    def _mode_change(self):
        conflits = self._conflits("choisi")
        self.mode_note.setText(("Déjà prise dans ce mode par " + ", ".join(
            f"{qui} (entrée {i})" for i, qui in conflits) + " : choisissez un autre mode.")
            if conflits else "")
        self._etat_suivant()

    # ------------------------------------------------------------ plusieurs commandes
    def _entree_en_plus(self):
        """(la commande choisie et sa paire, telle que construire() l'attend dans en_plus,
        ou None ; la raison quand elle ne peut pas s'ajouter à d'autres)."""
        e, d = self.cible, self.detection
        if e is None or d is None:
            return None, "Choisissez d'abord une commande."
        if not e.is_command or e.is_switch_function:
            return None, ("Seules des commandes X-Plane peuvent s'enchaîner, pas une valeur"
                          " écrite ni une fonction d'interrupteur du dictionnaire.")
        o = self._lire_options()
        if d.kind == "poussoir":
            return {"commande": e.name}, ""
        if d.kind == "interrupteur":
            if not o.get("commande_off") and (o.get("etat") or est_bascule(e.name)):
                return None, (f"« {e.name.rsplit('/', 1)[-1]} » est une bascule sans paire ON /"
                              " OFF : elle ne s'enchaîne pas. Mettez une commande dans"
                              " « Commande pour OFF » (une paire …_on / …_off), ou choisissez"
                              " une commande qui a sa paire.")
            return {"commande_on": o.get("commande_on") or e.name,
                    "commande_off": o.get("commande_off")}, ""
        if d.kind == "encodeur":
            if not o.get("commande_moins"):
                return None, "Remplissez d'abord la commande du sens inverse."
            return {"commande_plus": o.get("commande_plus") or e.name,
                    "commande_moins": o["commande_moins"]}, ""
        return None, "Un sélecteur écrit une valeur : une seule par position."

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
            self.plus_info.setText("<b>Déjà choisies</b> (envoyées avant celle-ci, dans"
                                   " l'ordre) : " + " ; ".join(noms)
                                   + ". Choisissez la suivante, ou « Suivant ».")
        else:
            self.plus_info.setText("")

    def _ajouter_commande(self):
        entree, raison = self._entree_en_plus()
        if entree is None:
            self.plus_info.setText(f"<span style='color:#e0a030'>{raison}</span>")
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
                    msg = (f"X-Plane ne répond pas ({e}) : seules les fonctions du dictionnaire"
                           " sont proposées.")
                else:                    # l'API web d'X-Plane n'écoute que sa machine
                    msg = (f"X-Plane tourne sur une autre machine ({host}) : sa liste de"
                           " commandes n'est lisible que de là-bas. Seules les fonctions du"
                           " dictionnaire sont proposées.")
            except Exception as e:                # réponse inattendue : pas de « chargement… » sans fin
                log.exception("liste d'X-Plane illisible")
                commandes, datarefs = [], []
                msg = (f"Liste d'X-Plane illisible ({e}) : seules les fonctions du dictionnaire"
                       " sont proposées.")
            try:
                cat = Catalogue.construire(cockpit.dictionary if cockpit else None, commandes,
                                           datarefs)
            except Exception as e:
                log.exception("catalogue impossible à construire")
                cat = Catalogue.construire(None, [], [])
                msg = f"Catalogue incomplet ({e}), voir le journal."
            self._arrivee.catalogue.emit(cat, msg)

        threading.Thread(target=lire, daemon=True).start()

    def _catalogue_pret(self, cat, msg):
        if msg and getattr(self, "_xplane_ok", False):
            return                       # X-Plane déjà lu : un échec plus tard n'y change rien
        self.catalogue = cat
        self._xplane_ok = not msg
        if msg:                          # X-Plane absent (ou l'avion en chargement) : réessayer
            self.xplane_absent.setText(f"{msg} Nouvel essai toutes les 5 secondes…")
            self.xplane_absent.show()
            if self.isVisible():
                self._catalogue_timer.start()
        else:
            self.xplane_absent.hide()
        if self.pages.currentIndex() == 1:
            self._suivre_commandes()
            self._ecoute_timer.start()
        n = {k: sum(1 for e in cat.elements if e.kind == k) for k in (FONCTION, COMMANDE, DATAREF)}
        if not msg:
            self.source.setText(f"{n[FONCTION]} fonctions du dictionnaire, {n[COMMANDE]} commandes"
                                f" et {n[DATAREF]} datarefs de l'avion chargé. Cliquez la commande"
                                " dans le cockpit d'X-Plane : elle apparaît en tête.")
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
        if self.catalogue is None or self.detection is None or not self._recents:
            self.bouge_titre.hide()
            self.bouge_liste.hide()
            return
        accepte = acceptables(self.detection.kind)
        datarefs = {e.name: e for e in self.catalogue.elements if e.kind == DATAREF}
        commandes = {e.name: e for e in self.catalogue.elements if e.kind == COMMANDE}
        for ref in self._recents:
            if isinstance(ref, tuple):               # commande cliquée dans le cockpit
                e = commandes.get(ref[1])
                if e is None:
                    continue
                n = self._cmd_vues.get(ref[1], 1)
                quoi = "cliquée dans le cockpit" + (f" ({n} fois)" if n > 1 else "")
                refus = f"   — ne convient pas à un {self.detection.kind}"
            else:
                e = datarefs.get(ref)
                if e is None:
                    continue
                avant, apres = self._bouges[ref]
                quoi = f"a bougé, revenu à {_court(apres)}" if avant == apres else \
                    f"a bougé ({_court(avant)} → {_court(apres)})"
                refus = "   — lecture seule : ne peut pas être écrit"
            item = QListWidgetItem(f"★ {quoi}   ·   {e.name}   [{e.origine} · {ETIQUETTES[e.kind]}]"
                                   + ("" if accepte(e) else refus))
            item.setData(Qt.UserRole, e)
            f = item.font()
            f.setBold(True)
            item.setFont(f)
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
                item = QListWidgetItem(f"{colle.name}   [{colle.origine} · {ETIQUETTES[colle.kind]}]"
                                       f"   —   ne convient pas à un {self.detection.kind}"
                                       + (" (lecture seule)" if colle.kind == DATAREF
                                          and not colle.writable else ""))
                item.setFlags(Qt.NoItemFlags)
                self.resultats.addItem(item)
                found = found[1:]
        if len(tous) > AFFICHES:
            self.compte.setText(f"{AFFICHES} premiers résultats sur {len(tous)} : précisez la recherche.")
        elif tous:
            self.compte.setText(f"{len(tous)} résultat(s).")
        cachees = set(ORIGINES) - self._origines()
        if cachees:
            self.compte.setText((self.compte.text() + " " if self.compte.text() else "")
                                + "Cachés : " + ", ".join(sorted(cachees)) + ".")
        self._trouves = found
        # ce qui a bougé est épinglé au-dessus (_remplir_bouges) : pas en double ici
        found = [e for e in found if not (e.kind == DATAREF and e.name in self._bouges)
                 and not (e.kind == COMMANDE and ("cmd", e.name) in self._recents)]
        for e in found[:AFFICHES + 1]:
            texte = (f"{e.description}   ·   {e.name}" if e.description else e.name) \
                + f"   [{e.origine} · {ETIQUETTES[e.kind]}]"
            item = QListWidgetItem(texte)
            item.setToolTip({PEPIT: "Fonction du dictionnaire de Pepit : branchement déjà vérifié",
                             AVION: "Propre à l'avion chargé (sa logique à lui)",
                             XPLANE: "Générique d'X-Plane : peut rester sans effet sur un avion"
                                     " qui a sa propre logique"}[e.origine])
            item.setData(Qt.UserRole, e)
            self.resultats.addItem(item)
        if not found and self.recherche.text().strip():
            self.resultats.addItem("Rien trouvé : essayez d'autres mots (en anglais pour X-Plane).")

    # ------------------------------------------------------------ écoute des valeurs
    def _ecouter(self):
        """Étape 2 : écoute les datarefs de la recherche (60 au plus, jamais tout l'avion) ;
        ceux qui bougent quand on actionne la commande dans le cockpit 3D passent en tête.
        Relancée quand la recherche change ; ce qui a déjà bougé reste affiché."""
        if self.pages.currentIndex() != 1 or not getattr(self, "_xplane_ok", False):
            self._arreter_suivi()
            return
        refs = []                     # tous les datarefs de la recherche, quel que soit le type
        tous = self.catalogue.rechercher(self.recherche.text(), None, limite=1000,
                                         origines=self._origines()) if self.catalogue else []
        for e in tous:
            ref = self._dataref_de(e)
            if ref and ref not in refs:
                refs.append(ref)
        # ceux de l'avion d'abord (on clique presque toujours une commande de l'avion), puis
        # ceux d'X-Plane (sim/…), nombreux et aux noms courts, qui passaient devant
        refs.sort(key=lambda r: r.startswith("sim/"))
        self._nb_refs = len(refs)
        if not refs:
            self._arreter_suivi()
            self.source.setText("Cliquez la commande dans le cockpit d'X-Plane : elle apparaît en"
                                " tête. Sans commande (un interrupteur qui ne fait que changer une"
                                " valeur), tapez un ou deux mots du bouton en anglais (« fuel"
                                " pump », « beacon ») : Pepit écoute ces valeurs, et celle qui"
                                " bouge s'affiche en tête.")
            return
        refs = refs[:REPERAGE_MAX]
        if self._suivi is not None and self._suivi.names == refs:
            return                                   # mêmes valeurs : l'écoute continue
        self._arreter_suivi()
        host, port = self.ctx.web_address() if self.ctx else ("127.0.0.1", 8086)
        self._suivi = XPlaneWeb(host, port)
        for ref in refs:
            self._suivi.subscribe(ref)
        self._suivi.start()
        # nouvelle référence de départ ; ce qui a déjà bougé reste affiché (_bouges, _recents)
        self._depart, self._bruit = {}, set()
        self._vus = getattr(self, "_vus", {})
        self._calage, self._calage_annonce = None, False      # fin du calage, dès les premières valeurs
        self._suivi_timer.start()
        trop = f" (les {REPERAGE_MAX} premiers sur {self._nb_refs} : précisez la recherche)" \
            if self._nb_refs > REPERAGE_MAX else ""
        self.source.setText(f"Écoute de {len(refs)} valeurs de la recherche{trop}…")

    def _suivi_poll(self):
        if self._suivi is None:
            return
        changes = self._suivi.poll()
        bouge = False
        maintenant = time.monotonic()
        if changes and self._calage is None:
            self._calage = maintenant + CALAGE
        calage = self._calage is not None and maintenant < self._calage
        for ref, v in changes.items():
            if ref not in self._depart:
                self._depart[ref] = v                    # première valeur : la référence
            elif calage:                                 # bouge tout seul (température,
                self._bruit.add(ref)                     # carburant…) : écarté
                self._depart[ref] = v
            elif ref not in self._bruit:  # X-Plane n'envoie que ce qui change : il a bougé,
                bouge = True                             # même s'il est revenu (ressort)
                self._bouges[ref] = (self._depart[ref], v)
                if ref in self._recents:
                    self._recents.remove(ref)
                self._recents.insert(0, ref)             # le dernier qui a bougé en tête
                vus = self._vus.setdefault(ref, [])
                if v not in vus:
                    vus.append(v)
        if self._calage is not None and not calage and not getattr(self, "_calage_annonce", False):
            self._calage_annonce = True
            ecartes = f" ({len(self._bruit)} écartés : ils bougent tout seuls)" if self._bruit else ""
            trop = f" (les {REPERAGE_MAX} premières sur {self._nb_refs} : précisez la" \
                " recherche)" if self._nb_refs > REPERAGE_MAX else ""
            self.source.setText(f"À l'écoute de {len(self._suivi.names)} valeurs{trop}{ecartes}."
                                " Actionnez la commande à la souris dans le cockpit d'X-Plane :"
                                " ce qui bouge s'affiche en tête.")
        if self._suivi.error and not self._suivi.connected:
            self.source.setText(f"Écoute des valeurs : X-Plane ne répond pas ({self._suivi.error}).")
        if bouge:
            self._chercher()

    # ------------------------------------------------------------ commandes cliquées
    def _suivre_commandes(self):
        """Étape 2 : suivre les commandes qu'X-Plane active (lecture seule), pour proposer
        celle qu'on vient de cliquer dans le cockpit 3D."""
        if self._cmd_suivi is not None or not getattr(self, "_xplane_ok", False):
            return
        host, port = self.ctx.web_address() if self.ctx else ("127.0.0.1", 8086)
        self._cmd_vues = getattr(self, "_cmd_vues", {})
        self._cmd_suivi = XPlaneCommandes(host, port).start()
        self._cmd_timer.start()

    def _arreter_commandes(self):
        self._cmd_timer.stop()
        if self._cmd_suivi is not None:
            self._cmd_suivi.close()
            self._cmd_suivi = None

    def _cmd_poll(self):
        if self._cmd_suivi is None or self.catalogue is None:
            return
        noms = self._cmd_suivi.poll()
        if not noms:
            return
        for nom in noms:
            cle = ("cmd", nom)
            self._cmd_vues[nom] = self._cmd_vues.get(nom, 0) + 1
            if cle in self._recents:
                self._recents.remove(cle)
            self._recents.insert(0, cle)
        self._chercher()
        dernier = self.catalogue.exact(noms[-1])
        if dernier is not None and dernier.kind == COMMANDE and self.detection is not None \
                and acceptables(self.detection.kind)(dernier):
            for r in range(self.bouge_liste.count()):  # la dernière cliquée est choisie
                if getattr(self.bouge_liste.item(r).data(Qt.UserRole), "name", None) == dernier.name:
                    self.bouge_liste.setCurrentRow(r)
                    break

    def _arreter_suivi(self):
        self._suivi_timer.stop()
        if self._suivi is not None:
            self._suivi.close()
            self._suivi = None

    def _choisir(self, item, _previous=None):
        e = item.data(Qt.UserRole) if item is not None else None
        self.cible = e
        self._etat_suivant()
        self._construire_options()
        self._maj_plus()
        if e is None:
            self.detail.clear()
            self._valeur_timer.stop()
            return
        self.detail.setText(f"<b>{e.name}</b> ({e.origine}, {ETIQUETTES[e.kind]})"
                            + (f"<br>{e.description}" if e.description else ""))
        self._valeur_dataref = self._dataref_de(e)
        if self._valeur_dataref:
            self._lire_valeur()
            self._valeur_timer.start()
        else:
            self._valeur_timer.stop()

    def _dataref_de(self, e):
        if e.kind == DATAREF:
            return e.name
        if e.kind == FONCTION and self.ctx and self.ctx.cockpit():
            entry = self.ctx.cockpit().dictionary.functions.get(e.name, {})
            return entry.get("dataref") or entry.get("etat")
        return None

    def _lire_valeur(self):
        nom = getattr(self, "_valeur_dataref", None)
        if not nom or not self.ctx:
            return
        host, port = self.ctx.web_address()

        def lire():
            try:
                v = xplane_catalog.valeur(nom, host, port)
            except Exception as err:
                if not isinstance(err, OSError):
                    log.exception("valeur de %s illisible", nom)
                v = f"illisible ({err})"
            self._arrivee.valeur.emit(nom, v)

        threading.Thread(target=lire, daemon=True).start()

    def _valeur_lue(self, nom, v):
        if nom == getattr(self, "_valeur_dataref", None) and self.cible is not None:
            base = self.detail.text().split("<br><i>valeur")[0]
            self.detail.setText(f"{base}<br><i>valeur actuelle dans X-Plane : {v}</i>")

    def _construire_options(self):
        while self.options_lay.rowCount():
            self.options_lay.removeRow(0)
        self.champs = {}
        e, d = self.cible, self.detection
        if e is None or d is None:
            return
        ref = self._dataref_de(e)
        seq = self._reperees(ref)
        if seq and (d.kind == "selecteur" or e.is_writable_value):
            note = QLabel("Valeurs vues dans le cockpit 3D pendant l'écoute. Pour vérifier une"
                          " position : mettez la commande du cockpit 3D dans cette position,"
                          " puis « Relever ».")
            note.setWordWrap(True)
            self.options_lay.addRow(note)
        if d.kind == "poussoir" and e.is_writable_value and not e.is_command:
            pre = assign.proposer_valeurs("poussoir", seq)
            for cle, lib in (("valeur_on", "Valeur tant qu'on appuie"), ("valeur_off", "Valeur relâché")):
                ligne, champ = self._champ_valeur(pre[cle], ref)
                self.options_lay.addRow(f"{lib} :", ligne)
                self.champs[cle] = champ
        elif d.kind == "poussoir":
            repete = QCheckBox("Répéter tant que le bouton est enfoncé (trim, compensateur)")
            repete.setChecked("trim" in e.name.lower())
            self.options_lay.addRow(repete)
            self.champs["repeter"] = repete
        elif d.kind == "interrupteur" and e.kind == COMMANDE:
            on, off = self.catalogue.paire(e.name)
            if on is None:                      # bascule sans paire : l'état fait foi
                on = e.name
                note = QLabel(f"« {e.name.rsplit('/', 1)[-1]} » bascule : envoyée seulement tant"
                              " que l'avion n'est pas dans la position de l'interrupteur, d'après"
                              " le dataref d'état ci-dessous.")
                note.setWordWrap(True)
                self.options_lay.addRow(note)
            elif est_bascule(e.name):
                note = QLabel(f"Plutôt que la bascule, la paire {on.rsplit('/', 1)[-1]} /"
                              f" {off.rsplit('/', 1)[-1]} : l'interrupteur et l'avion restent d'accord.")
                note.setWordWrap(True)
                self.options_lay.addRow(note)
            champ_on = QLineEdit(on)
            champ_off = QLineEdit(off or "")
            champ_off.setPlaceholderText("(aucune)")
            self.options_lay.addRow("Commande pour ON :", champ_on)
            self.options_lay.addRow("Commande pour OFF :", champ_off)
            self.champs["commande_on"], self.champs["commande_off"] = champ_on, champ_off
            if not off:
                etat = QLineEdit(self.catalogue.etat_de(e.name) or "")
                etat.setPlaceholderText("dataref d'état (ex. sim/cockpit2/controls/parking_brake_ratio)")
                valeur = QDoubleSpinBox()
                valeur.setRange(-1e6, 1e6)
                valeur.setValue(1)
                self.options_lay.addRow("État lu dans X-Plane :", etat)
                self.options_lay.addRow("Valeur de l'état en ON :", valeur)
                self.champs["etat"], self.champs["etat_on"] = etat, valeur
        elif d.kind == "interrupteur" and e.is_writable_value and not e.is_switch_function:
            pre = assign.proposer_valeurs("interrupteur", seq)
            for cle in ("valeur_on", "valeur_off"):
                ligne, champ = self._champ_valeur(pre[cle], ref)
                self.options_lay.addRow(f"Valeur {'ON' if cle == 'valeur_on' else 'OFF'} :", ligne)
                self.champs[cle] = champ
        elif d.kind == "selecteur":
            grille = QWidget()
            g = QGridLayout(grille)
            g.addWidget(QLabel("Position"), 0, 0)
            g.addWidget(QLabel("Nom"), 0, 1)
            g.addWidget(QLabel("Valeur écrite"), 0, 2)
            vues = assign.proposer_valeurs("selecteur", seq, len(d.positions)) or \
                [k + 1 for k in range(len(d.positions))]
            lignes = [("repos", "OFF", 0)] + [(f"entrée {i}", f"POS{k + 1}", vues[k])
                                              for k, i in enumerate(d.positions)]
            self.champs["positions"] = []
            for r, (qui, lib, val) in enumerate(lignes, 1):
                g.addWidget(QLabel(qui), r, 0)
                nom = QLineEdit(lib)
                ligne, valeur = self._champ_valeur(val, ref)
                g.addWidget(nom, r, 1)
                g.addWidget(ligne, r, 2)
                self.champs["positions"].append((nom, valeur))
            self.options_lay.addRow(grille)
        elif d.kind == "encodeur":
            if e.is_command and not e.is_writable_value:     # une commande par cran
                plus, moins = (self.catalogue.paire_encodeur(e.name) if e.kind == COMMANDE
                               else (e.name, None))
                champ_plus, champ_moins = QLineEdit(plus), QLineEdit(moins or "")
                champ_moins.setPlaceholderText("commande du sens inverse (ex. …_down)")
                self.options_lay.addRow("Commande, sens horaire :", champ_plus)
                self.options_lay.addRow("Commande, sens inverse :", champ_moins)
                self.champs["commande_plus"], self.champs["commande_moins"] = champ_plus, champ_moins
            else:
                for cle, lib, defaut in (("min", "Minimum", 0), ("max", "Maximum", 100), ("pas", "Pas", 1)):
                    champ = QDoubleSpinBox()
                    champ.setRange(-1e6, 1e6)
                    champ.setDecimals(3)
                    champ.setValue(defaut)
                    self.options_lay.addRow(f"{lib} :", champ)
                    self.champs[cle] = champ
                boucle = QCheckBox("Boucler (359 → 0, pour un cap)")
                self.options_lay.addRow(boucle)
                self.champs["boucle"] = boucle
            crans = QComboBox()
            for n, lib in ((1, "1 (MCP OpenCockpits)"), (2, "2"), (4, "4 (module KY-040)")):
                crans.addItem(lib, n)
            defaut = getattr(self.view.detected.type, "encoder_transitions", 1)
            crans.setCurrentIndex([1, 2, 4].index(defaut) if defaut in (1, 2, 4) else 0)
            crans.setToolTip("Changements d'état de l'encodeur pour un cran : si un cran compte"
                             " double ou quadruple, ou s'il faut plusieurs crans pour un pas")
            self.options_lay.addRow("Changements par cran :", crans)
            self.champs["transitions"] = crans

    def _reperees(self, ref):
        """Valeurs prises par `ref` pendant le repérage (départ d'abord), ou []."""
        if not ref or ref not in self._bouges:      # pas vu bouger : rien à proposer
            return []
        avant = self._bouges[ref][0]
        return assign.valeurs_reperees(avant, getattr(self, "_vus", {}).get(ref, []))

    def _champ_valeur(self, defaut, ref):
        """Un champ de valeur et son bouton « Relever » (lit la valeur actuelle de `ref`)."""
        ligne = QWidget()
        h = QHBoxLayout(ligne)
        h.setContentsMargins(0, 0, 0, 0)
        champ = QDoubleSpinBox()
        champ.setRange(-1e6, 1e6)
        champ.setDecimals(3)
        champ.setValue(float(defaut) if isinstance(defaut, (int, float)) else 0)
        h.addWidget(champ, 1)
        bouton = QPushButton("Relever")
        bouton.setEnabled(bool(ref and self.ctx))
        bouton.setToolTip(f"Mettez la commande du cockpit 3D dans cette position, puis cliquez :"
                          f" Pepit lit la valeur actuelle de {ref} (une seule lecture)."
                          if ref else "Pas de dataref à lire")
        bouton.clicked.connect(lambda: self._relever(champ, ref))
        h.addWidget(bouton)
        return ligne, champ

    def _relever(self, champ, ref):
        host, port = self.ctx.web_address()

        def lire():
            try:
                v = xplane_catalog.valeur(ref, host, port)
            except Exception as err:
                if not isinstance(err, OSError):
                    log.exception("valeur de %s illisible", ref)
                v = f"illisible ({err})"
            self._arrivee.releve.emit(champ, v)

        threading.Thread(target=lire, daemon=True).start()

    def _releve(self, champ, v):
        try:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise TypeError
            champ.setValue(float(v))
            champ.setToolTip(f"Relevé dans X-Plane : {_court(v)}")
        except TypeError:
            self.source.setText(f"Relever : {_court(v) if not isinstance(v, str) else v}"
                                " (pas une valeur numérique)")
        except RuntimeError:
            pass                                   # options refaites entre-temps

    def _lire_options(self):
        o = {}
        for cle, champ in self.champs.items():
            if cle == "positions":
                noms = [n.text().strip() or f"POS{k}" for k, (n, _v) in enumerate(champ)]
                valeurs = [v.value() for _n, v in champ]
                o["valeurs"] = {n: _nombre(v) for n, v in zip(noms, valeurs)}
                if noms[0] in noms[1:]:      # une position s'appelle comme le repos (« OFF » au
                    noms[0] = "AUCUNE"       # centre d'un rotatif) : chaque position a son
                    o["valeurs"] = {n: _nombre(v) for n, v in zip(noms[1:], valeurs[1:])}
                    # entrée ; « aucune » n'est que l'instant entre deux crans : sans valeur,
                    # rien n'est écrit et l'avion garde sa position (pas de passage par OFF)
                o["defaut"], o["libelles"] = noms[0], noms[1:]
            elif isinstance(champ, QLineEdit):
                o[cle] = champ.text().strip() or None
            elif isinstance(champ, QCheckBox):
                o[cle] = champ.isChecked()
            elif isinstance(champ, QComboBox):
                o[cle] = champ.currentData()
            else:
                o[cle] = _nombre(champ.value())
        return o

    # ------------------------------------------------------------ 3. enregistrer
    def _page_fin(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()
        self.nom = QLineEdit()
        form.addRow("Nom de la commande :", self.nom)
        lay.addLayout(form)
        self.ou = QLabel()
        self.ou.setWordWrap(True)
        lay.addWidget(self.ou)
        self.yaml = QPlainTextEdit()
        self.yaml.setReadOnly(True)
        self.yaml.setFont(QFont("monospace"))
        lay.addWidget(self.yaml, 1)
        actions = QHBoxLayout()
        self.essai_on = QPushButton("Essayer")
        self.essai_off = QPushButton("Essayer OFF")
        self.essai_on.pressed.connect(self._essai_appui)        # poussoir : tant qu'on
        self.essai_on.released.connect(self._essai_relache)     # appuie (trim répété)
        self.essai_on.clicked.connect(lambda: None if self._est_poussoir() else self._essayer(True))
        self._essai_timer = QTimer(self, interval=20, timeout=self._essai_repete)
        self.essai_off.clicked.connect(lambda: self._essayer(False))
        self.enregistrer_btn = QPushButton("Enregistrer")
        self.enregistrer_btn.setDefault(True)
        self.enregistrer_btn.clicked.connect(self._enregistrer)
        actions.addWidget(self.essai_on)
        actions.addWidget(self.essai_off)
        actions.addStretch()
        self.autre_btn = QPushButton("Assigner une autre commande")
        self.autre_btn.setToolTip("Retour à l'étape 1, sans fermer l'assistant")
        self.autre_btn.clicked.connect(lambda: self._aller(0))
        self.autre_btn.hide()
        actions.addWidget(self.autre_btn)
        actions.addWidget(self.enregistrer_btn)
        lay.addLayout(actions)
        self.resultat = QLabel()
        self.resultat.setWordWrap(True)
        lay.addWidget(self.resultat)
        self.nom.textChanged.connect(lambda _t: self._apercu())
        return w

    def _preparer_fin(self):
        detection = self.detection
        if detection.kind == "interrupteur" and self.pos_off.isChecked():
            # laissé sur OFF : la position ON est l'autre
            detection = replace(detection, active_level=1 - detection.active_level)
        try:
            options = dict(self._lire_options(), en_plus=list(self.en_plus),
                           mode=self._mode_choisi())
            nom, self.spec = assign.construire(detection, self.cible, options,
                                               self.view.detected.type.active_level)
        except assign.AssignError as e:
            self.detail.setText(f"<span style='color:#e55'>{e}</span>")
            return False
        self.nom.setText(nom)
        d = self.view.detected
        cid = self._carte()
        profil = self.ctx.profile_path() if self.ctx else "?"
        texte = f"Sera ajoutée à <b>{os.path.join(profil, assign.FICHIER)}</b>"
        if cid is None:
            texte += (f"<br>La carte n'est pas encore déclarée : elle sera ajoutée à"
                      f" config/materiel.yaml (produit {d.info.product}, port {d.info.usb_port}).")
        self.ou.setText(texte)
        kind = self.detection.kind
        self.essai_on.setText("Essayer ON" if kind == "interrupteur" else
                              "Essayer (maintenir appuyé)" if self.spec.get("repeter")
                              or self._poussoir_valeur() else "Essayer")
        self.essai_on.setVisible(kind in ("poussoir", "interrupteur"))
        self.essai_off.setVisible(kind == "interrupteur")
        self.resultat.clear()
        self.autre_btn.hide()
        self._apercu()
        return True

    def _apercu(self):
        if hasattr(self, "spec"):
            self.yaml.setPlainText(assign.apercu(self.nom.text().strip() or "commande", self.spec))

    def _est_poussoir(self):
        return getattr(self, "spec", {}).get("type") == "commands" or self._poussoir_valeur()

    def _poussoir_valeur(self):
        return getattr(self, "spec", {}).get("positions", {}).keys() == {"APPUYE"}

    def _essai_appui(self):
        if not self._est_poussoir():
            return
        if self._poussoir_valeur():                  # valeur tant qu'on appuie
            self._ecrire("APPUYE")
            return
        self._essayer(True)                          # l'appui : une commande tout de suite
        cockpit = self.ctx.cockpit() if self.ctx else None
        spec = cockpit.dictionary.resolve(self.spec, "essai") if cockpit else self.spec
        self._essai_cmd = next(iter(spec["inputs"].values()))   # nom(s) X-Plane (fonction résolue)
        if self.spec.get("repeter"):                 # puis répétée, comme le vrai bouton
            self._essai_debut = self._essai_dernier = time.monotonic()
            self._essai_n = 1
            self._essai_timer.start()

    def _ecrire(self, label):
        sim = self.ctx.sim() if self.ctx else None
        if sim is None or not getattr(sim, "connected", False):
            self.resultat.setText("X-Plane n'est pas relié : rien n'a été envoyé.")
            return
        cockpit = self.ctx.cockpit()
        spec = cockpit.dictionary.resolve(self.spec, "essai") if cockpit else self.spec
        v = spec["dataref_values"][label]
        sim.write(spec["dataref"], v)
        self.resultat.setText(f"Écrit : {spec['dataref']} = {v}")

    def _essai_relache(self):
        if self._poussoir_valeur():
            self._ecrire("RELACHE")
            return
        if self._essai_timer.isActive():
            self._essai_timer.stop()
            self.resultat.setText(f"{self.resultat.text().split(' (')[0]} ({self._essai_n} envois)")

    def _essai_repete(self):
        sim = self.ctx.sim() if self.ctx else None
        t = time.monotonic()
        pas = cadence(float(self.spec["repeter"]), t - self._essai_debut,
                      self.spec.get("accelerer", True))
        if sim is None or pas is None or t - self._essai_dernier < pas:
            return
        self._essai_dernier = t
        for c in _commandes(self._essai_cmd):
            sim.command(c)
        self._essai_n += 1

    def _essayer(self, on):
        """Envoie à X-Plane ce que ferait la commande : c'est l'utilisateur qui le demande."""
        sim = self.ctx.sim() if self.ctx else None
        if sim is None or not getattr(sim, "connected", False):
            self.resultat.setText("X-Plane n'est pas relié : rien n'a été envoyé.")
            return
        cockpit = self.ctx.cockpit()
        spec = cockpit.dictionary.resolve(self.spec, "essai") if cockpit else self.spec
        if spec["type"] == "commands":
            cmds = _commandes(next(iter(spec["inputs"].values())))
            for c in cmds:
                sim.command(c)
            self.resultat.setText(f"Commande{'s' if len(cmds) > 1 else ''} envoyée"
                                  f"{'s' if len(cmds) > 1 else ''} : {', '.join(cmds)}")
        elif spec["type"] == "switch":
            cmds = _commandes(spec.get("command_on" if on else "command_off")
                              or spec.get("toggle_command"))
            if cmds:
                for c in cmds:
                    sim.command(c)
                self.resultat.setText(f"Commande{'s' if len(cmds) > 1 else ''} envoyée"
                                      f"{'s' if len(cmds) > 1 else ''} : {', '.join(cmds)}")
            else:
                self.resultat.setText("Pas de commande pour cette position.")
        elif spec["type"] == "selector":
            label = "ON" if on else "OFF"
            v = spec["dataref_values"][label]
            sim.write(spec["dataref"], v)
            self.resultat.setText(f"Écrit : {spec['dataref']} = {v}")

    def _enregistrer(self):
        ctx = self.ctx
        if ctx is None:
            return
        d = self.view.detected
        cockpit = ctx.cockpit()
        try:
            cid = self._carte()
            if cid is None:
                cid = assign.ajouter_carte(ctx.materiel_path(), d.info.product, d.info.usb_port,
                                           set(cockpit.cards), nom=_usb(d) and d.info.hid_name,
                                           usb=_usb(d))
            nom, remplacees = assign.enregistrer(ctx.profile_path(), cid,
                                                 self.nom.text().strip() or "commande", self.spec)
        except OSError as e:
            self.resultat.setText(f"<span style='color:#e55'>Impossible d'écrire : {e}</span>")
            return
        ctx.reload()
        remplace = f" Elle remplace : {', '.join(remplacees)}." if remplacees else ""
        self.resultat.setText(f"Enregistrée sous « {nom} ».{remplace} Le profil est rechargé : la"
                              " commande fonctionne déjà.")
        self.autre_btn.show()
        self.autre_btn.setFocus()
        self.enregistrer_btn.setEnabled(False)
        QTimer.singleShot(1500, lambda: self.enregistrer_btn.setEnabled(True))


def _court(v):
    """Valeur en peu de caractères (un tableau : ses premiers éléments)."""
    if isinstance(v, list):
        return "[" + ", ".join(_court(x) for x in v[:4]) + (", …]" if len(v) > 4 else "]")
    if isinstance(v, float):
        return f"{v:.3g}"
    return str(v)


def _nombre(v):
    return int(v) if float(v).is_integer() else float(v)
