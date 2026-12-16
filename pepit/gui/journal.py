"""Journal d'une page : une liste de lignes bornée, la plus récente en haut (ou en bas,
comme une console). Une seule façon de faire pour toutes les pages."""

import time

from PySide6.QtWidgets import QListWidget


class Journal(QListWidget):
    def __init__(self, max_lignes=300, heure=False, en_bas=False, hauteur=None,
                 monospace=False):
        super().__init__()
        self.max_lignes, self.heure, self.en_bas = max_lignes, heure, en_bas
        if hauteur:
            self.setMaximumHeight(hauteur)
        if monospace:                       # trames, console : police mono (gui/qss.py)
            self.setProperty("role", "journal")

    def ajouter(self, texte):
        """Ajoute une ligne (précédée de l'heure si demandé), et oublie la plus ancienne."""
        if self.heure:
            texte = time.strftime("%H:%M:%S  ") + texte
        if self.en_bas:
            self.addItem(texte)
            if self.count() > self.max_lignes:
                self.takeItem(0)
            self.scrollToBottom()
        else:
            self.insertItem(0, texte)
            if self.count() > self.max_lignes:
                self.takeItem(self.max_lignes)

    def remplacer_derniere(self, texte):
        """Réécrit la ligne la plus récente (une trame répétée : « ×3 »)."""
        item = self.item(self.count() - 1 if self.en_bas else 0)
        if item is not None:
            item.setText(texte)
