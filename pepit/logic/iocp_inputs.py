"""Entrées d'une carte IOCP (en wifi ou par le câble USB) → commandes X-Plane.

La carte envoie « Arn.Resp:variable=valeur: ». Deux sortes d'entrées :

    boutons:
      type: iocp_inputs
      entrees:
        11: [sim/radios/stby_com1_coarse_up_833, sim/radios/stby_com1_coarse_down_833]
        12: [sim/radios/stby_com1_fine_up_833, sim/radios/stby_com1_fine_down_833]
        13: sim/radios/com1_standy_flip

- une **liste de deux commandes** : un encodeur. La valeur reçue est le nombre de crans
  depuis le dernier envoi, positif dans le sens horaire (première commande), négatif dans
  l'autre (seconde) ; « 11=3 » envoie trois fois la première ;
- **une commande** : un poussoir. Envoyée à chaque valeur non nulle reçue (l'appui) ; le 0
  du relâché ne fait rien.

Les commandes peuvent être des noms logiques du dictionnaire.
"""

from ..langues import tr, trn
from .controls import Control

CRANS_MAX = 20           # crans envoyés au plus pour une valeur reçue (carte qui déraille)


class IocpInputs(Control):
    type = "iocp_inputs"

    def __init__(self, name, entrees, **kw):
        super().__init__(name, [], **kw)
        self.entrees = {}
        for var, cmd in dict(entrees).items():
            if isinstance(cmd, str):
                self.entrees[int(var)] = cmd
            elif isinstance(cmd, (list, tuple)) and len(cmd) == 2 and all(isinstance(c, str) for c in cmd):
                self.entrees[int(var)] = (cmd[0], cmd[1])
            else:
                raise ValueError(tr("{nom} : entrée {entree} : une commande (poussoir) ou une liste"
                                    " de deux commandes [sens horaire, sens inverse] (encodeur)")
                                 .format(nom=name, entree=var))
        if not self.entrees:
            raise ValueError(tr("{nom} : au moins une entrée").format(nom=name))
        self.variables = ()      # rien à recevoir de Pepit : la carte annonce ses sorties ailleurs
        self._dernier = None

    def on_iocp(self, var, value, t):
        """Valeur reçue de la carte pour la variable `var`."""
        cmd = self.entrees.get(var)
        if cmd is None:
            return
        try:
            n = int(value)
        except (TypeError, ValueError):
            return
        if isinstance(cmd, tuple):                       # encodeur : n crans, signés
            if n == 0:
                return
            sens = cmd[0] if n > 0 else cmd[1]
            for _ in range(min(abs(n), CRANS_MAX)):
                if self.sim_connected:
                    self._sim("cmd", sens)
            self._dernier = trn("{entree} : {n:+d} cran → {commande}",
                                "{entree} : {n:+d} crans → {commande}", n).format(
                entree=var, n=n, commande=sens.rsplit("/", 1)[-1])
        elif n != 0:                                     # poussoir : l'appui
            if self.sim_connected:
                self._sim("cmd", cmd)
            self._dernier = tr("{entree} : appui → {commande}").format(
                entree=var, commande=cmd.rsplit("/", 1)[-1])
        else:
            return
        if not self.sim_connected:
            self._dernier = tr("{texte} (X-Plane absent)").format(texte=self._dernier)

    def update(self, active, t):
        pass

    def poll(self, t):
        if self._dernier is None:
            return None
        self.value, self._dernier = self._dernier, None
        return self.value

    def describe(self):
        enc = sum(1 for c in self.entrees.values() if isinstance(c, tuple))
        pous = len(self.entrees) - enc
        return tr("entrées IOCP : {encodeurs}, {poussoirs}").format(
            encodeurs=trn("{n} encodeur", "{n} encodeurs", enc).format(n=enc),
            poussoirs=trn("{n} poussoir", "{n} poussoirs", pous).format(n=pous))
