"""Cartes reliées par le cockpit (série, IOCP, tablette) : ce que la page Cartes en montre,
et l'essai « tout lui renvoyer »."""

import unittest
from types import SimpleNamespace as NS

from pepit import langues
from pepit.hw.iocp import IocpServer
from pepit.logic import config
from pepit.logic.engine import Engine


class Concentrateur:
    def refresh(self):
        return []

    def close(self):
        pass


def moteur():
    return Engine(config.parse({
        "cards": {"radar": {"product": "SERIE", "usb": "1a86:7523"},
                  "carbu": {"product": "IOCP", "port": 8099},
                  "io": {"product": "PEPIT-GENERIQUE"}},
        "instruments": {
            "r": {"label": "Radar", "card": "radar", "controls": {}},
            "c": {"label": "Carburant", "card": "carbu", "controls": {}},
            "i": {"card": "io", "controls": {}}}}), Concentrateur())


class TestRelais(unittest.TestCase):
    def test_liste(self):
        e = moteur()
        cartes = {c["id"]: c for c in e.relais()}
        self.assertEqual(set(cartes), {"radar", "carbu"})            # pas la carte USB
        self.assertEqual(cartes["radar"]["liaison"], "port série")
        self.assertEqual(cartes["carbu"]["instruments"], ["Carburant"])
        self.assertTrue(cartes["radar"]["renvoyable"])

    def test_etat_traduit(self):
        """L'état reste en français dans status (journal, comparaisons, rapport) ; la page
        Cartes et la page Simulateur montrent sa traduction."""
        e = moteur()
        texte = "erreur : port {port} indisponible ({erreur})"
        langues._textes[texte] = "error: port {port} unavailable ({erreur})"
        try:
            e._etat("carbu", texte, port=8099, erreur="occupé")
            self.assertEqual(e.status["carbu"], "erreur : port 8099 indisponible (occupé)")
            cartes = {c["id"]: c for c in e.relais()}
            self.assertEqual(cartes["carbu"]["etat_affiche"], "error: port 8099 unavailable (occupé)")
        finally:
            langues._textes.pop(texte)
        self.assertEqual(e.etat_affiche("non trouvée"), "non trouvée")

    def test_renvoyer(self):
        e = moteur()
        self.assertFalse(e.renvoyer("radar"))                        # pas reliée
        lien = NS(ready=True, restarted=False, path="/dev/ttyUSB0", banner="PEPIT RADAR 1.0",
                  envoyees=3, perdues=0)
        e.links["radar"] = lien
        self.assertTrue(e.renvoyer("radar"))
        self.assertTrue(lien.restarted)                               # tout sera réaffiché
        details = {c["id"]: c for c in e.relais()}["radar"]["details"]
        self.assertIn("présentation : PEPIT RADAR 1.0", details)

    def test_renvoyer_iocp(self):
        serveur = IocpServer(port=0)
        client = NS(sent={"201": 5}, addr=("192.168.1.20", 1))
        serveur._clients.append(client)
        serveur.renvoyer()
        self.assertEqual(client.sent, {})


if __name__ == "__main__":
    unittest.main()
