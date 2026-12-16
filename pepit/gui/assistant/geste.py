"""Étape 1 de l'assistant : le geste — on actionne une commande du cockpit, Pepit la reconnaît."""

import logging
import os

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QPushButton, QRadioButton,
                               QVBoxLayout, QWidget)

from ... import langues
from ...langues import tr
from ...logic import assign

from .communs import CONSIGNES, _usb

log = logging.getLogger(__name__)


class PageGeste:
    # ------------------------------------------------------------ 1. le geste
    def _page_geste(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.profil_info = QLabel()                  # dans quel profil l'assistant écrit
        self.profil_info.setWordWrap(True)
        lay.addWidget(self.profil_info)
        self.consigne = QLabel(langues.tr(CONSIGNES[None]) + "\n\n" + "\n".join(
            langues.tr(v) for k, v in CONSIGNES.items() if k))
        self.consigne.setWordWrap(True)
        lay.addWidget(self.consigne)
        self.reconnu = QLabel(tr("En attente…"))
        self.reconnu.setWordWrap(True)
        f = self.reconnu.font()
        f.setPointSize(f.pointSize() + 6)
        f.setBold(True)
        self.reconnu.setFont(f)
        self.reconnu.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.reconnu, 1)
        # interrupteur ou poussoir : la durée ne suffit pas toujours (un interrupteur basculé
        # puis remis vite ressemble à un appui) ; on peut corriger
        self.type_choix = QWidget()
        tl = QHBoxLayout(self.type_choix)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(QLabel(tr("C'est :")))
        self.type_inter = QRadioButton(tr("un interrupteur (il reste dans sa position)"))
        self.type_pous = QRadioButton(tr("un poussoir (il revient seul)"))
        groupe_type = QButtonGroup(self.type_choix)
        for b in (self.type_inter, self.type_pous):
            groupe_type.addButton(b)
            tl.addWidget(b)
        tl.addStretch()
        self.type_inter.toggled.connect(self._type_corrige)
        self.type_choix.hide()
        lay.addWidget(self.type_choix)
        # interrupteur : sa position actuelle, pour ne pas inverser ON et OFF
        self.position = QWidget()
        pl = QHBoxLayout(self.position)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(QLabel(tr("Dans quelle position est-il maintenant ?")))
        self.pos_on, self.pos_off = QRadioButton("ON"), QRadioButton("OFF")
        self.pos_on.setChecked(True)
        groupe = QButtonGroup(self.position)
        for b in (self.pos_on, self.pos_off):
            groupe.addButton(b)
            pl.addWidget(b)
        pl.addStretch()
        self.position.hide()
        lay.addWidget(self.position)
        self.avertissement = QLabel()
        self.avertissement.setWordWrap(True)
        self.avertissement.setStyleSheet("color:#e0a030; font-weight:bold;")
        lay.addWidget(self.avertissement)
        self.supprimer_btn = QPushButton(tr("Supprimer cette affectation"))
        self.supprimer_btn.setToolTip(tr("Retire de assignations.yaml la commande que l'assistant"
                                         " avait mise sur cette entrée, et recharge le profil"))
        self.supprimer_btn.clicked.connect(self._supprimer)
        self.supprimer_btn.hide()
        lay.addWidget(self.supprimer_btn, 0, Qt.AlignLeft)
        again = QPushButton(tr("Recommencer"))
        again.clicked.connect(self._recommencer)
        lay.addWidget(again, 0, Qt.AlignLeft)
        return w

    def _profil_texte(self):
        """« Profil : ma-radio » ; avertit si ce n'est pas le profil de l'avion chargé."""
        if not self.ctx:
            return ""
        nom = os.path.basename(os.path.normpath(self.ctx.profile_path()))
        cockpit = self.ctx.cockpit()
        declares = (cockpit.sim or {}).get("aircraft", ()) if cockpit else ()
        avion = self.ctx.aircraft() if hasattr(self.ctx, "aircraft") else ""
        texte = tr("La commande sera enregistrée dans le profil <b>{nom}</b>.").format(nom=nom)
        if avion and declares and avion not in declares:
            texte += " " + tr("<span style='color:#e0a030'>X-Plane a chargé le {avion}, mais ce"
                              " profil est celui du {avions}.</span>").format(
                                  avion=avion, avions=', '.join(declares))
        elif avion and not declares:
            texte += " " + tr("<span style='color:#e0a030'>Ce profil ne déclare pas d'avion ;"
                              " X-Plane a chargé le {avion}. Pour un profil propre au {avion} :"
                              " page Simulateur, « Créer le profil du {avion} ».</span>").format(
                                  avion=avion)
        return texte

    def _type_corrige(self, _on=None):
        """L'utilisateur corrige : interrupteur ou poussoir."""
        if self.detection is None or self.detection.kind not in ("interrupteur", "poussoir"):
            return
        kind = "interrupteur" if self.type_inter.isChecked() else "poussoir"
        self._type_force = kind
        if kind == self.detection.kind:
            return
        self.detection = replace(self.detection, kind=kind, message="")
        self.reconnu.setText(self.detection.describe().capitalize())
        self.position.setVisible(kind == "interrupteur")

    def _recommencer(self):
        self.profil_info.setText(self._profil_texte())
        if hasattr(self, "type_choix"):
            self.type_choix.hide()
        self._type_force = None
        if hasattr(self, "en_plus"):
            self._vider_en_plus()
        self.learner.reset([v if v is not None else 0 for v in self.view.state])
        self.detection = None
        self.reconnu.setText(tr("En attente…"))
        self.avertissement.clear()
        self.supprimer_btn.hide()
        self.position.hide()
        self.pos_on.setChecked(True)
        # une nouvelle commande : ce qui avait bougé pour la précédente est oublié
        self.reperage.oublier()
        self._etat_suivant()

    def _entree(self, index, value, t):
        if self.pages.currentIndex() != 0:
            return
        self.learner.feed(index, value, t)
        self.detection = self.learner.result()
        if self.detection is None:
            return
        force = getattr(self, "_type_force", None)   # choix de l'utilisateur : il reste
        if force and self.detection.kind in ("interrupteur", "poussoir") \
                and self.detection.kind != force:
            self.detection = replace(self.detection, kind=force, message="")
        self.reconnu.setText(self.detection.describe().capitalize())
        self.position.setVisible(self.detection.kind == "interrupteur")
        simple = self.detection.kind in ("interrupteur", "poussoir")
        self.type_choix.setVisible(simple)
        if simple:
            bouton = self.type_inter if self.detection.kind == "interrupteur" else self.type_pous
            bouton.blockSignals(True)
            bouton.setChecked(True)
            bouton.blockSignals(False)
        notes = [self.detection.message] if self.detection.message else []
        prises = self._entrees_prises()
        self._miennes = self._affectations()
        details = self._details()
        if self._miennes:
            notes.append(tr("Déjà affectée par l'assistant : {liste}. En continuant, la nouvelle"
                            " affectation la remplacera.").format(liste="; ".join(
                f"{n} → {details.get(('assignations.yaml', n), '?')}" for _i, n in self._miennes)))
        bloquants = self._conflits(None)
        if bloquants:
            notes.append(tr("Utilisée dans un fichier du profil écrit à la main : {liste}. L'assistant"
                            " ne peut pas l'assigner ; modifiez ce fichier.").format(liste="; ".join(
                tr("entrée {n} : {qui} → {quoi}").format(n=i, qui=qui, quoi=details.get(qui, '?'))
                for i, qui in bloquants)))
        elif any(not qui.startswith("assignations_") for qui in prises.values()):
            notes.append(tr("Cette entrée sert déjà dans certains modes de la carte : à l'étape"
                            " suivante, choisissez un mode où elle est libre."))
        self.avertissement.setText("\n".join(notes))
        self.supprimer_btn.setVisible(bool(self._miennes))
        self._etat_suivant()

    def _details(self):
        """Ce que font les commandes de la carte (commandes X-Plane, datarefs), par
        (fichier, nom) pour celles de l'assistant et par « instrument.nom » pour toutes."""
        cid = self._carte()
        if cid is None or not self.ctx:
            return {}
        out = {}
        for l in assign.liste(self.ctx.profile_path(), cid, self.ctx.cockpit()):
            texte = f"{l.resume} ({l.fichier})"
            out[(l.fichier, l.nom)] = texte
            out[f"{l.instrument}.{l.nom}"] = texte
        return out

    def _carte(self):
        """Nom de la carte dans config/materiel.yaml (toutes les cartes), ou None."""
        if not self.ctx:
            return None
        d = self.view.detected
        return assign.carte_du_materiel(self.ctx.materiel_path(), d.info.product, d.info.usb_port,
                                        _usb(d))

    def _affectations(self):
        cid = self._carte()
        if cid is None or self.detection is None:
            return []
        return assign.assignations(self.ctx.profile_path(), self.detection.inputs, cid)

    def _supprimer(self):
        noms = []
        for iid, nom in self._affectations():
            if assign.supprimer(self.ctx.profile_path(), iid, nom):
                noms.append(nom)
        self.ctx.reload()
        self._recommencer()
        self.avertissement.setText(tr("Supprimée : {noms}. Le profil est rechargé.").format(
            noms=', '.join(noms)) if noms else tr("Rien à supprimer."))

    def _entrees_prises(self):
        cockpit = self.ctx.cockpit() if self.ctx else None
        cid = self._carte() if cockpit is not None else None
        if cid is None or self.detection is None:
            return {}
        return assign.entrees_prises(cockpit, cid, self.detection.inputs)
