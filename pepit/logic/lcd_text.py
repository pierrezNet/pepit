"""Texte sur un écran LCD de caractères (16 x 2) d'un Nano Pepit : chaque ligne est un
modèle, rempli avec des valeurs du simulateur.

    ecran:
      type: ecran_lcd
      lignes:
        - "Active   Standby"
        - "{actif:7.3f}↔ {attente:7.3f}"
      valeurs:                          # nom du modèle → dataref (ou nom du dictionnaire)
        actif: sim/cockpit2/radios/actuators/com1_frequency_hz_833
        attente: sim/cockpit2/radios/actuators/com1_standby_frequency_hz_833
      echelles:                         # facultatif : valeur affichée = valeur × échelle
        actif: 0.001                    # kHz → MHz
        attente: 0.001
      largeur: 16

Avec des modes sur la carte (logic/modes.py), les lignes peuvent dépendre du mode : l'écran
montre alors ce que règlent les encodeurs :

      lignes:
        radio: ["Active   Standby", "{actif:7.3f}↔ {attente:7.3f}"]
        pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]

Formats de Python entre accolades ({nom:7.3f}, {nom:05.0f}, {nom}). Tant qu'une valeur n'est
pas connue (X-Plane absent), elle s'affiche en tirets, sur la largeur de son format.
Caractères de l'écran : → ← ° et ↔ ; les autres hors ASCII deviennent « ? ».
Seules les lignes qui changent partent vers la carte. Mire (case de la page Simulateur) :
chaque valeur remplie de 8, même sans X-Plane.
"""

import re
import string

from ..hw import nano
from ..langues import N_, tr, trn
from .controls import Control

_LARGEUR = re.compile(r"^[^\d]*(\d+)")


class _Absent:
    """Valeur pas encore connue : des tirets à la largeur du format."""

    def __format__(self, spec):
        m = _LARGEUR.match(spec or "")
        return "-" * (int(m.group(1)) if m else 3)


class _Essai:
    """Mire : des 8 à la largeur du format (tous les points des chiffres)."""

    def __format__(self, spec):
        m = _LARGEUR.match(spec or "")
        return "8" * (int(m.group(1)) if m else 3)


class LcdText(Control):
    type = "lcd_text"
    quiet = True
    ESSAI = N_("Remplir les valeurs de 8 (mire de l'écran)")

    def __init__(self, name, lignes, valeurs=None, echelles=None, largeur=16, **kw):
        super().__init__(name, [], **kw)
        # lignes par mode ({radio: [...], pilote: [...]}) ou les mêmes dans tous les modes
        self.par_mode = ({str(m): [str(l) for l in (ls or [])] for m, ls in lignes.items()}
                         if isinstance(lignes, dict) else None)
        toutes = list(self.par_mode.values()) if self.par_mode else [[str(l) for l in (lignes or [])]]
        if not any(toutes):
            raise ValueError(tr("{nom} : au moins une ligne").format(nom=name))
        if any(len(ls) > 4 for ls in toutes):
            raise ValueError(tr("{nom} : 4 lignes au plus").format(nom=name))
        self._fixes = None if self.par_mode else toutes[0]
        self.n_lignes = max(len(ls) for ls in toutes)
        self.valeurs = {str(k): str(v) for k, v in dict(valeurs or {}).items()}
        self.echelles = {str(k): float(v) for k, v in dict(echelles or {}).items()}
        self.largeur = int(largeur)
        champs = {f for ls in toutes for l in ls
                  for _t, f, _s, _c in string.Formatter().parse(l) if f}
        inconnus = champs - set(self.valeurs)
        if inconnus:
            raise ValueError(trn("{nom} : {champs} absent de « valeurs »",
                                 "{nom} : {champs} absents de « valeurs »", len(inconnus)).format(
                nom=name, champs=", ".join(sorted(inconnus))))
        self.connues = {}                # nom → valeur du simulateur
        self.texte = [None] * self.n_lignes
        self._envoye = [None] * self.n_lignes
        self._a_envoyer = []

    @property
    def lignes(self):
        """Les modèles de lignes affichés maintenant (ceux du mode en cours, complétés de
        lignes vides : passer à un mode qui en a moins efface les autres)."""
        if self.par_mode is None:
            ls = self._fixes
        else:
            mode = self.mode_source.value if self.mode_source is not None else None
            ls = self.par_mode.get(mode) or []
        return ls + [""] * (self.n_lignes - len(ls))

    def sim_datarefs(self):
        return super().sim_datarefs() + sorted(set(self.valeurs.values()))

    def on_sim(self, name, value, t):
        super().on_sim(name, value, t)
        for cle, ref in self.valeurs.items():
            if ref == name:
                self.connues[cle] = float(value) * self.echelles.get(cle, 1.0)

    def rendre(self):
        """Les lignes telles qu'elles s'affichent maintenant."""
        if self.essai:
            champs = {k: _Essai() for k in self.valeurs}
        else:
            champs = {k: (self.connues[k] if k in self.connues and self.sim_connected
                          else _Absent()) for k in self.valeurs}
        out = []
        for modele in self.lignes:
            try:
                texte = modele.format(**champs)
            except (ValueError, TypeError):           # format qui ne va pas à la valeur
                texte = modele
            out.append(texte[:self.largeur].ljust(self.largeur))
        return out

    def update(self, active, t):
        pass

    def restart(self, cold=False):
        """La carte a (re)démarré : toutes les lignes sont à renvoyer."""
        self._envoye = [None] * self.n_lignes

    def poll(self, t):
        self.texte = self.rendre()
        for n, texte in enumerate(self.texte):
            if texte != self._envoye[n]:
                self._envoye[n] = texte
                self._a_envoyer.append((("ligne", n), nano.trame_ligne(n, texte, self.largeur)))
        value = " / ".join(self.texte)
        if value != self.value:
            self.value = value
            return value
        return None

    def take_frames(self):
        out, self._a_envoyer = self._a_envoyer, []
        return out

    def describe(self):
        if self.par_mode:
            return trn("écran LCD, {n} ligne de {largeur} caractères, selon le mode ({modes})",
                       "écran LCD, {n} lignes de {largeur} caractères, selon le mode ({modes})",
                       self.n_lignes).format(n=self.n_lignes, largeur=self.largeur,
                                             modes=", ".join(self.par_mode))
        return trn("écran LCD, {n} ligne de {largeur} caractères",
                   "écran LCD, {n} lignes de {largeur} caractères",
                   self.n_lignes).format(n=self.n_lignes, largeur=self.largeur)
