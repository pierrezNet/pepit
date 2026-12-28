"""Le serveur MCP : le protocole (pepit/serveur_mcp), les outils (logic/outils), l'écoute des
cartes (logic/ecoute) et ce que répond le Pepit ouvert (app/service). Ni carte, ni X-Plane."""

import io
import json
import os
import queue
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import yaml
from PySide6.QtWidgets import QApplication

from pepit import serveur_mcp
from pepit.app import instance
from pepit.app.service import Service
from pepit.hw import cards
from pepit.hw.device import Event
from pepit.hw.hidraw import HidInfo
from pepit.hw.manager import Detected
from pepit.logic import ecoute, outils
from pepit.logic.outils import OutilErreur, Outils, empreinte_de

APP = QApplication.instance() or QApplication([])
RACINE = Path(__file__).resolve().parent.parent
IO32 = Detected(HidInfo("/dev/faux", "EFDE", "USB32I04AD", "EFDE", "1-4", "04d8:0001"),
                cards.EFDE_IO32)
COMMANDES = [{"name": "sim/lights/landing_lights_on", "description": "Landing lights on."}]
DATAREFS = [{"name": "sim/cockpit2/x_landing", "value_type": "int", "is_writable": True}]


class FausseCarte:
    def __init__(self, type_=cards.EFDE_IO32, n=32):
        self.type, self.file = type_, queue.Queue()
        self.file.put(Event("ready", 0.0, value=[0] * n))
        self.rendue = False

    def listen(self):
        return self.file

    def unlisten(self, _q):
        self.rendue = True

    def appui(self, i, t=1.0):
        self.file.put(Event("input", t, index=i, value=1))
        self.file.put(Event("input", t + 0.2, index=i, value=0))


class FauxHub:
    def __init__(self, carte=None, refus=None):
        self.carte, self.refus, self.ferme = carte, refus, False

    def refresh(self):
        return [IO32]

    def open(self, _d):
        if self.refus:
            raise PermissionError(self.refus)
        return self.carte

    def close(self):
        self.ferme = True


class TestEcoute(unittest.TestCase):
    def setUp(self):
        self.t = 0.0
        self.carte = FausseCarte()
        self.e = ecoute.Ecoute([(IO32, self.carte)], 20, lambda: self.t)

    def test_poussoir_puis_calme(self):
        self.assertFalse(self.e.avancer())
        self.t = 5
        self.carte.appui(12)
        self.assertFalse(self.e.avancer())           # le geste peut continuer
        self.t = 5 + ecoute.CALME
        self.assertTrue(self.e.avancer())
        (r,) = self.e.resultat()
        self.assertEqual((r["geste"]["type"], r["geste"]["entrees"]), ("poussoir", [12]))
        self.assertEqual((r["produit"], r["port_usb"]), ("USB32I04AD", "1-4"))
        self.e.fermer()
        self.assertTrue(self.carte.rendue)

    def test_rien(self):
        self.t = 19
        self.assertFalse(self.e.avancer())
        self.t = 20
        self.assertTrue(self.e.avancer())
        self.assertEqual(self.e.resultat(), [])

    def test_axe_et_tremblement(self):
        for v in (100, 101, 99, 102):
            self.carte.file.put(Event("axis", 0, index=1, value=v))
        self.assertFalse(self.e.avancer())
        self.assertIsNone(self.e.dernier)
        for v in (120, 160, 200):
            self.carte.file.put(Event("axis", 0, index=1, value=v))
        self.e.avancer()
        (a,) = self.e.resultat()[0]["axes_bouges"]
        self.assertEqual((a["axe"], a["depart"], a["arrivee"]), (1, 100, 200))

    def test_direct_referme_les_cartes(self):
        hub = FauxHub(refus="non")
        with mock.patch.object(ecoute.Direct, "_attendre_nano"), \
                mock.patch.object(ecoute, "CALME", 0.05):
            r = ecoute.Direct(lambda: hub).ecouter(0.05)
            self.assertEqual((r["ecoutees"], len(r["refusees"]), hub.ferme), (0, 1, True))
            self.carte.appui(3)
            hub = FauxHub(self.carte)
            r = ecoute.Direct(lambda: hub).ecouter(5)
        self.assertEqual(r["actionne"][0]["geste"]["entrees"], [3])


class FauxDirect:
    def __init__(self):
        self.actionne = []

    def cartes(self):
        return [ecoute.fiche(IO32)]

    def ecouter(self, _s, _annule):
        return {"actionne": self.actionne, "ecoutees": 1, "refusees": []}


class AvecOutils(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / "config"
        for p in ("exemple-nano", "bae146-jf"):
            shutil.copytree(RACINE / "config/avions" / p, self.config / "avions" / p)
        for f in ("dictionnaire", "cadrans"):
            shutil.copytree(RACINE / "config" / f, self.config / f)
        shutil.copy(RACINE / "config/materiel.yaml", self.config)
        self.reponse = None                      # Pepit fermé
        self.direct = FauxDirect()
        self.xplane = mock.Mock(return_value=(COMMANDES, DATAREFS))
        self.o = Outils(lambda *_a: self.reponse, self.direct, "config/avions/bae146-jf",
                        self.config, lister=self.xplane)

    def yaml(self, nom, **args):
        return yaml.safe_load(self.o.appeler(nom, args))

    def refuse(self, contient, nom, **args):
        with self.assertRaises(OutilErreur) as e:
            self.o.appeler(nom, args)
        self.assertIn(contient, str(e.exception))


class TestOutils(AvecOutils):
    def test_etat(self):
        e = self.yaml("etat")
        self.assertFalse(e["pepit_ouvert"])
        self.assertEqual(e["profil_retenu"], "bae146-jf")
        self.assertEqual([p["nom"] for p in e["profils"]], ["bae146-jf", "exemple-nano"])
        self.reponse = {"profil": "exemple-nano", "xplane": True, "avion": "C172"}
        self.assertEqual(self.yaml("etat")["avion_dans_xplane"], "C172")
        self.assertEqual(self.yaml("lire")["profil"], "exemple-nano")    # le profil chargé

    def test_cartes(self):
        c = self.yaml("cartes")
        self.assertEqual(c["branchees"][0]["carte"], "io32")
        io32 = next(d for d in c["declarees"] if d["carte"] == "io32")
        self.assertTrue(io32["branchee"])
        self.assertEqual(io32["entrees_utilisees"][12], "transpondeur.mode")

    def test_ecouter(self):
        self.direct.actionne = [{**ecoute.fiche(IO32), "geste": {
            "type": "poussoir", "entrees": [12], "texte": "…"}}]
        (a,) = self.yaml("ecouter", secondes=5)["actionne"]
        self.assertEqual((a["carte"], a["deja_utilisees"]), ("io32", {12: "transpondeur.mode"}))
        self.direct.actionne = []
        self.assertIn("rien n'a bougé", self.yaml("ecouter")["remarque"])

    def test_chercher(self):
        r = self.yaml("chercher", texte="landing", sorte="commande")
        self.assertEqual([x["nom"] for x in r["resultats"]], ["sim/lights/landing_lights_on"])
        self.assertTrue(self.yaml("chercher", texte="transpondeur")["resultats"][0]["definition"])
        self.assertEqual(self.xplane.call_count, 1)          # la liste est gardée
        self.assertEqual(len(self.yaml("chercher", texte="a", limite=2)["resultats"]), 2)

    def test_chercher_sans_xplane(self):
        self.xplane.side_effect = OSError("refusé")
        r = self.yaml("chercher", texte="transpondeur")
        self.assertTrue(r["resultats"])
        self.assertIn("X-Plane ne répond pas", r["remarque"])

    def test_documentation(self):
        for page in outils.PAGES:
            self.assertLess(len(self.o.appeler("documentation", {"page": page})), 14000, page)
        t = self.o.appeler("documentation", {"page": "types", "section": "encodeur"})
        self.assertTrue(t.startswith("## Encodeurs"))
        self.assertNotIn("](", t)
        t = self.o.appeler("documentation", {"page": "types", "section": "poussoir"})
        self.assertTrue(t.startswith("| `"))                 # dans aucun titre
        self.assertIn("\n## ", t)
        self.refuse("sections", "documentation", page="types", section="zzz")

    def test_parametres(self):
        self.refuse("manquant", "chercher")
        self.refuse("inconnu", "etat", x=1)
        self.refuse("attendu", "ecouter", secondes=900)
        self.refuse("attendu", "documentation", page="secrets")

    def test_rien_hors_des_profils(self):
        for f in ("../sim.yaml", "/etc/passwd", "a/b.yaml", "notes.txt", ".yaml"):
            self.refuse("nom de fichier", "lire", fichier=f)
            self.refuse("nom de fichier", "ecrire", fichier=f, texte="format: 1\n")
        self.refuse("profil inconnu", "lire", profil="../..")

    def test_ecrire(self):
        radio = self.config / "avions/exemple-nano/radio.yaml"
        avant = radio.read_text(encoding="utf-8")
        cible = {"profil": "exemple-nano", "fichier": "radio.yaml"}
        lu = self.o.appeler("lire", cible)
        self.assertIn(empreinte_de(avant), lu)
        self.assertTrue(lu.endswith(avant))
        self.refuse("libele", "ecrire", texte=avant.replace("libelle", "libele"),
                    empreinte=empreinte_de(avant), **cible)
        apres = avant.replace("Radio COM1", "Radio 1", 2)
        self.refuse("Lisez-le", "ecrire", texte=apres, **cible)
        self.refuse("Relisez-le", "ecrire", texte=apres, empreinte="0" * 16, **cible)
        self.assertEqual(radio.read_text(encoding="utf-8"), avant)       # rien d'écrit
        r = self.o.appeler("ecrire", {"texte": apres, "empreinte": empreinte_de(avant), **cible})
        self.assertEqual(radio.read_text(encoding="utf-8"), apres)
        self.assertIn(empreinte_de(apres), r)
        (copie,) = (self.config / "sauvegardes/avant-ia").rglob("radio.yaml")
        self.assertEqual(copie.read_text(encoding="utf-8"), avant)

    def test_nouveau_fichier(self):
        cible = {"profil": "exemple-nano", "fichier": "notes.yaml", "texte": "format: 1"}
        self.assertIn("nouveau_fichier: true", self.o.appeler("verifier", cible))
        self.assertFalse((self.config / "avions/exemple-nano/notes.yaml").exists())
        self.o.appeler("ecrire", cible)
        self.assertEqual((self.config / "avions/exemple-nano/notes.yaml").read_text(),
                         "format: 1\n")

    def test_materiel_qui_casse_un_profil(self):
        """Une carte renommée : la faute est dans les profils qui la citent."""
        texte = (self.config / "materiel.yaml").read_text(encoding="utf-8")
        self.assertIn("\n  io32:", texte)
        r = self.o.appeler("verifier", {"profil": "bae146-jf", "fichier": "materiel.yaml",
                                        "texte": texte.replace("\n  io32:", "\n  io33:")})
        self.assertIn("bae146-jf ne se chargerait plus", r.replace("\n    ", " "))

    def test_sans_profil_retenu(self):
        self.o.defaut = ""
        self.refuse("précisez lequel (bae146-jf", "lire")

    def test_lecture_seule(self):
        o = Outils(lambda *_a: None, self.direct, "", self.config, ecriture=False)
        self.assertFalse(o.connait("ecrire"))
        self.assertTrue(o.connait("verifier"))


class TestProtocole(AvecOutils):
    def parler(self, *messages):
        entree = io.BytesIO(b"".join(
            (m if isinstance(m, bytes) else json.dumps(m).encode()) + b"\n" for m in messages))
        sortie = io.BytesIO()
        serveur_mcp.servir(self.o, entree, sortie)
        return [json.loads(x) for x in sortie.getvalue().splitlines()]

    @staticmethod
    def demande(n, methode, **params):
        return {"jsonrpc": "2.0", "id": n, "method": methode, "params": params}

    def test_client_ancien(self):
        r = self.parler(
            self.demande(1, "initialize", protocolVersion="2025-06-18", capabilities={}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            self.demande(2, "ping"), self.demande(3, "tools/list"),
            self.demande(4, "tools/call", name="etat", arguments={}))
        self.assertEqual([x["id"] for x in r], [1, 2, 3, 4])
        self.assertEqual(r[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(r[1]["result"], {})
        noms = {t["name"]: t for t in r[2]["result"]["tools"]}
        self.assertEqual(len(noms), len(outils.OUTILS))
        self.assertTrue(noms["etat"]["annotations"]["readOnlyHint"])
        self.assertTrue(noms["ecrire"]["annotations"]["destructiveHint"])
        self.assertNotIn("resultType", r[2]["result"])
        self.assertFalse(r[3]["result"]["isError"])
        self.assertIn("bae146-jf", r[3]["result"]["content"][0]["text"])

    def test_client_recent(self):
        meta = {serveur_mcp.VERSION: "2026-07-28"}
        r = self.parler(self.demande("d", "server/discover", _meta=meta),
                        self.demande("l", "tools/list", _meta=meta),
                        self.demande("a", "tools/call", name="etat", _meta=meta),
                        self.demande("x", "tools/list", _meta={serveur_mcp.VERSION: "1900-01-01"}))
        r = {x["id"]: x for x in r}
        self.assertIn("2026-07-28", r["d"]["result"]["supportedVersions"])
        for k in "dla":
            self.assertEqual(r[k]["result"]["resultType"], "complete")
        self.assertIn("ttlMs", r["l"]["result"])
        self.assertEqual(r["x"]["error"]["code"], -32022)

    def test_version_inconnue_a_l_ouverture(self):
        (r,) = self.parler(self.demande(1, "initialize", protocolVersion="1999-01-01"))
        self.assertEqual(r["result"]["protocolVersion"], "2025-11-25")

    def test_erreurs(self):
        r = self.parler(b"{oups", [], self.demande(1, "resources/list"),
                        self.demande(2, "tools/call", name="lancer_missile"),
                        self.demande(3, "tools/call", name="lire", arguments={"profil": "x"}),
                        {"jsonrpc": "2.0", "method": "notifications/autre"})
        self.assertEqual([x["error"]["code"] for x in r[:4]], [-32700, -32600, -32601, -32602])
        self.assertTrue(r[4]["result"]["isError"])           # l'IA peut se corriger
        self.assertEqual(len(r), 5)

    def test_panne_d_un_outil(self):
        self.o.etat = mock.Mock(side_effect=RuntimeError("aïe"))
        with self.assertLogs("pepit.serveur_mcp", "ERROR"):
            (r,) = self.parler(self.demande(1, "tools/call", name="etat"))
        self.assertEqual(r["error"]["code"], -32603)

    def test_annuler(self):
        en_cours, recus = threading.Event(), []

        def ecouter(_s, annule):
            en_cours.set()
            while not annule():
                time.sleep(0.005)
        self.direct.ecouter = ecouter
        s = serveur_mcp.Serveur(self.o, recus.append)
        s.ligne(json.dumps(self.demande(7, "tools/call", name="ecouter")))
        self.assertTrue(en_cours.wait(5))
        s.ligne(json.dumps(self.demande(8, "ping")))         # répond pendant l'écoute
        self.assertEqual([r["id"] for r in recus], [8])
        s.ligne(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled",
                            "params": {"requestId": 7}}))
        s.fermer()
        self.assertEqual([r["id"] for r in recus], [8])      # pas de réponse à une annulée


class TestPepitOuvert(unittest.TestCase):
    def setUp(self):
        self.nom = f"pepit-test-{os.getpid()}-{time.monotonic_ns()}"
        self.canal = instance.Instance(self.nom)
        self.assertTrue(self.canal.listen())
        self.addCleanup(self.canal.close)

    def demander(self, demande, attente=5, annule=lambda: False):
        """La question part d'un autre fil, comme d'un autre programme."""
        out = []

        def poser():
            try:
                out.append(instance.demander(demande, attente, annule, self.nom))
            except instance.SansReponse as e:
                out.append(e)
        fil = threading.Thread(target=poser)
        fil.start()
        fin = time.monotonic() + 10
        while fil.is_alive() and time.monotonic() < fin:
            APP.processEvents()
            time.sleep(0.002)
        fil.join(1)
        for _ in range(20):                      # la déconnexion
            APP.processEvents()
            time.sleep(0.002)
        return out[0]

    def service(self, hub):
        ctx = SimpleNamespace(
            profil=lambda: ("c172", ("C172",), ""), profile_path=lambda: "/x/c172",
            sim=lambda: SimpleNamespace(connected=True), aircraft=lambda: "C172")
        s = Service(self.canal, ctx, hub)
        self.addCleanup(s.deleteLater)
        return s

    def test_etat_cartes_et_inconnue(self):
        self.service(FauxHub())
        self.assertEqual(self.demander({"demande": "etat"})["profil"], "c172")
        (c,) = self.demander({"demande": "cartes"})["cartes"]
        self.assertEqual(c["entrees"], 32)
        with self.assertLogs("pepit.app.service", "WARNING"):
            self.assertIn("erreur", self.demander({"demande": []}) | {"erreur": 1})
            self.assertIn("erreur", self.demander({}))

    def test_ecouter(self):
        carte = FausseCarte()
        carte.appui(5)
        s = self.service(FauxHub(carte))
        with mock.patch.object(ecoute, "CALME", 0.05):
            r = self.demander({"demande": "ecouter", "secondes": 5})
        self.assertEqual(r["actionne"][0]["geste"]["entrees"], [5])
        self.assertTrue(carte.rendue)
        self.assertFalse(s.pas.isActive())

    def test_demandeur_parti(self):
        carte = FausseCarte()
        s = self.service(FauxHub(carte))
        debut = time.monotonic()
        self.assertIsNone(self.demander({"demande": "ecouter", "secondes": 30}, 40,
                                        lambda: time.monotonic() - debut > 0.3))
        self.assertTrue(carte.rendue)
        self.assertEqual(s.ecoutes, {})

    def test_ancien_pepit_se_tait(self):
        lignes = []
        self.canal.message.connect(lignes.append)
        self.assertIsInstance(self.demander({"demande": "etat"}, 0.3), instance.SansReponse)
        self.assertEqual(lignes, [])

    def test_pepit_ferme(self):
        self.assertIsNone(instance.demander({"demande": "etat"}, name="pepit-personne"))


if __name__ == "__main__":
    unittest.main()
