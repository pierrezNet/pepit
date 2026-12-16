"""Étape 2 de l'assistant : les réglages de la commande choisie (positions, valeurs,
répétition…)."""

import logging
import threading

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QWidget)

from ...logic import assign
from ...logic.catalogue import COMMANDE, est_bascule
from ...sim import xplane_catalog

from .communs import _court, _nombre

log = logging.getLogger(__name__)


class Options:
    def _construire_options(self):
        while self.options_lay.rowCount():
            self.options_lay.removeRow(0)
        self.champs = {}
        e, d = self.cible, self.detection
        if e is None or d is None:
            return
        ref = self._dataref_de(e)
        seq = self._reperees(ref)
        if seq and (d.kind == "selecteur" or e.is_writable_value):
            note = QLabel("Valeurs vues dans le cockpit 3D pendant l'écoute. Pour vérifier une"
                          " position : mettez la commande du cockpit 3D dans cette position,"
                          " puis « Relever ».")
            note.setWordWrap(True)
            self.options_lay.addRow(note)
        if d.kind == "poussoir" and e.is_writable_value and not e.is_command:
            pre = assign.proposer_valeurs("poussoir", seq)
            for cle, lib in (("valeur_on", "Valeur tant qu'on appuie"), ("valeur_off", "Valeur relâché")):
                ligne, champ = self._champ_valeur(pre[cle], ref)
                self.options_lay.addRow(f"{lib} :", ligne)
                self.champs[cle] = champ
        elif d.kind == "poussoir":
            repete = QCheckBox("Répéter tant que le bouton est enfoncé (trim, compensateur)")
            repete.setChecked("trim" in e.name.lower())
            self.options_lay.addRow(repete)
            self.champs["repeter"] = repete
        elif d.kind == "interrupteur" and e.kind == COMMANDE:
            on, off = self.catalogue.paire(e.name)
            if on is None:                      # bascule sans paire : l'état fait foi
                on = e.name
                note = QLabel(f"« {e.name.rsplit('/', 1)[-1]} » bascule : envoyée seulement tant"
                              " que l'avion n'est pas dans la position de l'interrupteur, d'après"
                              " le dataref d'état ci-dessous.")
                note.setWordWrap(True)
                self.options_lay.addRow(note)
            elif est_bascule(e.name):
                note = QLabel(f"Plutôt que la bascule, la paire {on.rsplit('/', 1)[-1]} /"
                              f" {off.rsplit('/', 1)[-1]} : l'interrupteur et l'avion restent d'accord.")
                note.setWordWrap(True)
                self.options_lay.addRow(note)
            champ_on = QLineEdit(on)
            champ_off = QLineEdit(off or "")
            champ_off.setPlaceholderText("(aucune)")
            self.options_lay.addRow("Commande pour ON :", champ_on)
            self.options_lay.addRow("Commande pour OFF :", champ_off)
            self.champs["commande_on"], self.champs["commande_off"] = champ_on, champ_off
            if not off:
                etat = QLineEdit(self.catalogue.etat_de(e.name) or "")
                etat.setPlaceholderText("dataref d'état (ex. sim/cockpit2/controls/parking_brake_ratio)")
                valeur = QDoubleSpinBox()
                valeur.setRange(-1e6, 1e6)
                valeur.setValue(1)
                self.options_lay.addRow("État lu dans X-Plane :", etat)
                self.options_lay.addRow("Valeur de l'état en ON :", valeur)
                self.champs["etat"], self.champs["etat_on"] = etat, valeur
        elif d.kind == "interrupteur" and e.is_writable_value and not e.is_switch_function:
            pre = assign.proposer_valeurs("interrupteur", seq)
            for cle in ("valeur_on", "valeur_off"):
                ligne, champ = self._champ_valeur(pre[cle], ref)
                self.options_lay.addRow(f"Valeur {'ON' if cle == 'valeur_on' else 'OFF'} :", ligne)
                self.champs[cle] = champ
        elif d.kind == "selecteur":
            grille = QWidget()
            g = QGridLayout(grille)
            g.addWidget(QLabel("Position"), 0, 0)
            g.addWidget(QLabel("Nom"), 0, 1)
            g.addWidget(QLabel("Valeur écrite"), 0, 2)
            vues = assign.proposer_valeurs("selecteur", seq, len(d.positions)) or \
                [k + 1 for k in range(len(d.positions))]
            lignes = [("repos", "OFF", 0)] + [(f"entrée {i}", f"POS{k + 1}", vues[k])
                                              for k, i in enumerate(d.positions)]
            self.champs["positions"] = []
            for r, (qui, lib, val) in enumerate(lignes, 1):
                g.addWidget(QLabel(qui), r, 0)
                nom = QLineEdit(lib)
                ligne, valeur = self._champ_valeur(val, ref)
                g.addWidget(nom, r, 1)
                g.addWidget(ligne, r, 2)
                self.champs["positions"].append((nom, valeur))
            self.options_lay.addRow(grille)
        elif d.kind == "encodeur":
            if e.is_command and not e.is_writable_value:     # une commande par cran
                plus, moins = (self.catalogue.paire_encodeur(e.name) if e.kind == COMMANDE
                               else (e.name, None))
                champ_plus, champ_moins = QLineEdit(plus), QLineEdit(moins or "")
                champ_moins.setPlaceholderText("commande du sens inverse (ex. …_down)")
                self.options_lay.addRow("Commande, sens horaire :", champ_plus)
                self.options_lay.addRow("Commande, sens inverse :", champ_moins)
                self.champs["commande_plus"], self.champs["commande_moins"] = champ_plus, champ_moins
            else:
                for cle, lib, defaut in (("min", "Minimum", 0), ("max", "Maximum", 100), ("pas", "Pas", 1)):
                    champ = QDoubleSpinBox()
                    champ.setRange(-1e6, 1e6)
                    champ.setDecimals(3)
                    champ.setValue(defaut)
                    self.options_lay.addRow(f"{lib} :", champ)
                    self.champs[cle] = champ
                boucle = QCheckBox("Boucler (359 → 0, pour un cap)")
                self.options_lay.addRow(boucle)
                self.champs["boucle"] = boucle
            crans = QComboBox()
            for n, lib in ((1, "1 (MCP OpenCockpits)"), (2, "2"), (4, "4 (module KY-040)")):
                crans.addItem(lib, n)
            defaut = getattr(self.view.detected.type, "encoder_transitions", 1)
            crans.setCurrentIndex([1, 2, 4].index(defaut) if defaut in (1, 2, 4) else 0)
            crans.setToolTip("Changements d'état de l'encodeur pour un cran : si un cran compte"
                             " double ou quadruple, ou s'il faut plusieurs crans pour un pas")
            self.options_lay.addRow("Changements par cran :", crans)
            self.champs["transitions"] = crans

    def _reperees(self, ref):
        """Valeurs prises par `ref` pendant le repérage (départ d'abord), ou []."""
        if not ref or not self.reperage.a_bouge(ref):   # pas vu bouger : rien à proposer
            return []
        avant = self.reperage.bouges[ref][0]
        return assign.valeurs_reperees(avant, self.reperage.vus.get(ref, []))

    def _champ_valeur(self, defaut, ref):
        """Un champ de valeur et son bouton « Relever » (lit la valeur actuelle de `ref`)."""
        ligne = QWidget()
        h = QHBoxLayout(ligne)
        h.setContentsMargins(0, 0, 0, 0)
        champ = QDoubleSpinBox()
        champ.setRange(-1e6, 1e6)
        champ.setDecimals(3)
        champ.setValue(float(defaut) if isinstance(defaut, (int, float)) else 0)
        h.addWidget(champ, 1)
        bouton = QPushButton("Relever")
        bouton.setEnabled(bool(ref and self.ctx))
        bouton.setToolTip(f"Mettez la commande du cockpit 3D dans cette position, puis cliquez :"
                          f" Pepit lit la valeur actuelle de {ref} (une seule lecture)."
                          if ref else "Pas de dataref à lire")
        bouton.clicked.connect(lambda: self._relever(champ, ref))
        h.addWidget(bouton)
        return ligne, champ

    def _relever(self, champ, ref):
        host, port = self.ctx.web_address()

        def lire():
            try:
                v = xplane_catalog.valeur(ref, host, port)
            except Exception as err:
                if not isinstance(err, OSError):
                    log.exception("valeur de %s illisible", ref)
                v = f"illisible ({err})"
            self._arrivee.releve.emit(champ, v)

        threading.Thread(target=lire, daemon=True).start()

    def _releve(self, champ, v):
        try:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise TypeError
            champ.setValue(float(v))
            champ.setToolTip(f"Relevé dans X-Plane : {_court(v)}")
        except TypeError:
            self.source.setText(f"Relever : {_court(v) if not isinstance(v, str) else v}"
                                " (pas une valeur numérique)")
        except RuntimeError:
            pass                                   # options refaites entre-temps

    def _lire_options(self):
        o = {}
        for cle, champ in self.champs.items():
            if cle == "positions":
                noms = [n.text().strip() or f"POS{k}" for k, (n, _v) in enumerate(champ)]
                valeurs = [v.value() for _n, v in champ]
                o["valeurs"] = {n: _nombre(v) for n, v in zip(noms, valeurs)}
                if noms[0] in noms[1:]:      # une position s'appelle comme le repos (« OFF » au
                    noms[0] = "AUCUNE"       # centre d'un rotatif) : chaque position a son
                    o["valeurs"] = {n: _nombre(v) for n, v in zip(noms[1:], valeurs[1:])}
                    # entrée ; « aucune » n'est que l'instant entre deux crans : sans valeur,
                    # rien n'est écrit et l'avion garde sa position (pas de passage par OFF)
                o["defaut"], o["libelles"] = noms[0], noms[1:]
            elif isinstance(champ, QLineEdit):
                o[cle] = champ.text().strip() or None
            elif isinstance(champ, QCheckBox):
                o[cle] = champ.isChecked()
            elif isinstance(champ, QComboBox):
                o[cle] = champ.currentData()
            else:
                o[cle] = _nombre(champ.value())
        return o
