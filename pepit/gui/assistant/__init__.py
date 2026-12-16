"""Assistant « Assigner une commande » de la page Cartes : on actionne une commande du
cockpit, on choisit ce qu'elle fait dans X-Plane, Pepit écrit le YAML.

L'affichage seulement : la reconnaissance (logic/learn.py), la recherche
(logic/catalogue.py) et l'écriture (logic/assign.py) sont ailleurs.
"""

import logging

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
                               QVBoxLayout)

from ...langues import tr
from ...logic import assign
from ...logic.learn import Learner
from ...logic.reperage import Reperage

from .communs import _Arrivee
from .cible import PageCible
from .ecoute import Ecoute
from .fin import Fin
from .geste import PageGeste
from .options import Options

log = logging.getLogger(__name__)


class AssignDialog(PageGeste, PageCible, Ecoute, Options, Fin, QDialog):
    """`view` : la vue de la carte (gui/carte.CardView) ; `contexte` : ce qu'offre
    l'application (profil, cockpit chargé, X-Plane), voir app/main.AssignContext."""

    def __init__(self, view, contexte, parent=None):
        super().__init__(parent)
        self.view, self.ctx = view, contexte
        d = view.detected
        self.setWindowTitle(tr("Assigner une commande — {carte} [{port}]").format(
            carte=d.label.split(' (')[0], port=d.info.usb_port))
        self.resize(820, 560)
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
        lay = QVBoxLayout(self)
        self.titre = QLabel()
        f = self.titre.font()
        f.setPointSize(f.pointSize() + 4)
        f.setBold(True)
        self.titre.setFont(f)
        lay.addWidget(self.titre)
        lay.addWidget(self.pages, 1)
        boutons = QHBoxLayout()
        self.precedent = QPushButton(tr("Précédent"))
        self.suivant = QPushButton(tr("Suivant"))
        fermer = QPushButton(tr("Fermer"))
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
        self.titre.setText([tr("1. Actionnez la commande"), tr("2. Que doit-elle faire dans X-Plane ?"),
                            tr("3. Vérifier et enregistrer")][n])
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
