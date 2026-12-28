"""Pepit ouvert répond au serveur MCP (pepit/serveur_mcp.py), par le canal de l'instance.

C'est lui qui tient les cartes : un autre programme qui les ouvrirait en même temps les
réinitialiserait (hw/hub.py). Demandes, en JSON sur une ligne, réponse de même :
    {"demande": "etat"}                      le profil chargé, l'avion, X-Plane
    {"demande": "cartes"}                    les cartes branchées
    {"demande": "ecouter", "secondes": 20}   la commande que l'utilisateur actionne
Rien ici ne modifie quoi que ce soit : ni fichier, ni carte, ni X-Plane.
"""

import json
import logging

from PySide6.QtCore import QObject, QTimer

from ..logic import ecoute

log = logging.getLogger(__name__)
SECONDES_MAX = 60


class Service(QObject):
    """`ctx` : app/main.AssignContext ; `hub` : le concentrateur de l'application."""

    def __init__(self, canal, ctx, hub, parent=None):
        super().__init__(parent)
        self.canal, self.ctx, self.hub = canal, ctx, hub
        self.ecoutes = {}                        # demandeur → (Ecoute, refusées)
        self.pas = QTimer(self, interval=20, timeout=self._avancer)
        canal.demande.connect(self._demande)
        canal.parti.connect(self._parti)

    def _demande(self, qui, texte):
        try:
            d = json.loads(texte)
            quoi = d["demande"]
            if quoi == "etat":
                self._repondre(qui, self.etat())
            elif quoi == "cartes":
                self._repondre(qui, {"cartes": [ecoute.fiche(x) for x in self.hub.refresh()]})
            elif quoi == "ecouter":
                self._ecouter(qui, min(SECONDES_MAX, max(1, float(d.get("secondes", 20)))))
            else:
                self._repondre(qui, {"erreur": f"demande inconnue : {quoi}"})
        except Exception as e:                   # le demandeur attend toujours une réponse
            log.warning("demande refusée : %s", texte[:200], exc_info=True)
            self._repondre(qui, {"erreur": str(e)})

    def _repondre(self, qui, reponse):
        self.canal.repondre(qui, json.dumps(reponse, ensure_ascii=False))

    def etat(self):
        from .. import __version__
        nom, avions, erreur = self.ctx.profil()
        sim = self.ctx.sim()
        return {"version": __version__, "profil": nom, "dossier": self.ctx.profile_path(),
                "avions": list(avions), "erreur_profil": erreur,
                "xplane": bool(getattr(sim, "connected", False)), "avion": self.ctx.aircraft()}

    def _ecouter(self, qui, secondes):
        ouvertes, refusees = ecoute.ouvrir(self.hub)
        self.ecoutes[qui] = (ecoute.Ecoute(ouvertes, secondes), len(ouvertes), refusees)
        self.pas.start()

    def _avancer(self):
        for qui, (e, n, refusees) in list(self.ecoutes.items()):
            if e.avancer():
                self._repondre(qui, {"actionne": e.resultat(), "ecoutees": n,
                                     "refusees": refusees})
                self._parti(qui)

    def _parti(self, qui):
        e = self.ecoutes.pop(qui, None)
        if e is not None:
            e[0].fermer()
        if not self.ecoutes:
            self.pas.stop()
