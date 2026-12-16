"""Fenêtre « Programmer cette carte » : téléverse le programme générique Pepit sur un
Arduino (Nano, D1 mini), depuis la page Cartes (mise à jour) ou Périphériques (première
fois). Le port est réservé auprès du concentrateur le temps du téléversement : ni le
cockpit ni le banc ne l'ouvrent."""

import os
import threading

from PySide6.QtCore import QProcess, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from ..hw import nano, programmer
from ..langues import tr


def _ouvert_par_pepit(port):
    """Ce processus (le cockpit, une carte du profil) a-t-il ce port ouvert ?"""
    try:
        cible = os.path.realpath(port)
        return any(os.readlink(f"/proc/self/fd/{fd}") == cible
                   for fd in os.listdir("/proc/self/fd"))
    except OSError:
        return False


class ProgrammerDialog(QDialog):
    termine = Signal(bool)          # True : la carte a reçu le programme
    _identifiee = Signal(str, object)

    def __init__(self, port, hub=None, carte=None, version_carte=None, parent=None,
                 vid_pid=None, utilisation=""):
        super().__init__(parent)
        self.port, self.hub, self.vid_pid = port, hub, vid_pid
        self.utilisation = utilisation          # qui l'utilise dans Pepit (« carte radar… »)
        self.setWindowTitle(tr("Programmer la carte"))
        self.resize(640, 460)
        self.proc = None
        self._etapes = []            # commandes restantes : [(texte, argv, modèle)]
        self._sortie = ""
        lay = QVBoxLayout(self)
        fournie = programmer.version_fournie()
        intro = tr("Téléverse le programme générique Pepit (version {version}) sur la carte"
                   " branchée sur {port}. Le câblage, l'écran et les assignations restent"
                   " réglés dans Pepit : rien d'autre à faire ensuite.").format(
            version=fournie or '?', port=port)
        if version_carte:
            intro += "\n" + tr("La carte a aujourd'hui la version {version}.").format(
                version=version_carte)
        texte = QLabel(intro)
        texte.setWordWrap(True)
        lay.addWidget(texte)
        ligne = QHBoxLayout()
        ligne.addWidget(QLabel(tr("Carte :")))
        self.modele = QComboBox()
        cle = programmer.PAR_CARTE.get(carte)
        if not cle:                              # carte inconnue : à choisir, pas de défaut
            self.modele.addItem(tr("— choisissez la carte —"), None)
        for m in programmer.MODELES.values():
            self.modele.addItem(m.nom, m.cle)
        if cle:
            self.modele.setCurrentIndex(self.modele.findData(cle))
        self.modele.currentIndexChanged.connect(self._verifier)
        ligne.addWidget(self.modele, 1)
        lay.addLayout(ligne)
        # ce que contient la carte : un téléversement l'efface
        self.contenu = QLabel(tr("Programme actuel de la carte : lecture…"))
        self.contenu.setWordWrap(True)
        lay.addWidget(self.contenu)
        self.effacer = QCheckBox(tr("Je veux effacer ce programme et le remplacer par le"
                                    " programme générique Pepit"))
        self.effacer.hide()
        self.effacer.toggled.connect(lambda _on: self._verifier())
        lay.addWidget(self.effacer)
        self._contenu = None                     # (sorte, détail) : voir programmer.identifier
        self.etat = QLabel()
        self.etat.setWordWrap(True)
        lay.addWidget(self.etat)
        self.journal = QPlainTextEdit()
        self.journal.setReadOnly(True)
        self.journal.setFont(QFont("monospace", 9))
        lay.addWidget(self.journal, 1)
        boutons = QHBoxLayout()
        boutons.addStretch()
        self.go = QPushButton(tr("Programmer"))
        self.go.clicked.connect(self.demarrer)
        self.fermer = QPushButton(tr("Fermer"))
        self.fermer.clicked.connect(self.close)
        boutons.addWidget(self.go)
        boutons.addWidget(self.fermer)
        lay.addLayout(boutons)
        self._identifiee.connect(self._contenu_lu)
        if carte:                                 # page Cartes : la carte s'est présentée
            self._contenu_lu(programmer.GENERIQUE, {"version": version_carte, "carte": carte})
        else:
            self._identifier()
        self._verifier()

    def _identifier(self):
        """Demande à la carte ce qu'elle contient, dans un fil (quelques secondes)."""
        carte = self.hub.cards.get(self.port) if self.hub is not None else None
        accueil = getattr(carte, "nano", None)
        if accueil:                               # déjà ouverte par Pepit : elle s'est présentée
            self._contenu_lu(programmer.GENERIQUE, accueil)
            return
        if self.utilisation or _ouvert_par_pepit(self.port):
            self._contenu_lu(programmer.OCCUPEE,
                             tr("c'est la {qui}").format(qui=self.utilisation)
                             if self.utilisation else
                             tr("utilisée par le cockpit de Pepit (une carte du profil chargé)"))
            return
        threading.Thread(target=lambda: self._identifiee.emit(*programmer.identifier(self.port)),
                         daemon=True).start()

    def _contenu_lu(self, sorte, detail):
        self._contenu = (sorte, detail)
        self.effacer.setVisible(sorte == programmer.AUTRE)
        if sorte == programmer.GENERIQUE:
            v = (detail or {}).get("version")
            self.contenu.setText(
                tr("Programme actuel : le programme générique Pepit, version {version}. Il sera"
                   " remplacé par la version fournie ; les réglages restent dans Pepit.")
                .format(version=v) if v else
                tr("Programme actuel : le programme générique Pepit. Il sera remplacé par la"
                   " version fournie ; les réglages restent dans Pepit."))
            cle = programmer.PAR_CARTE.get((detail or {}).get("carte"))
            if cle and self.modele.findData(None) >= 0:
                self.modele.removeItem(self.modele.findData(None))
                self.modele.setCurrentIndex(self.modele.findData(cle))
        elif sorte == programmer.AUTRE:
            self.contenu.setText(tr("<b>Attention : cette carte a déjà un autre programme</b>,"
                                    " qui répond : « {reponse} ». Le programmer l'effacera (le"
                                    " radar, un afficheur…). Ne continuez que si c'est bien"
                                    " voulu.").format(reponse=" / ".join(detail)))
        elif sorte == programmer.MUET:
            self.contenu.setText(tr("Programme actuel : rien n'a répondu. C'est normal pour une"
                                    " carte neuve ; si elle a un programme à vous qui ne parle"
                                    " pas sur le port série, il sera effacé."))
        else:
            self.contenu.setText(tr("<b>La carte est occupée</b> : {detail}. Rien ne peut s'y"
                                    " écrire tant qu'elle l'est.").format(detail=detail))
        self._verifier()

    def _cle(self):
        return self.modele.currentData()

    def _verifier(self):
        """État avant de commencer : contenu de la carte, modèle choisi, outil présent,
        programme compilé disponible."""
        cle = self._cle()
        autre = programmer.non_programmable(self.vid_pid)
        if autre:
            self.etat.setText(autre)
            self.go.setEnabled(False)
            self.modele.setEnabled(False)
            return False
        if self._contenu is None:
            self.etat.setText(tr("Lecture du programme actuel de la carte…"))
            self.go.setEnabled(False)
            return False
        if self._contenu[0] == programmer.OCCUPEE:
            self.etat.setText(tr("C'est une carte de votre cockpit, avec son propre programme :"
                                 " il n'y a rien à programmer ici.") if self.utilisation else
                              tr("Quittez d'abord ce qui l'utilise (ou choisissez un profil qui"
                                 " ne l'utilise pas), puis rouvrez cette fenêtre."))
            self.go.setEnabled(False)
            return False
        if self._contenu[0] == programmer.AUTRE and not self.effacer.isChecked():
            self.etat.setText(tr("Cochez la case ci-dessus pour effacer ce programme."))
            self.go.setEnabled(False)
            return False
        if cle is None:
            self.etat.setText(tr("Choisissez la carte : Arduino Nano, ou Wemos D1 mini."))
            self.go.setEnabled(False)
            return False
        manque = programmer.outil_manquant(cle)
        if manque:
            self.etat.setText(tr("Impossible pour l'instant : {raison}").format(raison=manque))
            self.go.setEnabled(False)
            return False
        if programmer.fichier(cle) is None and programmer.commande_compiler(cle) is None:
            self.etat.setText(tr("Programme compilé introuvable pour cette carte (dossier"
                                 " firmware/ d'une version publiée), et PlatformIO n'est pas là"
                                 " pour le compiler."))
            self.go.setEnabled(False)
            return False
        self.etat.setText(tr("Prêt. Pendant le téléversement, la carte disparaît de Pepit"
                             " quelques secondes."))
        self.go.setEnabled(True)
        return True

    # ------------------------------------------------------------------ déroulement
    def demarrer(self):
        if not self._verifier():
            return
        cle = self._cle()
        self._etapes = []
        if programmer.fichier(cle) is None:
            self._etapes.append((tr("Compilation (PlatformIO)…"),
                                 programmer.commande_compiler(cle), cle))
        self._etapes.append((tr("Téléversement…"), None, cle))   # commande : fichier connu après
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
            self._ecrire(tr("Impossible de lancer la commande : {err}").format(
                err=proc.errorString()) + "\n")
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
            self._ecrire("\n" + tr("Pas de réponse à 115200 bauds : nouvel essai avec l'ancien"
                                    " chargeur (57600 bauds).") + "\n")
            self.modele.setCurrentIndex(self.modele.findData("nano_ancien"))
            self._etapes = [(tr("Téléversement (ancien chargeur)…"), None, "nano_ancien")]
            self._suivante()
            return
        self._terminer(code == 0)

    def _terminer(self, ok):
        if self.hub is not None:
            self.hub.liberer(self.port)
        nano.sondeur().oublier(self.port)             # resondée : sa nouvelle présentation
        self.modele.setEnabled(True)
        self._verifier()
        if ok:
            self.etat.setText(tr("Programme téléversé. La carte réapparaît dans la page Cartes"
                                 " dans quelques secondes."))
        else:
            self.etat.setText(tr("Échec du téléversement : voir le journal ci-dessous."
                                 " Débrancher et rebrancher la carte puis réessayer règle"
                                 " souvent le problème (erreur « -71 », port occupé)."))
        self.termine.emit(ok)

    def closeEvent(self, event):
        if self.proc is not None:                     # fermé en cours : on arrête tout
            self.proc.kill()
            self.proc.waitForFinished(2000)
            self.proc = None
            self._terminer(False)
        super().closeEvent(event)
