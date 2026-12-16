"""Fenêtre « Rapport de diagnostic » : le texte de pepit/diagnostic.py, à relire (et
modifier) avant de le copier ou de l'enregistrer pour le forum."""

import logging
from pathlib import Path

from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from .. import diagnostic
from ..langues import tr

FORUM = "https://avrobb.org/forum/15-pepit"

log = logging.getLogger(__name__)


def rassembler(pepit):
    """Données du rapport, prises dans l'application ouverte (pages, concentrateur, USB)."""
    d = diagnostic.Donnees()
    panel = pepit.pages.get("simulateur")
    if panel is not None:
        d.profil = getattr(panel, "path", "") or ""
        d.erreur_profil = getattr(panel, "erreur", None) or ""
        engine = getattr(panel, "engine", None)
        if engine is not None:
            d.etat_cartes = dict(engine.status)
            d.sim_connecte = bool(engine.sim_connected)
            try:
                d.avion = engine.aircraft or ""
            except Exception:
                log.warning("avion chargé illisible pour le rapport", exc_info=True)
                d.avion = ""
        journal = getattr(panel, "log", None)       # pas « log » : c'est le logger du module
        if journal is not None:
            d.journal = [journal.item(i).text() for i in range(min(journal.count(),
                                                                   diagnostic.LIGNES_JOURNAL))]
    for det in pepit.hub.present:
        carte = pepit.hub.cards.get(det.info.path)
        d.detectees.append((det.label, det.info.usb_port, det.info.path,
                            getattr(carte, "nano", None) if carte is not None else None))
    from ..app.lenteurs import dernieres
    d.lenteurs = dernieres()
    from .. import journal
    d.pepit_log = journal.fin(60)
    for dev in pepit.usb.devices:
        noeuds = ", ".join(f"{n.name} {'ok' if n.access else 'refusé'}" for n in dev.nodes)
        d.usb.append((dev.name, dev.vid_pid, dev.port, dev.access, noeuds))
    return d


class DiagnosticDialog(QDialog):
    def __init__(self, texte, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Rapport de diagnostic"))
        self.resize(760, 600)
        lay = QVBoxLayout(self)
        intro = QLabel(tr("Ce rapport aide à comprendre un problème sans avoir accès à votre"
                          " PC. Relisez-le : rien de personnel n'y figure (votre dossier"
                          " personnel est remplacé par « ~ »), et vous pouvez retirer ce que"
                          " vous voulez avant de le copier. Collez-le dans votre message sur le"
                          " <a href='{forum}'>forum de Pepit</a>.").format(forum=FORUM))
        intro.setWordWrap(True)
        intro.setOpenExternalLinks(True)
        lay.addWidget(intro)
        self.texte = QPlainTextEdit(texte)
        self.texte.setFont(QFont("monospace", 9))
        lay.addWidget(self.texte, 1)
        self.etat = QLabel()
        lay.addWidget(self.etat)
        boutons = QHBoxLayout()
        boutons.addStretch()
        copier = QPushButton(tr("Copier"))
        copier.clicked.connect(self.copier)
        enregistrer = QPushButton(tr("Enregistrer…"))
        enregistrer.clicked.connect(self.enregistrer)
        fermer = QPushButton(tr("Fermer"))
        fermer.clicked.connect(self.close)
        for b in (copier, enregistrer, fermer):
            boutons.addWidget(b)
        lay.addLayout(boutons)

    def copier(self):
        QGuiApplication.clipboard().setText(self.texte.toPlainText())
        self.etat.setText(tr("Copié : collez-le dans votre message (Ctrl+V)."))

    def enregistrer(self):
        chemin, _ = QFileDialog.getSaveFileName(
            self, tr("Enregistrer le rapport"), str(Path.home() / "rapport-pepit.txt"),
            tr("Texte (*.txt)"))
        if chemin:
            try:
                Path(chemin).write_text(self.texte.toPlainText(), encoding="utf-8")
                self.etat.setText(tr("Enregistré : {chemin}").format(
                    chemin=diagnostic.anonyme(chemin)))
            except OSError as e:
                self.etat.setText(tr("Impossible d'enregistrer : {err}").format(err=e))
