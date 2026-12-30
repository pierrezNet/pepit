"""Fenêtre « Régler l'assistant » : la clé d'API de l'utilisateur et le modèle."""

import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from ..langues import tr
from ..logic.claude import MODELES
from . import theme

CLES = "https://platform.claude.com/settings/keys"


class IaDialog(QDialog):
    """`ia` : app/ia.Ia. Acceptée : la clé ou le modèle a changé, ou la clé est retirée."""

    _verifiee = Signal(str)

    def __init__(self, ia, parent=None):
        super().__init__(parent)
        self.ia = ia
        self.setWindowTitle(tr("Régler l'assistant"))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        aide = tr("https://pierreznet.github.io/pepit/utilisation/assistant/")
        for texte in (
                tr("L'assistant se sert de Claude, le modèle d'Anthropic, avec votre propre clé"
                   " d'API. Vous la créez sur {lien}, où vous payez votre usage à Anthropic ;"
                   " un abonnement à Claude ne suffit pas.").format(
                       lien=f'<a href="{CLES}">platform.claude.com</a>'),
                tr("Quand vous posez une question, Pepit envoie à Anthropic votre message et ce"
                   " que l'assistant consulte pour répondre : fichiers du profil, noms des"
                   " cartes, documentation. Rien ne part sans question. {lien}").format(
                       lien=f'<a href="{aide}">{tr("En savoir plus")}</a>')):
            lab = QLabel(texte)
            lab.setWordWrap(True)
            lab.setTextFormat(Qt.RichText)
            lab.setOpenExternalLinks(True)
            lay.addWidget(lab)
        form = QFormLayout()
        self.cle = QLineEdit()
        self.cle.setEchoMode(QLineEdit.Password)
        self.presente = bool(ia.cle.lire())
        self.cle.setPlaceholderText(tr("Clé enregistrée : laisser vide pour la garder")
                                    if self.presente else "sk-ant-…")
        self.modele = QComboBox()
        for m, (nom, entree, sortie, _lecture) in MODELES.items():
            self.modele.addItem(tr("{nom} ({entree} $ / {sortie} $ par million de jetons)").format(
                nom=nom, entree=f"{entree:g}", sortie=f"{sortie:g}"), m)
        self.modele.setCurrentIndex(self.modele.findData(ia.modele()))
        form.addRow(tr("Clé d'API"), self.cle)
        form.addRow(tr("Modèle"), self.modele)
        lay.addLayout(form)
        self.etat = QLabel()
        self.etat.setWordWrap(True)
        lay.addWidget(self.etat)
        bas = QHBoxLayout()
        self.retirer = QPushButton(tr("Retirer la clé"))
        self.retirer.setVisible(self.presente)
        self.retirer.clicked.connect(self._retirer)
        self.annuler = QPushButton(tr("Annuler"))
        self.annuler.clicked.connect(self.reject)
        self.enregistrer = QPushButton(tr("Vérifier et enregistrer"))
        self.enregistrer.setProperty("role", "principal")
        self.enregistrer.setDefault(True)
        self.enregistrer.clicked.connect(self._enregistrer)
        bas.addWidget(self.retirer)
        bas.addStretch()
        bas.addWidget(self.annuler)
        bas.addWidget(self.enregistrer)
        lay.addLayout(bas)
        self._verifiee.connect(self._fin)

    def _dire(self, texte, role):
        self.etat.setText(texte)
        self.etat.setProperty("role", role)
        theme.polir(self.etat)

    def _enregistrer(self):
        self._essai = (self.cle.text().strip() or self.ia.cle.lire(), self.modele.currentData())
        if not self._essai[0]:
            self._dire(tr("Collez d'abord votre clé d'API."), "alerte")
            return
        self._bloquer(True)
        self._dire(tr("Vérification auprès d'Anthropic (gratuite)…"), "secondaire")
        threading.Thread(target=self._verifier, args=self._essai, name="clé de l'assistant",
                         daemon=True).start()

    def _verifier(self, cle, modele):
        erreur = self.ia.essayer(cle, modele)
        try:
            self._verifiee.emit(erreur)
        except RuntimeError:                     # fenêtre fermée entre-temps
            pass

    def _bloquer(self, oui):
        for w in (self.cle, self.modele, self.enregistrer, self.retirer):
            w.setEnabled(not oui)

    def _fin(self, erreur):
        if not self.isVisible():                 # annulée pendant la vérification
            return
        self._bloquer(False)
        if not erreur:
            try:
                self.ia.garder(*self._essai)
            except OSError as e:
                erreur = tr("Impossible d'écrire : {erreur}").format(erreur=e)
        if erreur:
            self._dire(erreur, "alerte")
        else:
            self.accept()

    def _retirer(self):
        self.ia.cle.oublier()
        self.accept()
