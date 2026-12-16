"""Dialogue « Adresse d'X-Plane » de la page Simulateur : automatique (balise), cette
machine, ou une autre machine du réseau. Le choix lui-même est dans sim/adresse.py."""

import html

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QLabel, QLayout,
                               QLineEdit, QListWidget, QRadioButton, QVBoxLayout)

from ..langues import tr
from .outils import couleur
from ..sim import adresse

CLE = "xplane/adresse"          # QSettings("pepit", "app") : AUTO, LOCAL ou une adresse
LARGEUR = 540


def _texte(texte, gris=False):
    """Texte replié à la largeur de la fenêtre (un bouton radio, lui, ne se replie pas)."""
    label = QLabel(texte)
    label.setWordWrap(True)
    if gris:
        label.setProperty("role", "secondaire")
        label.setStyleSheet("margin-left:24px;")
    return label


class LiaisonDialog(QDialog):
    def __init__(self, parent, reglage, annonces):
        """reglage : valeur actuelle ; annonces : fonction qui rend les balises entendues."""
        super().__init__(parent)
        self.setWindowTitle(tr("Adresse d'X-Plane"))
        self.annonces = annonces
        lay = QVBoxLayout(self)
        lay.addWidget(_texte(tr("Pepit et X-Plane peuvent tourner sur deux machines : X-Plane"
                                " sur le PC de jeu (Windows ou Linux), Pepit et les cartes sur"
                                " un autre PC ou une Raspberry Pi, reliés par le réseau.")))
        self.auto = QRadioButton(tr("Automatique (conseillé)"))
        self.local = QRadioButton(tr("Cette machine"))
        self.autre = QRadioButton(tr("Une autre machine, à cette adresse :"))
        self.groupe = QButtonGroup(self)
        for b in (self.auto, self.local, self.autre):
            self.groupe.addButton(b)
        lay.addWidget(self.auto)
        lay.addWidget(_texte(tr("X-Plane annonce sa présence sur le réseau : Pepit le trouve,"
                                " sur cette machine ou sur une autre."), gris=True))
        lay.addWidget(self.local)
        lay.addWidget(self.autre)
        self.champ = QLineEdit()
        self.champ.setPlaceholderText(tr("par exemple 192.168.1.30  (ou 192.168.1.30:49000)"))
        self.champ.textEdited.connect(lambda _t: self.autre.setChecked(True))
        lay.addWidget(self.champ)
        lay.addWidget(_texte(tr("X-Plane entendus sur le réseau (double-clic pour choisir) :")))
        self.liste = QListWidget()
        self.liste.setMaximumHeight(90)
        self.liste.itemDoubleClicked.connect(self._prendre)
        lay.addWidget(self.liste)
        note = _texte(tr("Si X-Plane tourne sur une autre machine, l'assistant d'assignation"
                         " ne propose que les fonctions du dictionnaire : l'API web d'X-Plane"
                         " n'accepte que les connexions de sa propre machine."))
        note.setProperty("role", "secondaire")
        lay.addWidget(note)
        self.erreur = _texte("")
        self.erreur.setStyleSheet(f"color:{couleur('etat_erreur')};")
        self.erreur.hide()
        lay.addWidget(self.erreur)
        boutons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        boutons.accepted.connect(self.accept)
        boutons.rejected.connect(self.reject)
        lay.addWidget(boutons)

        reglage = (reglage or adresse.AUTO).strip()
        if reglage == adresse.AUTO:
            self.auto.setChecked(True)
        elif reglage == adresse.LOCAL:
            self.local.setChecked(True)
        else:
            self.autre.setChecked(True)
            self.champ.setText(reglage)
        # hauteur calculée pour la largeur choisie : sinon Qt la prend trop petite et
        # coupe les textes repliés (vu le 2026-12-09)
        lay.setSizeConstraint(QLayout.SetMinimumSize)
        self.setMinimumWidth(LARGEUR)
        self.resize(LARGEUR, lay.totalHeightForWidth(LARGEUR))
        self._vues = None                 # rien d'affiché encore
        self._remplir()
        self.timer = QTimer(self, interval=1000, timeout=self._remplir)
        self.timer.start()

    def _remplir(self):
        vues = self.annonces()
        cles = [(a.adresse, a.port) for a in vues]
        if self._vues is not None and cles == [(a.adresse, a.port) for a in self._vues]:
            return
        self._vues = vues
        self.liste.clear()
        if not vues:
            self.liste.addItem(tr("(aucun pour l'instant : X-Plane est-il lancé ?)"))
        for a in vues:
            self.liste.addItem(str(a))

    def _prendre(self, _item):
        row = self.liste.currentRow()
        if 0 <= row < len(self._vues):
            a = self._vues[row]
            self.champ.setText(a.adresse if a.port == adresse.PORT else f"{a.adresse}:{a.port}")
            self.autre.setChecked(True)

    def reglage(self):
        if self.auto.isChecked():
            return adresse.AUTO
        if self.local.isChecked():
            return adresse.LOCAL
        return self.champ.text().strip()

    def accept(self):
        if self.autre.isChecked():
            try:
                adresse.lire_reglage(self.champ.text())
            except ValueError as e:
                self.erreur.setText(html.escape(str(e)))
                self.erreur.show()
                return
        super().accept()
