"""Étape 1 de l'assistant : le geste — on actionne une commande du cockpit, Pepit la reconnaît."""

import html
import logging
import os

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QRadioButton, QVBoxLayout, QWidget)

from ... import langues
from ...langues import tr
from ...logic import assign
from .. import jetons

from .communs import CONSIGNE, REGLES, _usb
from .vues import Encadre

ESP = jetons.ESPACES

log = logging.getLogger(__name__)


class PageGeste:
    # ------------------------------------------------------------ 1. le geste
    def _page_geste(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(ESP["entre_blocs"])
        self.profil_info = QLabel()                  # dans quel profil l'assistant écrit
        self.profil_info.setWordWrap(True)
        self.profil_info.setProperty("role", "secondaire")
        lay.addWidget(self.profil_info)
        self.profil_alerte = Encadre()               # le profil ne va pas avec l'avion chargé
        lay.addWidget(self.profil_alerte)
        self.consigne = QLabel(langues.tr(CONSIGNE))
        self.consigne.setProperty("role", "section")
        self.consigne.setWordWrap(True)
        lay.addSpacing(4)
        lay.addWidget(self.consigne)
        regles = QGridLayout()
        regles.setHorizontalSpacing(ESP["marge_panneau"] + 20)
        regles.setVerticalSpacing(6)
        for r, (sorte, geste) in enumerate(REGLES):
            nom = QLabel(langues.tr(sorte))
            nom.setProperty("role", "regle")
            texte = QLabel(langues.tr(geste))
            texte.setProperty("role", "secondaire")
            regles.addWidget(nom, r, 0)
            regles.addWidget(texte, r, 1)
        regles.setColumnStretch(1, 1)
        lay.addLayout(regles)
        # la zone d'attente : ce qui est reconnu, et les précisions à donner
        zone = QFrame()
        zone.setObjectName("zone_attente")
        zl = QVBoxLayout(zone)
        zl.setContentsMargins(ESP["marge_panneau"], ESP["marge_panneau"],
                              ESP["marge_panneau"], ESP["marge_panneau"])
        zl.setSpacing(ESP["entre_blocs"])
        zl.addStretch()
        self.reconnu = QLabel(tr("En attente…"))
        self.reconnu.setProperty("role", "reconnu")
        self.reconnu.setWordWrap(True)
        self.reconnu.setAlignment(Qt.AlignCenter)
        zl.addWidget(self.reconnu)
        # interrupteur ou poussoir : la durée ne suffit pas toujours (un interrupteur basculé
        # puis remis vite ressemble à un appui) ; on peut corriger
        self.type_choix = QWidget()
        tl = QHBoxLayout(self.type_choix)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addStretch()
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
        zl.addWidget(self.type_choix)
        # interrupteur : sa position actuelle, pour ne pas inverser ON et OFF
        self.position = QWidget()
        pl = QHBoxLayout(self.position)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addStretch()
        pl.addWidget(QLabel(tr("Dans quelle position est-il maintenant ?")))
        self.pos_on, self.pos_off = QRadioButton("ON"), QRadioButton("OFF")
        self.pos_on.setChecked(True)
        groupe = QButtonGroup(self.position)
        for b in (self.pos_on, self.pos_off):
            groupe.addButton(b)
            pl.addWidget(b)
        pl.addStretch()
        self.position.hide()
        zl.addWidget(self.position)
        zl.addStretch()
        lay.addWidget(zone, 1)
        self.avertissement = Encadre()               # déjà affectée, conflits, supprimée
        lay.addWidget(self.avertissement)
        bas = QHBoxLayout()
        again = QPushButton(tr("Recommencer"))
        again.setAutoDefault(False)
        again.clicked.connect(self._recommencer)
        bas.addWidget(again)
        self.supprimer_btn = QPushButton(tr("Supprimer cette affectation"))
        self.supprimer_btn.setAutoDefault(False)
        self.supprimer_btn.setToolTip(tr("Retire de assignations.yaml la commande que l'assistant"
                                         " avait mise sur cette entrée, et recharge le profil"))
        self.supprimer_btn.clicked.connect(self._supprimer)
        self.supprimer_btn.hide()
        bas.addWidget(self.supprimer_btn)
        bas.addStretch()
        lay.addLayout(bas)
        return w

    def _profil_texte(self):
        """(« Enregistrée dans le profil <b>ma-radio</b>. », l'avertissement quand ce
        n'est pas le profil de l'avion chargé, ou "")."""
        if not self.ctx:
            return "", ""
        nom = os.path.basename(os.path.normpath(self.ctx.profile_path()))
        cockpit = self.ctx.cockpit()
        declares = (cockpit.sim or {}).get("aircraft", ()) if cockpit else ()
        avion = self.ctx.aircraft() if hasattr(self.ctx, "aircraft") else ""
        texte = tr("Enregistrée dans le profil <b>{nom}</b>.").format(nom=html.escape(nom))
        alerte = ""
        if avion and declares and avion not in declares:
            alerte = tr("X-Plane a chargé le {avion}, mais ce profil est celui du {avions}.")\
                .format(avion=avion, avions=', '.join(declares))
        elif avion and not declares:
            alerte = tr("Ce profil ne déclare pas d'avion : X-Plane a chargé le {avion}. Pour un"
                        " profil propre au {avion} : page Simulateur, « Créer le profil du"
                        " {avion} ».").format(avion=avion)
        return texte, html.escape(alerte)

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
        texte, alerte = self._profil_texte()
        self.profil_info.setText(texte)
        self.profil_alerte.regler(alerte)
        if hasattr(self, "type_choix"):
            self.type_choix.hide()
        self._type_force = None
        if hasattr(self, "en_plus"):
            self._vider_en_plus()
        self.learner.reset([v if v is not None else 0 for v in self.view.state])
        self.detection = None
        self.reconnu.setText(tr("En attente…"))
        self.avertissement.regler("")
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
        self.avertissement.regler("<br>".join(html.escape(n) for n in notes))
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
        self.avertissement.regler(html.escape(
            tr("Supprimée : {noms}. Le profil est rechargé.").format(noms=', '.join(noms))
            if noms else tr("Rien à supprimer.")))

    def _entrees_prises(self):
        cockpit = self.ctx.cockpit() if self.ctx else None
        cid = self._carte() if cockpit is not None else None
        if cid is None or self.detection is None:
            return {}
        return assign.entrees_prises(cockpit, cid, self.detection.inputs)
