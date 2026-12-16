"""Étape 3 de l'assistant : aperçu du YAML, « Essayer » (logic/essai) et enregistrement."""

import logging
import os
import time

from dataclasses import replace

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from ...langues import tr
from ...logic import assign, essai

from .communs import _usb

log = logging.getLogger(__name__)


class Fin:
    # ------------------------------------------------------------ 3. enregistrer
    def _page_fin(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()
        self.nom = QLineEdit()
        form.addRow(tr("Nom de la commande :"), self.nom)
        lay.addLayout(form)
        self.ou = QLabel()
        self.ou.setWordWrap(True)
        lay.addWidget(self.ou)
        self.yaml = QPlainTextEdit()
        self.yaml.setReadOnly(True)
        self.yaml.setFont(QFont("monospace"))
        lay.addWidget(self.yaml, 1)
        actions = QHBoxLayout()
        self.essai_on = QPushButton(tr("Essayer"))
        self.essai_off = QPushButton(tr("Essayer OFF"))
        self.essai_on.pressed.connect(self._essai_appui)        # poussoir : tant qu'on
        self.essai_on.released.connect(self._essai_relache)     # appuie (trim répété)
        self.essai_on.clicked.connect(lambda: None if self._est_poussoir() else self._essayer(True))
        self._essai_timer = QTimer(self, interval=20, timeout=self._essai_repete)
        self.essai_off.clicked.connect(lambda: self._essayer(False))
        self.enregistrer_btn = QPushButton(tr("Enregistrer"))
        self.enregistrer_btn.setDefault(True)
        self.enregistrer_btn.clicked.connect(self._enregistrer)
        actions.addWidget(self.essai_on)
        actions.addWidget(self.essai_off)
        actions.addStretch()
        self.autre_btn = QPushButton(tr("Assigner une autre commande"))
        self.autre_btn.setToolTip(tr("Retour à l'étape 1, sans fermer l'assistant"))
        self.autre_btn.clicked.connect(lambda: self._aller(0))
        self.autre_btn.hide()
        actions.addWidget(self.autre_btn)
        actions.addWidget(self.enregistrer_btn)
        lay.addLayout(actions)
        self.resultat = QLabel()
        self.resultat.setWordWrap(True)
        lay.addWidget(self.resultat)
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
            self.detail.setText(f"<span style='color:#e55'>{e}</span>")
            return False
        self.nom.setText(nom)
        d = self.view.detected
        cid = self._carte()
        profil = self.ctx.profile_path() if self.ctx else "?"
        texte = tr("Sera ajoutée à <b>{fichier}</b>").format(
            fichier=os.path.join(profil, assign.FICHIER))
        if cid is None:
            texte += "<br>" + tr("La carte n'est pas encore déclarée : elle sera ajoutée à"
                                 " config/materiel.yaml (produit {produit}, port {port}).").format(
                                     produit=d.info.product, port=d.info.usb_port)
        self.ou.setText(texte)
        kind = self.detection.kind
        self.essai_on.setText(tr("Essayer ON") if kind == "interrupteur" else
                              tr("Essayer (maintenir appuyé)") if self.spec.get("repeter")
                              or self._poussoir_valeur() else tr("Essayer"))
        self.essai_on.setVisible(kind in ("poussoir", "interrupteur"))
        self.essai_off.setVisible(kind == "interrupteur")
        self.resultat.clear()
        self.autre_btn.hide()
        self._apercu()
        return True

    def _apercu(self):
        if hasattr(self, "spec"):
            self.yaml.setPlainText(assign.apercu(self.nom.text().strip() or "commande", self.spec))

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
            self.resultat.setText(tr("X-Plane n'est pas relié : rien n'a été envoyé."))
            return False
        for a in actions:
            if a[0] == "cmd":
                sim.command(a[1])
            else:
                sim.write(a[1], a[2])
        if message:
            self.resultat.setText(message)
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
            self.resultat.setText(tr("<span style='color:#e55'>Impossible d'écrire : {erreur}</span>")
                                  .format(erreur=e))
            return
        ctx.reload()
        remplace = " " + tr("Elle remplace : {noms}.").format(noms=', '.join(remplacees)) \
            if remplacees else ""
        self.resultat.setText(tr("Enregistrée sous « {nom} ».{remplace} Le profil est rechargé :"
                                 " la commande fonctionne déjà.").format(nom=nom, remplace=remplace))
        self.autre_btn.show()
        self.autre_btn.setFocus()
        self.enregistrer_btn.setEnabled(False)
        QTimer.singleShot(1500, lambda: self.enregistrer_btn.setEnabled(True))
