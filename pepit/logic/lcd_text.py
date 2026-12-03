"""Texte sur un écran LCD de caractères (16 x 2) d'un Nano Pepit : chaque ligne est un
modèle, rempli avec des valeurs du simulateur.

    ecran:
      type: lcd_text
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

Formats de Python entre accolades ({nom:7.3f}, {nom:05.0f}, {nom}). Tant qu'une valeur n'est
pas connue (X-Plane absent), elle s'affiche en tirets, sur la largeur de son format.
Caractères de l'écran : → ← ° et ↔ ; les autres hors ASCII deviennent « ? ».
Seules les lignes qui changent partent vers la carte.
"""

import re
import string

from ..hw import nano
from .controls import Control

_LARGEUR = re.compile(r"^[^\d]*(\d+)")


class _Absent:
    """Valeur pas encore connue : des tirets à la largeur du format."""

    def __format__(self, spec):
        m = _LARGEUR.match(spec or "")
        return "-" * (int(m.group(1)) if m else 3)


class LcdText(Control):
    type = "lcd_text"
    quiet = True

    def __init__(self, name, lignes, valeurs=None, echelles=None, largeur=16, **kw):
        super().__init__(name, [], **kw)
        self.lignes = [str(l) for l in (lignes or [])]
        if not self.lignes:
            raise ValueError(f"{name} : au moins une ligne")
        if len(self.lignes) > 4:
            raise ValueError(f"{name} : 4 lignes au plus")
        self.valeurs = {str(k): str(v) for k, v in dict(valeurs or {}).items()}
        self.echelles = {str(k): float(v) for k, v in dict(echelles or {}).items()}
        self.largeur = int(largeur)
        champs = {f for l in self.lignes for _t, f, _s, _c in string.Formatter().parse(l) if f}
        inconnus = champs - set(self.valeurs)
        if inconnus:
            raise ValueError(f"{name} : {', '.join(sorted(inconnus))} absent(s) de « valeurs »")
        self.connues = {}                # nom → valeur du simulateur
        self.texte = [None] * len(self.lignes)
        self._envoye = [None] * len(self.lignes)
        self._a_envoyer = []

    def sim_datarefs(self):
        return super().sim_datarefs() + sorted(set(self.valeurs.values()))

    def on_sim(self, name, value, t):
        super().on_sim(name, value, t)
        for cle, ref in self.valeurs.items():
            if ref == name:
                self.connues[cle] = float(value) * self.echelles.get(cle, 1.0)

    def rendre(self):
        """Les lignes telles qu'elles s'affichent maintenant."""
        champs = {k: (self.connues[k] if k in self.connues and self.sim_connected else _Absent())
                  for k in self.valeurs}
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
        self._envoye = [None] * len(self.lignes)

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
        return f"écran LCD, {len(self.lignes)} ligne(s) de {self.largeur} caractères"
