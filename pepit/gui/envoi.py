"""File d'envoi d'une page de banc : les trames vers une carte, espacées sans figer
l'interface, et une seule façon de traiter une écriture ratée.

Le MCP ignore des trames trop rapprochées (WRITE_GAP) et le driver d'EFDE attend 100 ms
après l'écriture d'une adresse : ces attentes se faisaient par `time.sleep` dans le fil
de l'interface, qui se figeait le temps d'une rafale. Ici, chaque trame part dès que
l'écart depuis la précédente est écoulé, par un minuteur Qt.

Une écriture qui échoue (carte débranchée…) est signalée une fois, par `erreur(texte)`,
et le reste de la file est abandonné : inutile d'insister sur une carte partie.
"""

import time
from collections import deque

from PySide6.QtCore import QObject, QTimer

from ..langues import tr


class FileEnvoi(QObject):
    def __init__(self, ecrire, erreur, ecart=0.0, parent=None):
        super().__init__(parent)
        self._ecrire, self._erreur, self.ecart = ecrire, erreur, ecart
        self._file = deque()                # (trame ou None, écart avant, puis)
        self._derniere = -1e9               # instant de la dernière écriture
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.timeout.connect(self._suivante)

    def envoyer(self, *trames, ecart=None, ensuite=None):
        """Met des trames dans la file. `ecart` (s) : attente avant chacune (par défaut
        celui de la file) ; `ensuite()` est appelé `ecart` après la dernière, si toutes
        sont parties (le driver d'EFDE attend après une écriture d'adresse)."""
        e = self.ecart if ecart is None else ecart
        for t in trames:
            self._file.append((t, e, None))
        if ensuite is not None:
            self._file.append((None, e, ensuite))
        self._suivante()

    def vider(self):
        """Oublie ce qui n'est pas encore parti (page fermée, carte perdue)."""
        self._file.clear()
        self._minuteur.stop()

    @property
    def en_attente(self):
        return len(self._file)

    def _suivante(self):
        while self._file:
            trame, ecart, ensuite = self._file[0]
            reste = self._derniere + ecart - time.monotonic()
            if reste > 0:
                if not self._minuteur.isActive():
                    self._minuteur.start(max(1, round(reste * 1000)))
                return
            self._file.popleft()
            if trame is None:
                self._derniere = time.monotonic()
                ensuite()
                continue
            try:
                self._ecrire(trame)
            except OSError as e:
                self.vider()
                self._erreur(tr("écriture impossible : {erreur}").format(erreur=e))
                return
            self._derniere = time.monotonic()
