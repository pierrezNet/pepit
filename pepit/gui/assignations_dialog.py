"""Liste des assignations d'une carte (page Cartes, « Assignations… ») : ce que fait chaque
entrée dans le profil chargé, d'où ça vient, et retirer ce que l'assistant a écrit."""

import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from ..logic import assign

COLONNES = ("Entrées", "Commande", "Type", "Ce que ça fait", "Fichier")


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
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._choisie)
        lay.addWidget(self.table, 1)
        aide = QLabel("Cliquez une ligne : ses entrées s'encadrent en bleu sur la carte. Les"
                      " lignes de assignations.yaml viennent de l'assistant et se retirent"
                      " ici ; les autres sont écrites à la main, dans leur fichier.")
        aide.setWordWrap(True)
        lay.addWidget(aide)
        boutons = QHBoxLayout()
        self.retirer = QPushButton("Retirer")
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
        return cockpit, assign.carte_du_profil(cockpit, info.product, info.usb_port)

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
            entrees = ", ".join(self.view.nom_entree(i) for i in l.entrees) or "(sortie)"
            cellules = [entrees, f"{l.instrument}.{l.nom}", l.type, l.resume,
                        l.fichier + ("" if l.assistant else " (à la main)")]
            for c, texte in enumerate(cellules):
                item = QTableWidgetItem(texte)
                item.setToolTip(texte)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._choisie()

    def _ligne(self):
        rows = self.table.selectionModel().selectedRows()
        return self.lignes[rows[0].row()] if rows else None

    def _choisie(self):
        l = self._ligne()
        self.retirer.setEnabled(bool(l and l.assistant))
        self.retirer.setToolTip("" if l is None or l.assistant else
                                "Écrite à la main : à retirer dans son fichier")
        self.ouvrir.setEnabled(l is not None)
        if l is not None and l.entrees:
            self.view.surligner(l.entrees)

    def _retirer(self):
        l = self._ligne()
        if l is None or not l.assistant:
            return
        if QMessageBox.question(self, "Retirer l'assignation",
                                f"Retirer « {l.nom} » ({l.resume}) de assignations.yaml ?",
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
