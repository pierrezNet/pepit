"""Étape 3 de l'assistant : aperçu du YAML, « Essayer » (logic/essai) et enregistrement."""

import html
import logging
import os
import time

from dataclasses import replace

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ...langues import tr
from ...logic import assign, diff, essai
from .. import jetons
from ..briques import VueDiff

from .communs import _usb
from .vues import Encadre, dire

ESP = jetons.ESPACES

log = logging.getLogger(__name__)


class Fin:
    # ------------------------------------------------------------ 3. enregistrer
    def _page_fin(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(ESP["entre_blocs"])
        ligne = QHBoxLayout()
        ligne.setSpacing(ESP["entre_blocs"])
        nom_titre = QLabel(tr("Nom de la commande"))
        nom_titre.setProperty("role", "secondaire")
        self.nom = QLineEdit()
        nom_titre.setBuddy(self.nom)
        ligne.addWidget(nom_titre)
        ligne.addWidget(self.nom, 1)
        lay.addLayout(ligne)
        ecrit = QLabel(tr("Ce qui sera écrit"))
        ecrit.setProperty("role", "section")
        lay.addSpacing(4)
        lay.addWidget(ecrit)
        self.ou = Encadre()                 # la carte sera aussi ajoutée à materiel.yaml
        lay.addWidget(self.ou)
        self.vue_diff = VueDiff()
        lay.addWidget(self.vue_diff)
        self.essai_note = QLabel(tr("Essayez avant d'enregistrer : le bouton envoie la commande"
                                    " à X-Plane."))
        self.essai_note.setProperty("role", "discret")
        self.essai_note.setWordWrap(True)
        lay.addWidget(self.essai_note)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.essai_on = QPushButton(tr("Essayer"))
        self.essai_off = QPushButton(tr("Essayer OFF"))
        for b in (self.essai_on, self.essai_off):
            b.setAutoDefault(False)
        self.essai_on.pressed.connect(self._essai_appui)        # poussoir : tant qu'on
        self.essai_on.released.connect(self._essai_relache)     # appuie (trim répété)
        self.essai_on.clicked.connect(lambda: None if self._est_poussoir() else self._essayer(True))
        self._essai_timer = QTimer(self, interval=20, timeout=self._essai_repete)
        self.essai_off.clicked.connect(lambda: self._essayer(False))
        # « Enregistrer » est posé dans le pied de la fenêtre, à la place de « Suivant »
        self.enregistrer_btn = QPushButton(tr("Enregistrer"))
        self.enregistrer_btn.setProperty("role", "principal")
        self.enregistrer_btn.setAutoDefault(False)
        self.enregistrer_btn.clicked.connect(self._enregistrer)
        actions.addWidget(self.essai_on)
        actions.addWidget(self.essai_off)
        actions.addStretch()
        self.autre_btn = QPushButton(tr("Assigner une autre commande"))
        self.autre_btn.setAutoDefault(False)
        self.autre_btn.setToolTip(tr("Retour à l'étape 1, sans fermer l'assistant"))
        self.autre_btn.clicked.connect(lambda: self._aller(0))
        self.autre_btn.hide()
        actions.addWidget(self.autre_btn)
        lay.addLayout(actions)
        self.resultat = QLabel()
        self.resultat.setWordWrap(True)
        lay.addWidget(self.resultat)
        lay.addStretch()
        self.nom.textChanged.connect(lambda _t: self._apercu())
        return w

    def _preparer_fin(self):
        detection = self.detection
        if detection.kind == "interrupteur" and self.pos_off.isChecked():
            # laissé sur OFF : la position ON est l'autre
            detection = replace(detection, active_level=1 - detection.active_level)
        try:
            options = dict(self._lire_options(), en_plus=list(self.en_plus),
                           mode=self._mode_choisi())
            nom, self.spec = assign.construire(detection, self.cible, options,
                                               self.view.detected.type.active_level)
        except assign.AssignError as e:
            dire(self.detail, html.escape(str(e)), "alerte")
            return False
        self.nom.setText(nom)
        d = self.view.detected
        self.ou.regler("" if self._carte() is not None else html.escape(
            tr("La carte n'est pas encore déclarée : elle sera ajoutée à config/materiel.yaml"
               " (produit {produit}, port {port}).").format(produit=d.info.product,
                                                           port=d.info.usb_port)))
        kind = self.detection.kind
        self.essai_on.setText(tr("Essayer ON") if kind == "interrupteur" else
                              tr("Essayer (maintenir appuyé)") if self.spec.get("repeter")
                              or self._poussoir_valeur() else tr("Essayer"))
        self.essai_on.setVisible(kind in ("poussoir", "interrupteur"))
        self.essai_off.setVisible(kind == "interrupteur")
        self.essai_note.setVisible(kind in ("poussoir", "interrupteur"))
        dire(self.resultat, "")
        self.autre_btn.hide()
        self._apercu()
        return True

    def _apercu(self):
        """Ce qu'« Enregistrer » changera dans assignations.yaml (commande remplacée
        comprise) ; carte pas encore déclarée : la commande seule."""
        if not hasattr(self, "spec"):
            return
        nom = self.nom.text().strip() or "commande"
        profil = self.ctx.profile_path() if self.ctx else "?"
        fichier = os.path.join(os.path.basename(os.path.normpath(profil)), assign.FICHIER)
        cid = self._carte()
        if cid is None:
            self.vue_diff.montrer(diff.ajout(assign.apercu(nom, self.spec)),
                                  tr("Ajout dans"), fichier)
            return
        try:
            avant, apres, _final, remplacees = assign.avant_apres(profil, cid, nom, self.spec)
        except (OSError, ValueError) as e:     # fichier illisible : on le dira à l'écriture
            log.warning("aperçu de %s impossible : %s", fichier, e)
            self.vue_diff.montrer(diff.ajout(assign.apercu(nom, self.spec)),
                                  tr("Ajout dans"), fichier)
            return
        self.vue_diff.montrer(diff.lignes(avant, apres, contexte=2),
                              tr("Modification de") if remplacees else tr("Ajout dans"), fichier)

    def _est_poussoir(self):
        return getattr(self, "spec", {}).get("type") == "commands" or self._poussoir_valeur()

    def _poussoir_valeur(self):
        return getattr(self, "spec", {}).get("positions", {}).keys() == {"APPUYE"}

    def _spec_resolue(self):
        """La commande réglée, fonctions du dictionnaire résolues en noms X-Plane."""
        cockpit = self.ctx.cockpit() if self.ctx else None
        return cockpit.dictionary.resolve(self.spec, "essai") if cockpit else self.spec

    def _envoyer(self, actions, message):
        """Envoie à X-Plane les actions d'un essai (logic/essai) : l'utilisateur l'a demandé."""
        sim = self.ctx.sim() if self.ctx else None
        if sim is None or not getattr(sim, "connected", False):
            dire(self.resultat, html.escape(tr("X-Plane n'est pas relié : rien n'a été envoyé.")),
                 "attention")
            return False
        for a in actions:
            if a[0] == "cmd":
                sim.command(a[1])
            else:
                sim.write(a[1], a[2])
        if message:
            dire(self.resultat, html.escape(message))
        return True

    def _essai_appui(self):
        if not self._est_poussoir():
            return
        if self._poussoir_valeur():                  # valeur tant qu'on appuie
            self._envoyer(*essai.position(self._spec_resolue(), "APPUYE"))
            return
        spec = self._spec_resolue()
        if self._envoyer(*essai.essayer(spec, True)) and spec.get("repeter"):
            self._repetition = essai.Repetition(spec)   # puis répétée, comme le vrai bouton
            self._essai_timer.start()

    def _essai_relache(self):
        if self._poussoir_valeur():
            self._envoyer(*essai.position(self._spec_resolue(), "RELACHE"))
            return
        if self._essai_timer.isActive():
            self._essai_timer.stop()
            self.resultat.setText(self.resultat.text().split(' (')[0] + " ("
                                  + tr("{n} envois").format(n=self._repetition.envois) + ")")

    def _essai_repete(self):
        actions = self._repetition.prochaines(time.monotonic())
        if actions:
            self._envoyer(actions, None)

    def _essayer(self, on):
        self._envoyer(*essai.essayer(self._spec_resolue(), on))

    def _enregistrer(self):
        ctx = self.ctx
        if ctx is None:
            return
        d = self.view.detected
        cockpit = ctx.cockpit()
        try:
            cid = self._carte()
            if cid is None:
                cid = assign.ajouter_carte(ctx.materiel_path(), d.info.product, d.info.usb_port,
                                           set(cockpit.cards), nom=_usb(d) and d.info.hid_name,
                                           usb=_usb(d))
            nom, remplacees = assign.enregistrer(ctx.profile_path(), cid,
                                                 self.nom.text().strip() or "commande", self.spec)
        except OSError as e:
            dire(self.resultat, html.escape(tr("Impossible d'écrire : {erreur}").format(erreur=e)),
                 "alerte")
            return
        ctx.reload()
        remplace = " " + tr("Elle remplace : {noms}.").format(noms=', '.join(remplacees)) \
            if remplacees else ""
        dire(self.resultat, html.escape(tr("Enregistrée sous « {nom} ».{remplace} Le profil est"
                                           " rechargé : la commande fonctionne déjà.").format(
                                               nom=nom, remplace=remplace)))
        self.autre_btn.show()
        self.autre_btn.setFocus()
        self.enregistrer_btn.setEnabled(False)
        QTimer.singleShot(1500, lambda: self.enregistrer_btn.setEnabled(True))
