"""Vue d'une carte que le cockpit relie lui-même (port série, IOCP en wifi ou par USB,
tablette, écran du PC) : la page Cartes ne peut pas l'ouvrir comme une carte USB ; elle
montre son état, ce que le cockpit en sait, et propose un essai (tout lui renvoyer)."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QGroupBox, QLabel, QPushButton, QVBoxLayout, QWidget

from ..langues import tr


class RelaisView(QWidget):
    health_changed = Signal()

    def __init__(self, cid, contexte, parent=None):
        super().__init__(parent)
        self.cid, self.ctx = cid, contexte
        self._etat = ("erreur", "")
        lay = QVBoxLayout(self)
        self.titre = QLabel()
        f = self.titre.font()
        f.setPointSize(f.pointSize() + 6)
        f.setBold(True)
        self.titre.setFont(f)
        self.titre.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.titre)
        aide = QLabel(tr("Cette carte est reliée par le cockpit (page Simulateur), pas par le"
                         " câble USB comme les cartes du haut de la liste : Pepit ne peut pas"
                         " la tester entrée par entrée. Voici ce que le cockpit en sait."))
        aide.setWordWrap(True)
        lay.addWidget(aide)
        boite = QGroupBox(tr("État"))
        bl = QVBoxLayout(boite)
        self.etat = QLabel()
        self.etat.setWordWrap(True)
        self.etat.setStyleSheet("font-size:16px; font-weight:bold;")
        bl.addWidget(self.etat)
        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bl.addWidget(self.details)
        lay.addWidget(boite)
        self.essai = QPushButton(tr("Tout lui renvoyer (essai)"))
        self.essai.setToolTip(tr("Renvoie tout ce que le cockpit affiche sur cette carte :"
                                 " l'image du radar, les valeurs d'un afficheur"))
        self.essai.clicked.connect(self._renvoyer)
        lay.addWidget(self.essai, 0, Qt.AlignLeft)
        self.resultat = QLabel()
        lay.addWidget(self.resultat)
        lay.addStretch()
        self.timer = QTimer(self, interval=1000, timeout=self.rafraichir)

    def start(self):
        self.rafraichir()
        self.timer.start()

    def stop(self):
        self.timer.stop()

    def _carte(self):
        return next((c for c in self.ctx.relais() if c["id"] == self.cid), None)

    def rafraichir(self):
        c = self._carte()
        if c is None:
            self.titre.setText(self.cid)
            self.etat.setText(tr("Plus dans le profil chargé."))
            self.details.clear()
            self.essai.hide()
            nouveau = ("erreur", tr("plus dans le profil"))
        else:
            self.titre.setText(c["id"])
            self.etat.setText(c["etat_affiche"] or "—")
            lignes = [tr("Liaison : {liaison} (produit {produit})").format(
                liaison=c["liaison"], produit=c["produit"])]
            if c["instruments"]:
                lignes.append(tr("Instruments : {liste}").format(
                    liste=", ".join(c["instruments"])))
            lignes += c["details"]
            self.details.setText("\n".join(lignes))
            self.essai.setVisible(c["renvoyable"])
            relie = c["etat"].startswith("connectée")
            nouveau = ("pilotée" if relie else "erreur", c["etat_affiche"])
        if nouveau != self._etat:
            self._etat = nouveau
            self.health_changed.emit()

    def health(self):
        return self._etat

    def _renvoyer(self):
        ok = self.ctx.renvoyer(self.cid)
        self.resultat.setText(tr("Envoyé : la carte doit tout réafficher.") if ok else
                              tr("La carte n'est pas reliée en ce moment : rien n'a été"
                                 " envoyé."))
