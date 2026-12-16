"""Vue d'une carte que le cockpit relie lui-même (port série, IOCP en wifi ou par USB,
tablette, écran du PC) : la page Cartes ne peut pas l'ouvrir comme une carte USB ; elle
montre son état, ce que le cockpit en sait, et propose un essai (tout lui renvoyer)."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from ..langues import tr
from .briques import EnteteDetail
from .carte import ETAT_BRIQUE


class RelaisView(QWidget):
    health_changed = Signal()

    def __init__(self, cid, contexte, parent=None):
        super().__init__(parent)
        self.cid, self.ctx = cid, contexte
        self._etat = ("erreur", "")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)
        self.entete = EnteteDetail(tr("Détails techniques : liaison, instruments"))
        lay.addWidget(self.entete)
        aide = QLabel(tr("Cette carte est reliée par le cockpit (page Simulateur), pas par le"
                         " câble USB comme les cartes du haut de la liste : Pepit ne peut pas"
                         " la tester entrée par entrée. Voici ce que le cockpit en sait."))
        aide.setProperty("role", "secondaire")
        aide.setWordWrap(True)
        lay.addWidget(aide)
        self.etat = QLabel()                    # l'état complet, tel que le cockpit le dit
        self.etat.setWordWrap(True)
        self.etat.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.etat)
        self.essai = QPushButton(tr("Tout lui renvoyer (essai)"))
        self.essai.setToolTip(tr("Renvoie tout ce que le cockpit affiche sur cette carte :"
                                 " l'image du radar, les valeurs d'un afficheur"))
        self.essai.clicked.connect(self._renvoyer)
        lay.addWidget(self.essai, 0, Qt.AlignLeft)
        self.resultat = QLabel()
        self.resultat.setProperty("role", "secondaire")
        lay.addWidget(self.resultat)
        lay.addStretch()
        self.timer = QTimer(self, interval=1000, timeout=self.rafraichir)

    @property
    def titre(self):
        return self.entete.titre

    @property
    def details(self):
        return self.entete.details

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
            self.entete.regler(self.cid, "debranche", tr("plus dans le profil chargé"))
            self.etat.clear()
            self.essai.hide()
            nouveau = ("erreur", tr("plus dans le profil"))
        else:
            relie = c["etat"].startswith("connectée")
            etat = ("pilotée" if relie else
                    "attente" if c["etat"].startswith("en attente") else "erreur")
            lignes = [tr("Liaison : {liaison} (produit {produit})").format(
                liaison=c["liaison"], produit=c["produit"])]
            if c["instruments"]:
                lignes.append(tr("Instruments : {liste}").format(
                    liste=", ".join(c["instruments"])))
            lignes += c["details"]
            self.entete.regler(c["id"], ETAT_BRIQUE[etat],
                               tr("reliée par le cockpit") if relie else
                               tr("en attente") if etat == "attente" else tr("pas reliée"),
                               c["liaison"], "\n".join(lignes))
            self.etat.setText(c["etat_affiche"] or "—")
            self.essai.setVisible(c["renvoyable"])
            nouveau = (etat, c["etat_affiche"])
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
