"""L'assistant du volet (logic/claude.py, gui/coque.py, app/ia.py) contre un faux service
d'Anthropic, sur cette machine : le vrai SDK, les vraies requêtes, rien ne sort."""

import http.server
import json
import os
import shutil
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtWidgets import QApplication

from pepit.logic import assistant, claude
from pepit.logic.assistant import Contexte
from pepit.logic.outils import Outils

APP = QApplication.instance() or QApplication([])
CLE = "sk-ant-essai-0123456789abcdef"
PROFIL = "format: 1\n\n# mes voyants\ninstruments:\n  a:\n    libelle: A\n    carte: io32\n" \
         "    commandes:\n      phares:\n        type: poussoir\n        entrees:\n" \
         "          3: sim/lights/landing_lights_toggle\n"


def attendre(condition, secondes=10):
    fin = time.monotonic() + secondes
    while not condition():
        if time.monotonic() > fin:
            return False
        APP.processEvents()
        time.sleep(0.005)
    return True


def texte(t):
    return {"type": "text", "text": t}


def outil(nom, **arguments):
    return {"type": "tool_use", "id": f"toolu_{nom}", "name": nom, "input": arguments}


class Service(http.server.ThreadingHTTPServer):
    """Répond tour à tour par `reponses` : liste de blocs, (code, erreur), ou fonction."""

    daemon_threads = True

    def __init__(self, reponses):
        self.reponses, self.recues, self.entetes = list(reponses), [], []
        super().__init__(("127.0.0.1", 0), _Requete)
        self.adresse = f"http://127.0.0.1:{self.server_address[1]}"
        threading.Thread(target=self.serve_forever, daemon=True).start()


class _Requete(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_a):
        pass

    def _json(self, code, data):
        corps = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):                            # models.retrieve : la clé est-elle bonne ?
        if CLE in str(self.headers):
            self._json(200, {"type": "model", "id": self.path.split("/")[3].split("?")[0],
                             "display_name": "x", "created_at": "2026-01-01T00:00:00Z"})
        else:
            self._refus(401, "authentication_error")

    def _refus(self, code, sorte):
        self._json(code, {"type": "error", "error": {"type": sorte, "message": "non"}})

    def do_POST(self):
        self.server.recues.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
        self.server.entetes.append(dict(self.headers))
        r = self.server.reponses.pop(0)
        if callable(r):
            r = r(self.server.recues[-1])
        if isinstance(r, tuple):
            return self._refus(*r)
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        try:
            for sorte, d in self._flux(r):
                self.wfile.write(f"event: {sorte}\ndata: {json.dumps({'type': sorte, **d})}\n\n"
                                 .encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    @staticmethod
    def _flux(blocs):
        yield "message_start", {"message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": claude.MODELE,
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 1,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}}
        for i, b in enumerate(blocs):
            vide = {**b, "text": ""} if b["type"] == "text" else {**b, "input": {}}
            yield "content_block_start", {"index": i, "content_block": vide}
            if b["type"] == "text":
                for mot in b["text"].split(" "):
                    yield "content_block_delta", {"index": i, "delta": {
                        "type": "text_delta", "text": mot + " "}}
            else:
                yield "content_block_delta", {"index": i, "delta": {
                    "type": "input_json_delta", "partial_json": json.dumps(b["input"])}}
            yield "content_block_stop", {"index": i}
        fin = "tool_use" if any(b["type"] == "tool_use" for b in blocs) else "end_turn"
        yield "message_delta", {"delta": {"stop_reason": fin, "stop_sequence": None},
                                "usage": {"output_tokens": 500}}
        yield "message_stop", {}


class AvecService(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dossier)
        self.profil = self.dossier / "config" / "avions" / "essai"
        self.profil.mkdir(parents=True)
        (self.profil / "sim.yaml").write_text("format: 1\nsim:\n  type: xplane\n"
                                              "  avions: [C172]\n")
        (self.dossier / "config" / "materiel.yaml").write_text(
            "format: 1\ncartes:\n  io32:\n    produit: USB32I04AD\n")
        self.fichier = self.profil / "voyants.yaml"
        self.fichier.write_text(PROFIL)

    def outils(self):
        return Outils(lambda *_a: None, None, "config/avions/essai", self.dossier / "config",
                      lister=lambda *_a: ([], []))

    def claude(self, *reponses):
        self.service = Service(reponses)
        self.addCleanup(self.service.server_close)
        self.addCleanup(self.service.shutdown)
        return claude.Claude(self.outils, CLE, adresse=self.service.adresse)

    def empreinte(self):
        from pepit.logic.outils import empreinte_de
        return empreinte_de(self.fichier.read_text())

    def ecriture(self, texte_yaml):
        return outil("ecrire", fichier="voyants.yaml", texte=texte_yaml,
                     empreinte=self.empreinte())


class TestConversation(AvecService):
    def poser(self, c, question="?"):
        """Les (quoi, valeur) d'un échange, jusqu'à FIN."""
        dits, fini = [], threading.Event()

        def dire(quoi, valeur=None):
            dits.append((quoi, valeur))
            if quoi == assistant.FIN:
                fini.set()

        c.demander(question, Contexte(page="cartes", profil="config/avions/essai",
                                      selection="io32"), dire)
        self.assertTrue(fini.wait(10))
        return dits

    def test_outils_puis_reponse(self):
        c = self.claude([texte("Je regarde."), outil("lire", fichier="voyants.yaml")],
                        [texte("L'entrée 3 allume les phares.")])
        dits = self.poser(c, "Que fait l'entrée 3 ?")
        self.assertEqual(dits[-1], (assistant.FIN, ""))
        self.assertIn("allume les phares", "".join(v for q, v in dits if q == assistant.TEXTE))
        self.assertIn((assistant.ETAT, "Lit voyants.yaml…"), dits)
        un, deux = self.service.recues
        self.assertEqual((un["model"], un["output_config"]), (claude.MODELE, {"effort": "medium"}))
        self.assertIn("page cartes, profil essai, affiché : io32", un["messages"][0]["content"])
        rendu = deux["messages"][2]["content"][0]
        self.assertEqual((rendu["tool_use_id"], rendu["is_error"]), ("toolu_lire", False))
        self.assertIn("# mes voyants", rendu["content"])
        # le cache : le début de la deuxième demande est la première, mot pour mot
        self.assertEqual((un["system"], un["tools"], un["messages"][0]),
                         (deux["system"], deux["tools"], deux["messages"][0]))
        self.assertAlmostEqual(c.depense, 2 * (1000 * 4 + 500 * 20) / 1e6)

    def test_outil_en_erreur(self):
        c = self.claude([outil("lire", fichier="../../secret.yaml"), outil("inconnu")],
                        [texte("Bon.")])
        self.poser(c)
        rendus = self.service.recues[1]["messages"][-1]["content"]
        self.assertEqual([r["is_error"] for r in rendus], [True, True])

    def test_cle_refusee_puis_reprise(self):
        c = self.claude((401, "authentication_error"), [texte("Oui.")])
        self.assertIn("refuse cette clé", self.poser(c)[-1][1])
        self.assertEqual(self.poser(c)[-1], (assistant.FIN, ""))
        self.assertEqual([m["role"] for m in self.service.recues[1]["messages"]],
                         ["user", "user"])

    def test_etapes_bornees(self):
        c = self.claude(*[[outil("etat")]] * 3)
        with mock.patch.object(claude, "ETAPES_MAX", 3):
            self.assertIn("3 étapes", self.poser(c)[-1][1])
        self.assertEqual(c.historique[-1]["role"], "user")       # « continue » peut suivre

    def test_variables_d_environnement_ignorees(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "autre",
                                          "ANTHROPIC_AUTH_TOKEN": "autre",
                                          "ANTHROPIC_BASE_URL": "http://127.0.0.1:1"}):
            self.poser(self.claude([texte("Oui.")]))
        entetes = str(self.service.entetes[0])
        self.assertIn(CLE, entetes)
        self.assertNotIn("autre", entetes)

    def test_neuf(self):
        c = self.claude([texte("Un.")], [texte("Deux.")])
        self.poser(c)
        n = c.neuf()
        self.assertEqual((n.historique, n.depense), ([], 0.0))
        self.poser(n)
        self.assertEqual(len(self.service.recues[1]["messages"]), 1)


class TestDansLePanneau(AvecService):
    def panneau(self, *reponses):
        from pepit.gui.coque import PanneauAssistant
        p = PanneauAssistant()

        def fin():
            p.arreter()
            p.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.addCleanup(fin)
        p.brancher(self.claude(*reponses), lambda: Contexte(page="cartes"))
        return p

    def poser(self, p, question):
        p.question.setText(question)
        p._envoyer()

    def test_appliquer(self):
        neuf = PROFIL.replace("3: sim", "4: sim")
        p = self.panneau([texte("Je déplace."), self.ecriture(neuf)], [texte("C'est `fait`.")])
        self.poser(p, "Passe les phares sur l'entrée 4")
        self.assertEqual(p.envoyer.text(), "Arrêter")
        self.assertTrue(attendre(lambda: p._attend is not None))
        self.assertEqual(self.fichier.read_text(), PROFIL)          # rien sans « Appliquer »
        time.sleep(0.05)
        self.assertEqual(len(self.service.recues), 1)
        p._attend.appliquer.click()
        self.assertEqual(self.fichier.read_text(), neuf)
        copies = list((self.dossier / "config" / "sauvegardes" / "avant-ia").rglob("*.yaml"))
        self.assertEqual([c.read_text() for c in copies], [PROFIL])
        self.assertTrue(attendre(lambda: not p._occupe))
        rendu = self.service.recues[1]["messages"][-1]["content"][0]
        self.assertFalse(rendu["is_error"])
        self.assertIn("est écrit", rendu["content"])
        self.assertIn("<code>fait</code>", p.elements()[-1].label.text())
        self.assertIn("0,03 $", p.compte.text())
        self.assertEqual(p.envoyer.text(), "Envoyer")

    def test_refuser(self):
        p = self.panneau([self.ecriture(PROFIL + "# x\n")], [texte("Que changer ?")])
        self.poser(p, "?")
        self.assertTrue(attendre(lambda: p._attend is not None))
        p._attend.refuser.click()
        self.assertTrue(attendre(lambda: not p._occupe))
        self.assertIn("a refusé", self.service.recues[1]["messages"][-1]["content"][0]["content"])
        self.assertEqual(self.fichier.read_text(), PROFIL)

    def test_remarque_au_lieu_d_appliquer(self):
        p = self.panneau([self.ecriture(PROFIL + "# x\n")], [texte("D'accord.")])
        self.poser(p, "?")
        self.assertTrue(attendre(lambda: p._attend is not None))
        carte = p._attend
        self.poser(p, "Non, sur l'entrée 5")
        self.assertTrue(carte.appliquer.isHidden())
        self.assertTrue(attendre(lambda: not p._occupe))
        self.assertIn("Non, sur l'entrée 5",
                      self.service.recues[1]["messages"][-1]["content"][0]["content"])
        self.assertEqual(self.fichier.read_text(), PROFIL)

    def test_faute_jamais_montree(self):
        p = self.panneau([self.ecriture(PROFIL.replace("poussoir", "pousoir"))],
                         [texte("Je corrige.")])
        self.poser(p, "?")
        self.assertTrue(attendre(lambda: not p._occupe))
        from pepit.gui.coque import CarteProposition
        self.assertEqual([w for w in p.elements() if isinstance(w, CarteProposition)], [])
        self.assertTrue(self.service.recues[1]["messages"][-1]["content"][0]["is_error"])

    def test_arreter_avec_une_proposition(self):
        p = self.panneau([self.ecriture(PROFIL + "# x\n")], [texte("Autre chose.")])
        self.poser(p, "?")
        self.assertTrue(attendre(lambda: p._attend is not None))
        carte = p._attend
        p.envoyer.click()
        self.assertEqual(carte.proposition.etat, assistant.REFUSEE)
        self.assertTrue(carte.appliquer.isHidden())
        self.assertFalse(p._occupe)
        # la demande d'outil sans réponse n'est pas dans la suite
        self.poser(p, "Bonjour")
        self.assertTrue(attendre(lambda: not p._occupe))
        self.assertEqual([m["role"] for m in self.service.recues[1]["messages"]],
                         ["user", "user"])

    def test_arreter_une_reponse_lente(self):
        barriere = threading.Event()
        self.addCleanup(barriere.set)

        def lente(_recue):
            barriere.wait(10)
            return [texte("Trop tard.")]
        p = self.panneau(lente)
        self.poser(p, "?")
        self.assertTrue(attendre(lambda: self.service.recues))
        p.envoyer.click()
        n = len(p.elements())
        barriere.set()
        attendre(lambda: False, 0.3)
        self.assertEqual(len(p.elements()), n)

    def test_nouvelle_conversation(self):
        p = self.panneau([texte("Un.")])
        self.poser(p, "?")
        self.assertTrue(attendre(lambda: not p._occupe))
        p.compte.linkActivated.emit("neuf")
        self.assertEqual(len(p.elements()), 1)                      # l'accueil
        self.assertNotIn("≈", p.compte.text())
        self.assertEqual(p.fournisseur.historique, [])


class TestReglages(AvecService):
    def ia(self):
        from pepit.app.ia import Ia
        self.claude()
        r = QSettings(str(self.dossier / "app.conf"), QSettings.IniFormat)
        r.setValue("assistant/adresse", self.service.adresse)
        return Ia(r)

    def test_la_cle_reste_privee(self):
        ia = self.ia()
        self.assertIsNone(ia.fournisseur())
        ia.garder(CLE, "claude-sonnet-5-6")
        self.assertEqual(stat.S_IMODE(os.stat(ia.cle.chemin).st_mode), 0o600)
        ia.reglages.sync()
        self.assertNotIn(CLE, (self.dossier / "app.conf").read_text())
        self.assertEqual(ia.fournisseur().modele, "claude-sonnet-5-6")
        ia.cle.oublier()
        ia.cle.oublier()
        self.assertIsNone(ia.fournisseur())

    def test_fenetre(self):
        from pepit.gui.ia_dialog import IaDialog
        ia = self.ia()
        d = IaDialog(ia)
        self.addCleanup(d.deleteLater)
        d.show()
        d.enregistrer.click()
        self.assertIn("Collez", d.etat.text())
        d.cle.setText("sk-ant-mauvaise-0123456789abc")
        d.enregistrer.click()
        self.assertTrue(attendre(d.enregistrer.isEnabled))
        self.assertIn("refuse cette clé", d.etat.text())
        self.assertEqual(ia.cle.lire(), "")
        d.cle.setText(CLE)
        d.enregistrer.click()
        self.assertTrue(attendre(lambda: not d.isVisible()))
        self.assertEqual((d.result(), ia.cle.lire()), (1, CLE))
        self.assertEqual(self.service.recues, [])                   # vérifier ne coûte rien


class TestDemarrage(AvecService):
    """L'application entière, comme app/main.main la crée."""

    def demarrer(self, cle):
        from pepit import journal
        from pepit.app import main
        from tests.test_largeurs import PROFIL, sans_materiel
        from tests.test_page_peripheriques import Veilleur
        from tests.test_page_simulateur import Concentrateur

        class VeilleurArrete(Veilleur):
            def start(self):
                pass

            stop = start

        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(self.dossier))
        if cle:
            main.Ia(main.settings()).cle.garder(cle)
        pile = sans_materiel()
        self.addCleanup(pile.close)
        pile.enter_context(mock.patch.object(main, "DeviceHub", Concentrateur))
        pile.enter_context(mock.patch.object(main, "UsbWatcher",
                                             lambda: VeilleurArrete(str(self.dossier))))
        pile.enter_context(mock.patch.object(main.QSystemTrayIcon, "isSystemTrayAvailable",
                                             lambda: False))
        pile.enter_context(mock.patch.object(journal, "_avertis", []))
        p = main.Pepit(APP, PROFIL)

        def fin():
            for t in (p._yaml_timer, p._yaml_settle):
                t.stop()
            p.window.coque.panneau.arreter()
            for page in p.pages.values():
                page.close()
            p.window.removeEventFilter(p._hide_filter)
            p.window.close()
            p.window.deleteLater()
            p.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.addCleanup(fin)
        return p

    def test_avec_une_cle(self):
        p = self.demarrer(CLE)
        panneau = p.window.coque.panneau
        self.assertIsInstance(panneau.fournisseur, claude.Claude)
        self.assertEqual(len(panneau.elements()), 1)
        self.assertEqual(panneau._contexte().page, "simulateur")

    def test_sans_cle(self):
        self.assertIsNone(self.demarrer("").window.coque.panneau.fournisseur)


if __name__ == "__main__":
    unittest.main()
