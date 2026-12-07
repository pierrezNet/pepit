"""Fenêtre « Programmer cette carte » : téléverse le programme générique Pepit sur un
Arduino (Nano, D1 mini), depuis la page Cartes (mise à jour) ou Périphériques (première
fois). Le port est réservé auprès du concentrateur le temps du téléversement : ni le
cockpit ni le banc ne l'ouvrent."""

from PySide6.QtCore import QProcess, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from ..hw import nano, programmer


class ProgrammerDialog(QDialog):
    termine = Signal(bool)          # True : la carte a reçu le programme

    def __init__(self, port, hub=None, carte=None, version_carte=None, parent=None,
                 vid_pid=None):
        super().__init__(parent)
        self.port, self.hub, self.vid_pid = port, hub, vid_pid
        self.setWindowTitle("Programmer la carte")
        self.resize(640, 460)
        self.proc = None
        self._etapes = []            # commandes restantes : [(texte, argv, modèle)]
        self._sortie = ""
        lay = QVBoxLayout(self)
        fournie = programmer.version_fournie()
        intro = (f"Téléverse le programme générique Pepit (version {fournie or '?'}) sur la"
                 f" carte branchée sur {port}. Le câblage, l'écran et les assignations restent"
                 " réglés dans Pepit : rien d'autre à faire ensuite.")
        if version_carte:
            intro += f"\nLa carte a aujourd'hui la version {version_carte}."
        texte = QLabel(intro)
        texte.setWordWrap(True)
        lay.addWidget(texte)
        ligne = QHBoxLayout()
        ligne.addWidget(QLabel("Carte :"))
        self.modele = QComboBox()
        for m in programmer.MODELES.values():
            self.modele.addItem(m.nom, m.cle)
        cle = programmer.PAR_CARTE.get(carte)
        if cle:
            self.modele.setCurrentIndex(self.modele.findData(cle))
        self.modele.currentIndexChanged.connect(self._verifier)
        ligne.addWidget(self.modele, 1)
        lay.addLayout(ligne)
        self.etat = QLabel()
        self.etat.setWordWrap(True)
        lay.addWidget(self.etat)
        self.journal = QPlainTextEdit()
        self.journal.setReadOnly(True)
        self.journal.setFont(QFont("monospace", 9))
        lay.addWidget(self.journal, 1)
        boutons = QHBoxLayout()
        boutons.addStretch()
        self.go = QPushButton("Programmer")
        self.go.clicked.connect(self.demarrer)
        self.fermer = QPushButton("Fermer")
        self.fermer.clicked.connect(self.close)
        boutons.addWidget(self.go)
        boutons.addWidget(self.fermer)
        lay.addLayout(boutons)
        self._verifier()

    def _cle(self):
        return self.modele.currentData()

    def _verifier(self):
        """État avant de commencer : outil présent, programme compilé disponible."""
        cle = self._cle()
        autre = programmer.non_programmable(self.vid_pid)
        if autre:
            self.etat.setText(autre)
            self.go.setEnabled(False)
            self.modele.setEnabled(False)
            return False
        manque = programmer.outil_manquant(cle)
        if manque:
            self.etat.setText(f"Impossible pour l'instant : {manque}")
            self.go.setEnabled(False)
            return False
        if programmer.fichier(cle) is None and programmer.commande_compiler(cle) is None:
            self.etat.setText("Programme compilé introuvable pour cette carte (dossier firmware/"
                              " d'une version publiée), et PlatformIO n'est pas là pour le"
                              " compiler.")
            self.go.setEnabled(False)
            return False
        self.etat.setText("Prêt. Pendant le téléversement, la carte disparaît de Pepit quelques"
                          " secondes.")
        self.go.setEnabled(True)
        return True

    # ------------------------------------------------------------------ déroulement
    def demarrer(self):
        if not self._verifier():
            return
        cle = self._cle()
        self._etapes = []
        if programmer.fichier(cle) is None:
            self._etapes.append(("Compilation (PlatformIO)…", programmer.commande_compiler(cle), cle))
        self._etapes.append(("Téléversement…", None, cle))   # commande : fichier connu après
        self.go.setEnabled(False)
        self.modele.setEnabled(False)
        if self.hub is not None:
            self.hub.reserver(self.port)              # cockpit et banc lâchent le port
        self._suivante()

    def _suivante(self):
        texte, argv, cle = self._etapes.pop(0)
        if argv is None:
            argv = programmer.commande(cle, self.port, programmer.fichier(cle))
        self.etat.setText(texte)
        self._ecrire(f"$ {' '.join(argv)}\n")
        self._sortie = ""
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyRead.connect(self._lire)
        proc = self.proc
        proc.finished.connect(lambda code, _s, c=cle, p=proc: self._fini(code, c, p))
        proc.errorOccurred.connect(lambda err, c=cle, p=proc: self._erreur(err, c, p))
        self.proc.start(argv[0], argv[1:])

    def _lire(self):
        texte = bytes(self.proc.readAll()).decode("utf-8", "replace")
        self._sortie += texte
        self._ecrire(texte)

    def _ecrire(self, texte):
        self.journal.moveCursor(self.journal.textCursor().MoveOperation.End)
        self.journal.insertPlainText(texte)
        self.journal.ensureCursorVisible()

    def _erreur(self, err, cle, proc):
        if err == QProcess.FailedToStart:             # sinon « finished » suit
            self._ecrire(f"Impossible de lancer la commande : {proc.errorString()}\n")
            self._fini(-1, cle, proc)

    def _fini(self, code, cle, proc):
        if proc is not self.proc:                     # déjà traité
            return
        self.proc.deleteLater()
        self.proc = None
        if code == 0 and self._etapes:
            self._suivante()
            return
        if code != 0 and cle == "nano" and programmer.ancien_chargeur(self._sortie):
            self._ecrire("\nPas de réponse à 115200 bauds : nouvel essai avec l'ancien"
                         " chargeur (57600 bauds).\n")
            self.modele.setCurrentIndex(self.modele.findData("nano_ancien"))
            self._etapes = [("Téléversement (ancien chargeur)…", None, "nano_ancien")]
            self._suivante()
            return
        self._terminer(code == 0)

    def _terminer(self, ok):
        if self.hub is not None:
            self.hub.liberer(self.port)
        nano.sondeur().oublier(self.port)             # resondée : sa nouvelle présentation
        self.modele.setEnabled(True)
        self.go.setEnabled(True)
        if ok:
            self.etat.setText("Programme téléversé. La carte réapparaît dans la page Cartes"
                              " dans quelques secondes.")
        else:
            self.etat.setText("Échec du téléversement : voir le journal ci-dessous. Débrancher"
                              " et rebrancher la carte puis réessayer règle souvent le problème"
                              " (erreur « -71 », port occupé).")
        self.termine.emit(ok)

    def closeEvent(self, event):
        if self.proc is not None:                     # fermé en cours : on arrête tout
            self.proc.kill()
            self.proc.waitForFinished(2000)
            self.proc = None
            self._terminer(False)
        super().closeEvent(event)
