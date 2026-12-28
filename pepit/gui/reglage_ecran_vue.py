"""Les réglages d'une carte écran (wifi, nom, port, adresse du PC) dans la fenêtre
« Programmer la carte ». Ne fait que saisir : hw/reglage_ecran.py vérifie et envoie."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QSpinBox)

from ..hw.ecran_reseau import DEFAULT_PORT
from ..hw.reglage_ecran import Reglages
from ..langues import tr


class ReglagesEcran(QGroupBox):
    change = Signal()

    def __init__(self, parent=None):
        super().__init__(tr("Réglages de la carte écran"), parent)
        self._ssid_carte = None         # wifi déjà gardé par la carte : mot de passe facultatif
        lay = QFormLayout(self)
        self.ssid = QLineEdit()
        self.ssid.setPlaceholderText(tr("réseau en 2,4 GHz"))
        lay.addRow(tr("Nom du wifi :"), self.ssid)
        self.cle = QLineEdit()
        self.cle.setEchoMode(QLineEdit.Password)
        montrer = QCheckBox(tr("Montrer"))
        montrer.toggled.connect(lambda on: self.cle.setEchoMode(
            QLineEdit.Normal if on else QLineEdit.Password))
        ligne = QHBoxLayout()
        ligne.addWidget(self.cle, 1)
        ligne.addWidget(montrer)
        lay.addRow(tr("Mot de passe :"), ligne)
        self.nom = QLineEdit("pepit-ecran")
        lay.addRow(tr("Nom de la carte :"), self.nom)
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(DEFAULT_PORT)
        self.port.setToolTip(tr("Le même que « port: » de la carte dans materiel.yaml."))
        lay.addRow(tr("Port (un par carte écran) :"), self.port)
        self.hote = QLineEdit()
        self.hote.setPlaceholderText(tr("vide : la carte trouve Pepit toute seule"))
        lay.addRow(tr("Adresse du PC :"), self.hote)
        note = QLabel(tr("La carte garde ces réglages ; Pepit n'enregistre pas le mot de passe."))
        note.setProperty("role", "secondaire")
        note.setWordWrap(True)
        lay.addRow(note)
        for champ in (self.ssid, self.cle, self.nom, self.hote):
            champ.textChanged.connect(self._change)
        self.port.valueChanged.connect(self._change)
        self._change()

    def _change(self, *_):
        self.cle.setPlaceholderText(tr("inchangé") if self._garde_cle() else
                                    tr("vide : réseau sans mot de passe"))
        self.change.emit()

    def _garde_cle(self):
        return bool(self._ssid_carte) and self.ssid.text() == self._ssid_carte

    def remplir(self, carte):
        """Reprend ce que la carte a dit d'elle-même (hw.reglage_ecran.lire_serie)."""
        self._ssid_carte = carte.get("ssid") or None
        self.ssid.setText(carte.get("ssid", ""))
        self.nom.setText(carte.get("nom") or "pepit-ecran")
        self.port.setValue(carte.get("port") or DEFAULT_PORT)
        self.hote.setText(carte.get("hote", ""))
        self._change()

    def reglages(self):
        cle = self.cle.text()
        return Reglages(self.ssid.text(), None if not cle and self._garde_cle() else cle,
                        self.nom.text().strip(), self.port.value(), self.hote.text().strip())
