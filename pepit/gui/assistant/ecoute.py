"""Étape 2 de l'assistant : ce qui bouge dans le cockpit 3D (valeurs écoutées,
commandes cliquées), le choix d'une cible et sa valeur en direct."""

import html
import logging
import threading
import time

from PySide6.QtCore import Qt

from ...langues import tr
from ...logic.catalogue import COMMANDE, DATAREF, FONCTION, acceptables
from ...sim import xplane_catalog
from ...sim.xplane_web import XPlaneCommandes, XPlaneWeb

from .communs import ETIQUETTES, ORIGINES_AFFICHEES, REPERAGE_MAX, _affiche
from .vues import dire

log = logging.getLogger(__name__)


class Ecoute:
    # ------------------------------------------------------------ écoute des valeurs
    def _ecouter(self):
        """Étape 2 : écoute les datarefs de la recherche (60 au plus, jamais tout l'avion) ;
        ceux qui bougent quand on actionne la commande dans le cockpit 3D passent en tête.
        Relancée quand la recherche change ; ce qui a déjà bougé reste affiché."""
        if self.pages.currentIndex() != 1 or not getattr(self, "_xplane_ok", False):
            self._arreter_suivi()
            return
        refs = []                     # tous les datarefs de la recherche, quel que soit le type
        tous = self.catalogue.rechercher(self.recherche.text(), None, limite=1000,
                                         origines=self._origines()) if self.catalogue else []
        for e in tous:
            ref = self._dataref_de(e)
            if ref and ref not in refs:
                refs.append(ref)
        # ceux de l'avion d'abord (on clique presque toujours une commande de l'avion), puis
        # ceux d'X-Plane (sim/…), nombreux et aux noms courts, qui passaient devant
        refs.sort(key=lambda r: r.startswith("sim/"))
        self._nb_refs = len(refs)
        if not refs:
            self._arreter_suivi()
            self.source.setText(tr("Cliquez la commande dans le cockpit d'X-Plane : elle apparaît en"
                                   " tête. Sans commande (un interrupteur qui ne fait que changer"
                                   " une valeur), tapez un ou deux mots du bouton en anglais"
                                   " (« fuel pump », « beacon ») : Pepit écoute ces valeurs, et"
                                   " celle qui bouge s'affiche en tête."))
            return
        refs = refs[:REPERAGE_MAX]
        if self._suivi is not None and self._suivi.names == refs:
            return                                   # mêmes valeurs : l'écoute continue
        self._arreter_suivi()
        host, port = self.ctx.web_address() if self.ctx else ("127.0.0.1", 8086)
        self._suivi = XPlaneWeb(host, port)
        for ref in refs:
            self._suivi.subscribe(ref)
        self._suivi.start()
        self.reperage.repartir()     # nouvelle référence ; ce qui a bougé reste affiché
        self._suivi_timer.start()
        trop = " " + tr("(les {max} premiers sur {n} : précisez la recherche)").format(
            max=REPERAGE_MAX, n=self._nb_refs) if self._nb_refs > REPERAGE_MAX else ""
        self.source.setText(tr("Écoute de {n} valeurs de la recherche{trop}…").format(
            n=len(refs), trop=trop))

    def _suivi_poll(self):
        if self._suivi is None:
            return
        maintenant = time.monotonic()
        bouge = self.reperage.valeurs(self._suivi.poll(), maintenant)
        if self.reperage.calage_fini(maintenant):
            bruit = self.reperage.bruit
            ecartes = " " + tr("({n} écartés : ils bougent tout seuls)").format(n=len(bruit)) \
                if bruit else ""
            trop = " " + tr("(les {max} premières sur {n} : précisez la recherche)").format(
                max=REPERAGE_MAX, n=self._nb_refs) if self._nb_refs > REPERAGE_MAX else ""
            self.source.setText(tr("À l'écoute de {n} valeurs{trop}{ecartes}. Actionnez la"
                                   " commande à la souris dans le cockpit d'X-Plane : ce qui"
                                   " bouge s'affiche en tête.").format(
                                       n=len(self._suivi.names), trop=trop, ecartes=ecartes))
        if self._suivi.error and not self._suivi.connected:
            self.source.setText(tr("Écoute des valeurs : X-Plane ne répond pas ({erreur}).").format(
                erreur=self._suivi.error))
        if bouge:
            self._chercher()

    # ------------------------------------------------------------ commandes cliquées
    def _suivre_commandes(self):
        """Étape 2 : suivre les commandes qu'X-Plane active (lecture seule), pour proposer
        celle qu'on vient de cliquer dans le cockpit 3D."""
        if self._cmd_suivi is not None or not getattr(self, "_xplane_ok", False):
            return
        host, port = self.ctx.web_address() if self.ctx else ("127.0.0.1", 8086)
        self._cmd_suivi = XPlaneCommandes(host, port).start()
        self.reperage.ecoute_commandes()
        self._cmd_timer.start()

    def _arreter_commandes(self):
        self._cmd_timer.stop()
        if self._cmd_suivi is not None:
            self._cmd_suivi.close()
            self._cmd_suivi = None

    def _cmd_poll(self):
        if self._cmd_suivi is None or self.catalogue is None or not self._cmd_suivi.connected:
            return
        # relevé même vide : le calage (ce que l'avion active lui-même) part de la connexion
        noms = self.reperage.commandes(self._cmd_suivi.poll(), time.monotonic())
        if not noms:
            return
        self._chercher()
        dernier = self.catalogue.exact(noms[-1])
        if dernier is not None and dernier.kind == COMMANDE and self.detection is not None \
                and acceptables(self.detection.kind)(dernier):
            for r in range(self.bouge_liste.count()):  # la dernière cliquée est choisie
                if getattr(self.bouge_liste.item(r).data(Qt.UserRole), "name", None) == dernier.name:
                    self.bouge_liste.setCurrentRow(r)
                    break

    def _arreter_suivi(self):
        self._suivi_timer.stop()
        if self._suivi is not None:
            self._suivi.close()
            self._suivi = None

    def _choisir(self, item, _previous=None):
        e = item.data(Qt.UserRole) if item is not None else None
        self.cible = e
        self._etat_suivant()
        self._construire_options()
        self._maj_plus()
        if e is None:
            dire(self.detail, "")
            self._valeur_timer.stop()
            return
        dire(self.detail, f"<b>{html.escape(e.name)}</b> ({_affiche(ORIGINES_AFFICHEES, e.origine)},"
                          f" {_affiche(ETIQUETTES, e.kind)})"
                          + (f"<br>{html.escape(e.description)}" if e.description else ""))
        self._valeur_dataref = self._dataref_de(e)
        if self._valeur_dataref:
            self._lire_valeur()
            self._valeur_timer.start()
        else:
            self._valeur_timer.stop()

    def _dataref_de(self, e):
        if e.kind == DATAREF:
            return e.name
        if e.kind == FONCTION and self.ctx and self.ctx.cockpit():
            entry = self.ctx.cockpit().dictionary.functions.get(e.name, {})
            return entry.get("dataref") or entry.get("etat")
        return None

    def _lire_valeur(self):
        nom = getattr(self, "_valeur_dataref", None)
        if not nom or not self.ctx:
            return
        host, port = self.ctx.web_address()

        def lire():
            try:
                v = xplane_catalog.valeur(nom, host, port)
            except Exception as err:
                if not isinstance(err, OSError):
                    log.exception("valeur de %s illisible", nom)
                v = tr("illisible ({erreur})").format(erreur=err)
            self._arrivee.valeur.emit(nom, v)

        threading.Thread(target=lire, daemon=True).start()

    def _valeur_lue(self, nom, v):
        if nom == getattr(self, "_valeur_dataref", None) and self.cible is not None:
            valeur = tr("<br><i>valeur actuelle dans X-Plane : {valeur}</i>")
            base = self.detail.text().split(valeur.partition("{valeur}")[0])[0]
            self.detail.setText(base + valeur.format(valeur=v))
