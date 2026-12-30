"""Assistant « Assigner une commande » de la page Cartes : on actionne une commande du
cockpit, on choisit ce qu'elle fait dans X-Plane, Pepit écrit le YAML.

L'affichage seulement : la reconnaissance (logic/learn.py), la recherche
(logic/catalogue.py) et l'écriture (logic/assign.py) sont ailleurs.
"""

import logging

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from ...langues import tr
from ...logic import assign
from ...logic.assistant import Contexte
from ...logic.catalogue import acceptables
from ...logic.learn import Learner
from ...logic.reperage import Reperage
from .. import jetons, theme
from ..coque import VoletAssistant

from .communs import _Arrivee
from .cible import PageCible
from .ecoute import Ecoute
from .fin import Fin
from .geste import PageGeste
from .options import Options
from .vues import EnteteEtapes

log = logging.getLogger(__name__)
ESP = jetons.ESPACES


class AssignDialog(PageGeste, PageCible, Ecoute, Options, Fin, QDialog):
    """`view` : la vue de la carte (gui/carte.CardView) ; `contexte` : ce qu'offre
    l'application (profil, cockpit chargé, X-Plane), voir app/main.AssignContext."""

    def __init__(self, view, contexte, parent=None):
        super().__init__(parent)
        self.view, self.ctx = view, contexte
        d = view.detected
        self.setWindowTitle(tr("Assigner une commande — {carte} [{port}]").format(
            carte=d.label.split(' (')[0], port=d.info.usb_port))
        self.resize(1000, 720)
        self.learner = Learner([v if v is not None else 0 for v in view.state])
        self.detection = None
        self.cible = None
        self.catalogue = None
        self.reperage = Reperage()    # ce qui bouge dans le cockpit 3D (étape 2)
        self._arrivee = _Arrivee()
        self._arrivee.catalogue.connect(self._catalogue_pret)
        self._arrivee.valeur.connect(self._valeur_lue)
        self._arrivee.releve.connect(self._releve)
        self.settings = QSettings("pepit", "app")
        self.pages = QStackedWidget()
        dehors = QHBoxLayout(self)
        dehors.setContentsMargins(0, 0, 0, 0)
        dehors.setSpacing(0)
        colonne = QVBoxLayout()
        colonne.setContentsMargins(0, 0, 0, 0)
        colonne.setSpacing(0)
        dehors.addLayout(colonne, 1)
        self.etapes = EnteteEtapes([tr("Actionner"), tr("Choisir"), tr("Vérifier")])
        colonne.addWidget(self.etapes)
        corps = QVBoxLayout()
        m = ESP["marge_panneau"] + 4
        corps.setContentsMargins(m, m, m, ESP["marge_panneau"])
        corps.addWidget(self.pages, 1)
        colonne.addLayout(corps, 1)
        pied = QWidget()
        pied.setObjectName("pied_dialogue")
        pied.setAttribute(Qt.WA_StyledBackground, True)
        boutons = QHBoxLayout(pied)
        boutons.setContentsMargins(ESP["marge_panneau"], 12, ESP["marge_panneau"], 12)
        boutons.setSpacing(8)
        self.precedent = QPushButton(tr("Précédent"))
        self.suivant = QPushButton(tr("Suivant"))
        self.fermer = QPushButton(tr("Fermer"))
        for b in (self.precedent, self.suivant, self.fermer):
            b.setAutoDefault(False)
        self.precedent.clicked.connect(lambda: self._aller(self.pages.currentIndex() - 1))
        self.suivant.clicked.connect(lambda: self._aller(self.pages.currentIndex() + 1))
        self.fermer.clicked.connect(self.close)
        boutons.addWidget(self.fermer)
        boutons.addStretch()
        boutons.addWidget(self.precedent)
        boutons.addWidget(self.suivant)
        colonne.addWidget(pied)
        self.pages.addWidget(self._page_geste())
        self.pages.addWidget(self._page_cible())
        self.pages.addWidget(self._page_fin())
        boutons.addWidget(self.enregistrer_btn)      # créé par l'étape 3, posé dans le pied
        # le panneau de l'assistant (ou son onglet), selon le réglage de la coque
        self.volet = VoletAssistant(self.settings)
        dehors.addWidget(self.volet)
        self.volet.regler()
        fournisseur = contexte.fournisseur() if hasattr(contexte, "fournisseur") else None
        self.volet.panneau.brancher(fournisseur, lambda: Contexte(
            page="assignation", profil=self.ctx.profile_path() if self.ctx else ""))
        self.volet.panneau.choisi.connect(self._choix_suggere)
        self.volet.panneau.reglages.connect(self._regler_assistant)
        self._suggeree = None          # la commande reconnue pour laquelle on a suggéré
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
        self.etapes.regler(n)
        self.precedent.setEnabled(n > 0)
        self.suivant.setVisible(n < 2)
        self.enregistrer_btn.setVisible(n == 2)
        self._etat_suivant()
        if n == 0:
            self.pages.setFocus()                    # rien à taper : pas de focus sur « Fermer »
        if n == 1:
            self.recherche.setFocus()
            self._chercher()
            self._suggerer()

    # ------------------------------------------------------------ volet de l'assistant
    def _regler_assistant(self):
        if hasattr(self.ctx, "regler_assistant") and self.ctx.regler_assistant(self):
            self.volet.panneau.brancher(self.ctx.fournisseur())

    def _suggerer(self):
        """Étape 2 : le fournisseur du volet suggère une cible, une fois par commande
        reconnue (rien sans fournisseur ni catalogue)."""
        f = self.volet.panneau.fournisseur
        if f is None or self.catalogue is None or self.detection is None \
                or self._suggeree == self.detection:
            return
        self._suggeree = self.detection
        accepte = acceptables(self.detection.kind)
        elements = [e for e in self.catalogue.elements if accepte(e)]
        self.volet.panneau.ajouter(f.suggerer(self.detection.describe(), elements))

    def _choix_suggere(self, choix):
        """« Choisir » dans le volet : l'élément suggéré est choisi dans les résultats."""
        if self.pages.currentIndex() != 1:
            return
        for case in self.origines.values():
            case.setChecked(True)                # qu'il ne soit pas caché par un filtre
        self.recherche.setText(choix.nom)
        self._chercher()
        for r in range(self.resultats.count()):
            e = self.resultats.item(r).data(Qt.UserRole)
            if getattr(e, "name", None) == choix.nom:
                self.resultats.setCurrentRow(r)
                return

    def _etat_suivant(self):
        n = self.pages.currentIndex()
        libre = self.detection is not None and not self._conflits(None if n == 0 else "choisi")
        self.suivant.setEnabled((n == 0 and libre) or (n == 1 and self.cible is not None
                                                       and libre))
        # le bouton qui fait avancer est le principal, quand il peut servir
        role = "principal" if self.suivant.isEnabled() else None
        if self.suivant.property("role") != role:
            self.suivant.setProperty("role", role)
            theme.polir(self.suivant)

    def _conflits(self, mode="choisi"):
        """Commandes écrites à la main qui lisent déjà ces entrées (logic/assign.conflits) :
        à l'étape 1 (mode None), dans tous les modes ; à l'étape 2, dans le mode choisi."""
        cockpit = self.ctx.cockpit() if self.ctx else None
        cid = self._carte()
        if cockpit is None or cid is None or self.detection is None:
            return []
        return assign.conflits(cockpit, cid, self.detection.inputs,
                               self._mode_choisi() if mode == "choisi" else None,
                               etape_commande=mode is None)

    def _mode_choisi(self):
        """Le mode choisi à l'étape 2 (carte à modes), ou None (tous les modes)."""
        box = getattr(self, "mode_box", None)
        return box.currentData() if box is not None and getattr(self, "_avec_modes", False) \
            else None

    def closeEvent(self, event):
        self.volet.panneau.arreter()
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
