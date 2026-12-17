"""Repérage de l'assistant « Assigner une commande » (étape 2) : ce qui bouge dans X-Plane
quand on actionne un bouton du cockpit 3D à la souris.

Deux sources, lues en lecture seule par la fenêtre :
- des datarefs écoutés (ceux de la recherche, 60 au plus) : X-Plane n'envoie que ce qui
  change ; la première valeur sert de référence, et pendant le calage (1,5 s) ce qui
  bouge tout seul (températures, carburant…) est écarté ;
- les commandes qu'X-Plane active : celle qu'on vient de cliquer. Celles que l'avion
  déclenche lui-même (le 146 active pitch_sync et wing_leveler à chaque image) sont
  écartées : actives pendant le calage du début de l'écoute, ou plus de RAFALE fois par
  seconde.

Le plus récent passe en tête de `recents` : un nom de dataref, ou ("cmd", nom).
"""

CALAGE = 1.5             # s : au début d'une écoute, ce qui bouge tout seul est écarté
RAFALE = 20              # activations d'une commande en une seconde : au-delà, ce n'est
                         # pas un clic (une molette va moins vite), l'avion la déclenche


class Reperage:
    def __init__(self, calage=CALAGE):
        self.calage = calage
        self.cmd_bruit = set()     # commandes que l'avion active lui-même : jamais montrées
        self._cmd_vues = {}        # commande → instants de ses dernières activations
        self.ecoute_commandes()
        self.oublier()

    def ecoute_commandes(self):
        """L'abonnement aux commandes (re)commence : un nouveau calage. Les commandes déjà
        reconnues comme bruit le restent."""
        self.fin_calage_cmd = None

    def oublier(self):
        """Une nouvelle commande du cockpit : ce qui avait bougé pour la précédente est oublié."""
        self.bouges = {}       # dataref → (valeur de départ, dernière valeur)
        self.vus = {}          # dataref → valeurs prises, dans l'ordre (positions d'un sélecteur)
        self.recents = []      # le dernier qui a bougé en tête : dataref, ou ("cmd", nom)
        self.clics = {}        # commande → nombre de clics vus
        self.repartir()

    def repartir(self):
        """Une nouvelle écoute (la recherche a changé) : nouvelle référence de départ ; ce
        qui a déjà bougé reste."""
        self.depart, self.bruit = {}, set()
        self.fin_calage = None
        self._calage_annonce = False

    def _en_tete(self, cle):
        if cle in self.recents:
            self.recents.remove(cle)
        self.recents.insert(0, cle)

    def valeurs(self, changes, maintenant):
        """Valeurs reçues {dataref: valeur} ; True si l'une a bougé (hors calage et bruit).
        Un dataref revenu à sa valeur de départ (ressort) a quand même bougé."""
        if changes and self.fin_calage is None:
            self.fin_calage = maintenant + self.calage
        calage = self.en_calage(maintenant)
        bouge = False
        for ref, v in changes.items():
            if ref not in self.depart:
                self.depart[ref] = v                     # première valeur : la référence
            elif calage:                                 # bouge tout seul : écarté
                self.bruit.add(ref)
                self.depart[ref] = v
            elif ref not in self.bruit:
                bouge = True
                self.bouges[ref] = (self.depart[ref], v)
                self._en_tete(ref)
                vus = self.vus.setdefault(ref, [])
                if v not in vus:
                    vus.append(v)
        return bouge

    def en_calage(self, maintenant):
        return self.fin_calage is not None and maintenant < self.fin_calage

    def calage_fini(self, maintenant):
        """True une seule fois, quand le calage vient de se terminer (pour l'annoncer)."""
        if self.fin_calage is None or self.en_calage(maintenant) or self._calage_annonce:
            return False
        self._calage_annonce = True
        return True

    def commandes(self, noms, maintenant):
        """Commandes qu'X-Plane vient d'activer (appelé à chaque relève, même sans rien :
        le calage part de la première). En tête, la dernière tout en haut ; rend celles qui
        sont gardées, sans le bruit."""
        if self.fin_calage_cmd is None:
            self.fin_calage_cmd = maintenant + self.calage
        calage = maintenant < self.fin_calage_cmd
        gardees = []
        for nom in noms:
            if nom in self.cmd_bruit:
                continue
            vues = [t for t in self._cmd_vues.get(nom, ()) if maintenant - t < 1.0]
            vues.append(maintenant)
            self._cmd_vues[nom] = vues
            if calage or len(vues) > RAFALE:              # l'avion la déclenche lui-même
                self._bruit_commande(nom)
                continue
            self.clics[nom] = self.clics.get(nom, 0) + 1
            self._en_tete(("cmd", nom))
            gardees.append(nom)
        return [n for n in gardees if n not in self.cmd_bruit]

    def _bruit_commande(self, nom):
        self.cmd_bruit.add(nom)
        self.clics.pop(nom, None)
        if ("cmd", nom) in self.recents:
            self.recents.remove(("cmd", nom))

    def a_bouge(self, ref):
        return ref in self.bouges

    def commande_cliquee(self, nom):
        return ("cmd", nom) in self.recents
