"""Sommaire de la page Simulateur : groupes, noms courts, matériel, pastilles."""

import os
import unittest

from pepit.logic import config, sommaire

ICI = os.path.dirname(os.path.abspath(__file__))
PROFIL_146 = os.path.join(ICI, "..", "config", "avions", "bae146-jf")


class TestSommaire(unittest.TestCase):
    def test_nom_court(self):
        self.assertEqual(sommaire.nom_court("Carburant (afficheur wifi)"), "Carburant")
        self.assertEqual(sommaire.nom_court("Pilote automatique 146"), "Pilote automatique 146")
        self.assertEqual(sommaire.nom_court("(tout)"), "(tout)")              # rien ne resterait

    def test_materiel(self):
        self.assertEqual(sommaire.materiel("WEB"), "tablette wifi")
        self.assertEqual(sommaire.materiel("SERIE"), "carte USB série")
        self.assertEqual(sommaire.materiel("IOCard-MCP"), "OpenCockpits MCP")
        self.assertEqual(sommaire.materiel("TCA Q-Eng 1&2"), "Thrustmaster TCA Q-Eng 1&2")
        self.assertEqual(sommaire.materiel("Bidule"), "Bidule")

    def test_etat(self):
        self.assertEqual(sommaire.etat("connectée (tablette 1.2.3.4)"), sommaire.OK)
        self.assertEqual(sommaire.etat("connectée, initialisation du bus échouée : x"),
                         sommaire.ATTENTE)
        self.assertEqual(sommaire.etat("en attente de la carte (serveur IOCP, port 8092)"),
                         sommaire.ATTENTE)
        for s in ("non trouvée", "erreur : port 8093 indisponible", "perdue : arrêt", None):
            self.assertEqual(sommaire.etat(s), sommaire.ABSENTE)

    def test_profil_146(self):
        c = config.load(PROFIL_146)
        statuts = {cid: "non trouvée" for cid in c.cards}
        statuts["ecran_annonces"] = "en attente de la tablette : ouvrir http://x:8093/"
        statuts["mcp"] = "connectée (/dev/hidraw3, port 1-4)"
        lignes = sommaire.lignes(c, statuts)
        par_id = {l.id: l for l in lignes}
        self.assertEqual(len(lignes), len(c.instruments))
        # groupes dans l'ordre : écrans, commandes, jauges et afficheurs
        rangs = [sommaire.GROUPES.index(l.groupe) for l in lignes]
        self.assertEqual(rangs, sorted(rangs))
        annonces = par_id["panneau_annonces"]
        self.assertEqual((annonces.groupe, annonces.nom), (sommaire.ECRANS, "Panneau d'annonces"))
        self.assertEqual((annonces.etat, annonces.detail), (sommaire.ATTENTE, "en attente · tablette wifi"))
        carburant = next(l for l in lignes if l.nom == "Carburant")
        self.assertEqual(carburant.groupe, sommaire.AFFICHEURS)
        self.assertEqual(carburant.detail, "non trouvée · carte wifi")
        self.assertIn("afficheur wifi", carburant.infobulle)                 # libellé complet
        mcp = next(l for l in lignes if c.instruments[l.id].card == "mcp")
        self.assertEqual((mcp.groupe, mcp.etat, mcp.detail),
                         (sommaire.COMMANDES, sommaire.OK, "OpenCockpits MCP"))
        self.assertEqual(sommaire.resume_cartes(statuts), (1, len(c.cards)))


if __name__ == "__main__":
    unittest.main()
