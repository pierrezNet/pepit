"""Nouvelles versions de Pepit : vérifier (avec l'accord de l'utilisateur) et installer.

La vérification est une requête à l'API de GitHub, dans un fil, au plus une fois par jour,
seulement si l'utilisateur l'a acceptée (question posée une fois, au premier lancement
d'une version installée). L'installation lance « python -m pepit.maj installer » et en
montre la sortie ; Pepit se relance ensuite sur la nouvelle version.
"""

import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from .. import __version__, maj
from ..chemins import PROGRAMME
from ..langues import tr

JOUR = 24 * 3600


class Verifieur(QObject):
    """Vérifie la dernière version publiée ; `resultat` (depuis n'importe quel fil) :
    (Publication ou None, texte d'erreur ou « »)."""
    resultat = Signal(object, str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.publication = None          # dernière trouvée, si plus récente
        self.resultat.connect(self._retenir)

    def accord(self):
        """True, False, ou None si la question n'a pas encore été posée."""
        v = self.settings.value("maj/accord")
        return None if v is None else str(v).lower() in ("true", "1")

    def demander_accord(self, parent):
        rep = QMessageBox.question(
            parent, tr("Nouvelles versions de Pepit"),
            tr("Pepit peut vérifier à son lancement, une fois par jour au plus, si une nouvelle"
               " version a été publiée.\n\nC'est une seule requête à GitHub, qui ne transmet"
               " rien sur vous ni sur votre cockpit. Vous pourrez changer d'avis à tout moment,"
               " et vérifier à la main : menu de l'icône Pepit, « Chercher les nouvelles"
               " versions au lancement ».\n\nVérifier automatiquement ?"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        self.settings.setValue("maj/accord", rep == QMessageBox.Yes)
        return rep == QMessageBox.Yes

    def changer_accord(self, oui):
        """Réponse changée (menu de l'icône) ; acceptée : la prochaine vérification peut
        partir tout de suite, sans attendre le délai d'un jour."""
        self.settings.setValue("maj/accord", bool(oui))
        if oui:
            self.settings.setValue("maj/derniere", 0)

    def peut_verifier(self, maintenant=None):
        derniere = float(self.settings.value("maj/derniere", 0) or 0)
        return self.accord() is True and (maintenant or time.time()) - derniere > JOUR

    def verifier(self):
        """Lance la vérification dans un fil (résultat par le signal `resultat`)."""
        self.settings.setValue("maj/derniere", time.time())

        def fil():
            try:
                p = maj.derniere()
                self.resultat.emit(p if p is not None and maj.plus_recente(p.version) else None,
                                   "")
            except OSError as e:
                self.resultat.emit(None, str(e))
        threading.Thread(target=fil, name="pepit-maj", daemon=True).start()

    def _retenir(self, publication, _erreur):
        if publication is not None:
            self.publication = publication


class MajDialog(QDialog):
    """Nouveautés de la version publiée ; « Mettre à jour », puis « Relancer Pepit »."""
    relancer = Signal()

    def __init__(self, publication, parent=None):
        super().__init__(parent)
        self.publication = publication
        self.setWindowTitle(tr("Mettre à jour Pepit"))
        self.resize(640, 480)
        self.proc = None
        lay = QVBoxLayout(self)
        installe = maj.installation() is not None
        titre = QLabel(tr("<h3>Pepit {version} est disponible</h3>Version installée :"
                          " {installee}.").format(version=publication.version,
                                                  installee=__version__)
                       + ("" if installe else tr("<br><b>Pepit tourne depuis un clone git :"
                                                 " mettez-le à jour avec « git pull ».</b>")))
        titre.setWordWrap(True)
        lay.addWidget(titre)
        self.texte = QPlainTextEdit(publication.notes or tr("(pas de notes de version)"))
        self.texte.setReadOnly(True)
        lay.addWidget(self.texte, 1)
        lien = QLabel(tr('<a href="{page}">La publication sur GitHub</a>').format(
            page=publication.page))
        lien.setOpenExternalLinks(True)
        lay.addWidget(lien)
        self.etat = QLabel(tr("Vos réglages (~/Pepit) ne sont pas touchés ; la version"
                              " actuelle est gardée."))
        self.etat.setWordWrap(True)
        lay.addWidget(self.etat)
        boutons = QHBoxLayout()
        boutons.addStretch()
        self.go = QPushButton(tr("Mettre à jour"))
        self.go.setEnabled(installe)
        self.go.clicked.connect(self.mettre_a_jour)
        self.relance = QPushButton(tr("Relancer Pepit"))
        self.relance.setVisible(False)
        self.relance.clicked.connect(self.relancer.emit)
        fermer = QPushButton(tr("Plus tard"))
        fermer.clicked.connect(self.close)
        for b in (self.go, self.relance, fermer):
            boutons.addWidget(b)
        lay.addLayout(boutons)

    def mettre_a_jour(self):
        self.go.setEnabled(False)
        self.texte.clear()
        self.texte.setFont(QFont("monospace", 9))
        self.etat.setText(tr("Téléchargement et installation… (PySide6 peut prendre une"
                             " minute)"))
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        env = self.proc.processEnvironment()
        env.insert("PYTHONPATH", str(PROGRAMME))
        self.proc.setProcessEnvironment(env)
        self.proc.readyRead.connect(lambda: self.texte.appendPlainText(
            bytes(self.proc.readAll()).decode("utf-8", "replace").rstrip()))
        self.proc.finished.connect(self._fini)
        self.proc.start(sys.executable, ["-m", "pepit.maj", "installer"])

    def _fini(self, code, _status):
        if code == 0:
            self.etat.setText(tr("Pepit {version} est installé. Relancez Pepit pour"
                                 " l'utiliser.").format(version=self.publication.version))
            self.relance.setVisible(True)
        else:
            self.etat.setText(tr("La mise à jour a échoué (voir ci-dessus) ; la version"
                                 " actuelle reste en place."))
            self.go.setEnabled(True)


def commande_relance(page):
    """Relancer Pepit sur la version courante, une fois celle-ci quittée (l'instance unique
    refuserait une seconde instance tant que la première tourne)."""
    lanceur = Path.home() / ".local" / "bin" / f"pepit-{page}"
    return ["/bin/sh", "-c", f'sleep 2; exec "{lanceur}"']
