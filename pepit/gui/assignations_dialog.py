"""Liste des assignations d'une carte (page Cartes, « Voir les assignations… ») : ce que
fait chaque entrée dans le profil chargé, d'où ça vient, et supprimer ce que l'assistant a
écrit (pour modifier : « Ouvrir le fichier », ou refaire l'assignation avec l'assistant)."""

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from .. import langues
from ..langues import N_, tr
from ..logic import assign

COLONNES = (N_("Entrée"), N_("Sorte"), N_("Ce que ça fait dans X-Plane"), N_("Nom"),
            N_("Fichier"))
# types du YAML → ce que c'est, en clair
SORTES = {"commands": N_("poussoir"), "switch": N_("interrupteur"), "encoder": N_("encodeur"),
          "selector": N_("sélecteur"), "octal_digits": N_("chiffres (transpondeur)"),
          "lcd_text": N_("écran"), "throttle_axis": N_("manette (axe)"),
          "lever_axis": N_("levier à crans (axe)"),
          "sim_leds": N_("voyants"),
          "iocp_inputs": N_("entrées IOCP"), "iocp_outputs": N_("sorties IOCP"),
          "gauge": N_("jauge"),
          "keypad": N_("clavier"), "dme_indicator": N_("DME"), "radio_panel": N_("radio"),
          "annunciator_panel": N_("panneau d'annonces"), "weather_radar": N_("radar météo"),
          "rj_autopilot": N_("pilote automatique"), "modes": N_("changement de mode"),
          "boitier": N_("boîtier à modes")}


class AssignationsDialog(QDialog):
    def __init__(self, view, contexte, parent=None):
        super().__init__(parent)
        self.view, self.ctx = view, contexte
        self.setWindowTitle(tr("Assignations de la carte"))
        self.resize(900, 460)
        lay = QVBoxLayout(self)
        self.titre = QLabel()
        self.titre.setWordWrap(True)
        lay.addWidget(self.titre)
        self.table = QTableWidget(0, len(COLONNES))
        self.table.setHorizontalHeaderLabels([langues.tr(c) for c in COLONNES])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._choisie)
        self.table.itemDoubleClicked.connect(lambda _item: self._ouvrir())
        lay.addWidget(self.table, 1)
        aide = QLabel(tr("Cliquez une ligne : ses entrées s'encadrent en bleu sur la carte ;"
                         " double-cliquez pour ouvrir son fichier. Pour changer une assignation :"
                         " refaites-la avec « Assigner une commande… » (elle remplace l'ancienne),"
                         " ou modifiez le fichier. Celles de assignations.yaml viennent de"
                         " l'assistant et se suppriment ici (l'entrée redevient libre) ; les"
                         " autres sont écrites à la main."))
        aide.setWordWrap(True)
        lay.addWidget(aide)
        boutons = QHBoxLayout()
        self.retirer = QPushButton(tr("Supprimer l'assignation"))
        self.retirer.clicked.connect(self._retirer)
        self.ouvrir = QPushButton(tr("Ouvrir le fichier"))
        self.ouvrir.clicked.connect(self._ouvrir)
        fermer = QPushButton(tr("Fermer"))
        fermer.clicked.connect(self.close)
        boutons.addWidget(self.retirer)
        boutons.addWidget(self.ouvrir)
        boutons.addStretch()
        boutons.addWidget(fermer)
        lay.addLayout(boutons)
        self.lignes = []
        self.remplir()

    def _carte(self):
        cockpit = self.ctx.cockpit()
        if cockpit is None:
            return None, None
        info = self.view.detected.info
        usb = info.vid_pid if self.view.detected.type.key == "joystick" else None
        return cockpit, assign.carte_du_profil(cockpit, info.product, info.usb_port, usb)

    def remplir(self):
        cockpit, cid = self._carte()
        dossier = self.ctx.profile_path()
        profil = os.path.basename(os.path.normpath(dossier))
        if cockpit is None:
            self.titre.setText(tr("Aucun profil chargé dans la page Simulateur (ou profil invalide)."))
            self.lignes = []
        elif cid is None:
            self.titre.setText(tr("Cette carte n'est pas dans le profil « {profil} ». « Assigner"
                                  " une commande… » l'y ajoute à la première assignation.").format(
                                      profil=profil))
            self.lignes = []
        else:
            self.lignes = assign.liste(dossier, cid, cockpit)
            self.titre.setText(tr("Profil « {profil} », carte « {carte} » : {n} commande(s).").format(
                profil=profil, carte=cid, n=len(self.lignes)))
        self.table.setRowCount(len(self.lignes))
        for r, l in enumerate(self.lignes):
            entrees = (", ".join(self.view.nom_entree(i) for i in l.entrees)
                       or (tr("axe {n}").format(n=l.axe) if l.axe is not None else tr("(sortie)")))
            fait = l.resume.replace(", ", "\n")      # une commande par ligne
            sorte = ((langues.tr(SORTES[l.type]) if l.type in SORTES else l.type)
                     + ("\n" + tr("mode {mode}").format(mode=l.mode) if l.mode else ""))
            cellules = [entrees, sorte, fait, l.nom,
                        l.fichier + ("" if l.assistant else "\n" + tr("(écrit à la main)"))]
            infos = [entrees, tr("type : {type}").format(type=l.type), l.resume, f"{l.instrument}.{l.nom}",
                     l.fichier]
            for c, (texte, info) in enumerate(zip(cellules, infos)):
                item = QTableWidgetItem(texte)
                item.setToolTip(info)
                self.table.setItem(r, c, item)
        en_tete = self.table.horizontalHeader()
        for c in range(len(COLONNES)):
            en_tete.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        en_tete.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.resizeRowsToContents()
        self._choisie()

    def _ligne(self):
        rows = self.table.selectionModel().selectedRows()
        return self.lignes[rows[0].row()] if rows else None

    def _choisie(self):
        l = self._ligne()
        self.retirer.setEnabled(bool(l and l.assistant))
        self.retirer.setToolTip(tr("Retire cette assignation de assignations.yaml : l'entrée ne"
                                   " fait plus rien et redevient libre pour l'assistant")
                                if l is None or l.assistant else
                                tr("Écrite à la main : à modifier ou retirer dans son fichier"))
        self.ouvrir.setEnabled(l is not None)
        if l is not None and l.entrees:
            self.view.surligner(l.entrees)

    def _retirer(self):
        l = self._ligne()
        if l is None or not l.assistant:
            return
        if QMessageBox.question(self, tr("Supprimer l'assignation"),
                                tr("Supprimer « {nom} » ({resume}) ? L'entrée ne fera plus"
                                   " rien.").format(nom=l.nom, resume=l.resume),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        if assign.supprimer(self.ctx.profile_path(), l.instrument, l.nom):
            self.ctx.reload()                       # le cockpit oublie cette commande
        self.remplir()

    def _ouvrir(self):
        l = self._ligne()
        if l is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(
                os.path.join(self.ctx.profile_path(), l.fichier)))
