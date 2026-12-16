"""Liste des assignations d'une carte (page Cartes, « Voir les assignations… ») : ce que
fait chaque entrée dans le profil chargé, d'où ça vient, et supprimer ce que l'assistant a
écrit (pour modifier : « Ouvrir le fichier », ou refaire l'assignation avec l'assistant)."""

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from ..logic import assign

COLONNES = ("Entrée", "Sorte", "Ce que ça fait dans X-Plane", "Nom", "Fichier")
# types du YAML → ce que c'est, en clair
SORTES = {"commands": "poussoir", "switch": "interrupteur", "encoder": "encodeur",
          "selector": "sélecteur", "octal_digits": "chiffres (transpondeur)",
          "lcd_text": "écran", "throttle_axis": "manette (axe)", "lever_axis": "levier à crans (axe)",
          "sim_leds": "voyants",
          "iocp_inputs": "entrées IOCP", "iocp_outputs": "sorties IOCP", "gauge": "jauge",
          "keypad": "clavier", "dme_indicator": "DME", "radio_panel": "radio",
          "annunciator_panel": "panneau d'annonces", "weather_radar": "radar météo",
          "rj_autopilot": "pilote automatique", "modes": "changement de mode",
          "boitier": "boîtier à modes"}


class AssignationsDialog(QDialog):
    def __init__(self, view, contexte, parent=None):
        super().__init__(parent)
        self.view, self.ctx = view, contexte
        self.setWindowTitle("Assignations de la carte")
        self.resize(900, 460)
        lay = QVBoxLayout(self)
        self.titre = QLabel()
        self.titre.setWordWrap(True)
        lay.addWidget(self.titre)
        self.table = QTableWidget(0, len(COLONNES))
        self.table.setHorizontalHeaderLabels(COLONNES)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._choisie)
        self.table.itemDoubleClicked.connect(lambda _item: self._ouvrir())
        lay.addWidget(self.table, 1)
        aide = QLabel("Cliquez une ligne : ses entrées s'encadrent en bleu sur la carte ;"
                      " double-cliquez pour ouvrir son fichier. Pour changer une assignation :"
                      " refaites-la avec « Assigner une commande… » (elle remplace l'ancienne),"
                      " ou modifiez le fichier. Celles de assignations.yaml viennent de"
                      " l'assistant et se suppriment ici (l'entrée redevient libre) ; les"
                      " autres sont écrites à la main.")
        aide.setWordWrap(True)
        lay.addWidget(aide)
        boutons = QHBoxLayout()
        self.retirer = QPushButton("Supprimer l'assignation")
        self.retirer.clicked.connect(self._retirer)
        self.ouvrir = QPushButton("Ouvrir le fichier")
        self.ouvrir.clicked.connect(self._ouvrir)
        fermer = QPushButton("Fermer")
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
            self.titre.setText("Aucun profil chargé dans la page Simulateur (ou profil invalide).")
            self.lignes = []
        elif cid is None:
            self.titre.setText(f"Cette carte n'est pas dans le profil « {profil} ». « Assigner"
                               " une commande… » l'y ajoute à la première assignation.")
            self.lignes = []
        else:
            self.lignes = assign.liste(dossier, cid, cockpit)
            self.titre.setText(f"Profil « {profil} », carte « {cid} » :"
                               f" {len(self.lignes)} commande(s).")
        self.table.setRowCount(len(self.lignes))
        for r, l in enumerate(self.lignes):
            entrees = (", ".join(self.view.nom_entree(i) for i in l.entrees)
                       or (f"axe {l.axe}" if l.axe is not None else "(sortie)"))
            fait = l.resume.replace(", ", "\n")      # une commande par ligne
            sorte = SORTES.get(l.type, l.type) + (f"\nmode {l.mode}" if l.mode else "")
            cellules = [entrees, sorte, fait, l.nom,
                        l.fichier + ("" if l.assistant else "\n(écrit à la main)")]
            infos = [entrees, f"type : {l.type}", l.resume, f"{l.instrument}.{l.nom}",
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
        self.retirer.setToolTip("Retire cette assignation de assignations.yaml : l'entrée ne fait"
                                " plus rien et redevient libre pour l'assistant"
                                if l is None or l.assistant else
                                "Écrite à la main : à modifier ou retirer dans son fichier")
        self.ouvrir.setEnabled(l is not None)
        if l is not None and l.entrees:
            self.view.surligner(l.entrees)

    def _retirer(self):
        l = self._ligne()
        if l is None or not l.assistant:
            return
        if QMessageBox.question(self, "Supprimer l'assignation",
                                f"Supprimer « {l.nom} » ({l.resume}) ? L'entrée ne fera plus"
                                " rien.",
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
