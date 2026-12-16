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


class TestEntete(unittest.TestCase):
    """En-tête de la vue d'un instrument : l'état en un mot, l'encadré rouge."""

    def setUp(self):
        self.c = config.load(PROFIL_146)
        self.inst = next(i for i in self.c.instruments.values() if i.card == "mcp")

    def test_connectee(self):
        e = sommaire.entete(self.inst, self.c, "connectée (/dev/hidraw3, port 1-4)")
        self.assertEqual((e.etat, e.mot, e.probleme), (sommaire.OK, "connectée", None))
        self.assertEqual(e.carte, "carte « mcp » (OpenCockpits MCP)")
        self.assertIn("/dev/hidraw3, port 1-4", e.details)           # replié, pas perdu
        self.assertEqual(e.titre, self.inst.label)

    def test_en_attente(self):
        e = sommaire.entete(self.inst, self.c, "en attente de la carte (/dev/hidraw3)")
        self.assertEqual((e.etat, e.mot, e.probleme), (sommaire.ATTENTE, "en attente", None))

    def test_non_trouvee(self):
        e = sommaire.entete(self.inst, self.c, None)
        self.assertEqual((e.etat, e.mot), (sommaire.ABSENTE, "non trouvée"))
        titre, detail = e.probleme
        self.assertEqual(titre, "Carte non trouvée")
        self.assertIn("page Périphériques", detail)

    def test_port_deja_pris(self):
        statut = ("erreur : port 8093 indisponible ([Errno 98] Adresse déjà utilisée)")
        titre, detail = sommaire.entete(self.inst, self.c, statut).probleme
        self.assertEqual(titre, "Port 8093 déjà utilisé")
        self.assertIn("[Errno 98]", detail)
        autre = sommaire.probleme("erreur : port 80 indisponible ([Errno 13] Permission"
                                  " non accordée)", "web", "tablette wifi")
        self.assertEqual(autre[0], "Port 80 indisponible")

    def test_perdue_et_erreur(self):
        self.assertEqual(sommaire.probleme("perdue : arrêt", "mcp", "x")[0], "Carte perdue")
        self.assertEqual(sommaire.probleme("erreur : boum", "mcp", "x"),
                         ("Carte en erreur", "erreur : boum"))


if __name__ == "__main__":
    unittest.main()
