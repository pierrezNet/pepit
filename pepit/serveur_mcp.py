"""Serveur MCP de Pepit : ses outils (logic/outils.py) offerts à une IA.

MCP (Model Context Protocol) est le protocole par lequel une IA se sert d'un programme ;
rien à voir avec le MCP du cockpit (hw/mcp.py, le panneau du pilote automatique). L'IA lance
« pepit mcp » elle-même et lui parle par l'entrée et la sortie standard : un message
JSON-RPC par ligne. Aucun port n'est ouvert, rien ne sort de la machine par Pepit.

Deux façons de s'annoncer, selon l'âge du client :
- jusqu'à la version 2025-11-25 : « initialize », une fois ;
- depuis la 2026-07-28 : « server/discover », et la version dans le _meta de chaque demande.

La sortie standard ne porte que le protocole : tout le reste va sur la sortie d'erreur.
"""

import json
import logging
import queue
import sys
import threading

from . import __version__
from .langues import tr
from .logic.outils import OutilErreur

log = logging.getLogger(__name__)
MODERNES = ("2026-07-28",)
ANCIENNES = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
VERSION = "io.modelcontextprotocol/protocolVersion"
INFO = "io.modelcontextprotocol/serverInfo"
GARDER_MS = 3_600_000                # la liste des outils ne change pas pendant la séance
ILLISIBLE, INVALIDE, INCONNUE, PARAMETRES, INTERNE = -32700, -32600, -32601, -32602, -32603
VERSION_REFUSEE = -32022


class Refus(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.data = code, data


def consignes():
    return tr(
        "Pepit relie un cockpit physique (cartes USB, wifi, écrans) à X-Plane. Un profil est un"
        " dossier de fichiers YAML ; ses mots (commandes, entree, poussoir…) sont en français"
        " dans toutes les langues et ne se traduisent pas.\n"
        "Pour ajouter ou changer une commande : « etat », puis « cartes » ou « ecouter » pour"
        " trouver l'entrée, « chercher » pour la fonction du simulateur, « documentation » pour"
        " le type, « lire » le fichier, « verifier » votre texte, montrer le changement à"
        " l'utilisateur, et « ecrire » avec son accord.\n"
        "Gardez les commentaires et l'ordre du fichier, ne changez que le nécessaire. Ces outils"
        " n'agissent pas sur X-Plane.")


class Serveur:
    """`envoyer(dict)` : un message vers l'IA, appelé d'un fil ou de l'autre."""

    def __init__(self, outils, envoyer):
        self.outils, self._envoyer = outils, envoyer
        self._verrou = threading.Lock()
        self._file = queue.Queue()               # appels d'outils, un à la fois
        self._annulations = {}                   # id d'un appel en attente ou en cours → Event
        self._fil = threading.Thread(target=self._travailler, name="outils MCP", daemon=True)
        self._fil.start()

    def envoyer(self, message):
        with self._verrou:
            self._envoyer(message)

    # ------------------------------------------------------------ messages
    def ligne(self, texte):
        """Une ligne reçue."""
        try:
            m = json.loads(texte)
        except ValueError:
            return self._erreur(None, ILLISIBLE, "Parse error")
        for un in m if isinstance(m, list) and m else [m]:     # lots : version 2025-03-26
            self._message(un)

    def _message(self, m):
        if not isinstance(m, dict) or not isinstance(m.get("method"), str):
            if not (isinstance(m, dict) and ("result" in m or "error" in m)):
                self._erreur(None, INVALIDE, "Invalid Request")
            return
        methode, params = m["method"], m.get("params")
        params = params if isinstance(params, dict) else {}
        if "id" not in m:                        # notification : jamais de réponse
            if methode == "notifications/cancelled":
                fin = self._annulations.get(_cle(params.get("requestId")))
                if fin is not None:
                    fin.set()
            return
        qui = m["id"]
        try:
            moderne = self._moderne(params)
            if methode == "tools/call":
                return self._appel(qui, params, moderne)
            self.envoyer(_reponse(qui, self._repondre(methode, params, moderne)))
        except Refus as e:
            self._erreur(qui, e.code, str(e), e.data)

    @staticmethod
    def _moderne(params):
        """La demande suit-elle la version 2026-07-28 (sans séance) ?"""
        meta = params.get("_meta")
        voulue = meta.get(VERSION) if isinstance(meta, dict) else None
        if voulue is None or voulue in ANCIENNES:
            return False
        if voulue not in MODERNES:
            raise Refus(VERSION_REFUSEE, "Unsupported protocol version",
                        {"supported": [*MODERNES, *ANCIENNES], "requested": voulue})
        return True

    def _repondre(self, methode, params, moderne):
        info = {"name": "pepit", "title": "Pepit", "version": __version__}
        if methode == "initialize":
            voulue = params.get("protocolVersion")
            return {"protocolVersion": voulue if voulue in ANCIENNES else ANCIENNES[0],
                    "capabilities": {"tools": {}}, "serverInfo": info,
                    "instructions": consignes()}
        if methode == "server/discover":
            return {"resultType": "complete", "supportedVersions": [*MODERNES, *ANCIENNES],
                    "capabilities": {"tools": {}}, "instructions": consignes(),
                    "ttlMs": GARDER_MS, "cacheScope": "private", "_meta": {INFO: info}}
        if methode == "ping":
            return {}
        if methode == "tools/list":
            out = {"tools": [
                {"name": nom, "title": titre, "description": description, "inputSchema": schema,
                 "annotations": {"title": titre, "readOnlyHint": not ecrit,
                                 "destructiveHint": ecrit, "idempotentHint": not ecrit,
                                 "openWorldHint": False}}
                for nom, titre, description, schema, ecrit in self.outils.decrire()]}
            if moderne:
                out.update(resultType="complete", ttlMs=GARDER_MS, cacheScope="private")
            return out
        raise Refus(INCONNUE, f"Method not found: {methode}")

    def _erreur(self, qui, code, message, data=None):
        e = {"code": code, "message": message}
        if data is not None:
            e["data"] = data
        self.envoyer({"jsonrpc": "2.0", "id": qui, "error": e})

    # ------------------------------------------------------------ outils
    def _appel(self, qui, params, moderne):
        nom, arguments = params.get("name"), params.get("arguments")
        if not isinstance(nom, str) or not self.outils.connait(nom):
            raise Refus(PARAMETRES, f"Unknown tool: {nom}")
        if arguments is not None and not isinstance(arguments, dict):
            raise Refus(PARAMETRES, "arguments must be an object")
        fin = self._annulations[_cle(qui)] = threading.Event()
        self._file.put((qui, nom, arguments, moderne, fin))

    def _travailler(self):
        while (appel := self._file.get()) is not None:
            qui, nom, arguments, moderne, fin = appel
            if not fin.is_set():
                reponse = self._executer(qui, nom, arguments, moderne, fin)
                if not fin.is_set():             # annulé : plus personne n'attend
                    self.envoyer(reponse)
            self._annulations.pop(_cle(qui), None)

    def _executer(self, qui, nom, arguments, moderne, fin):
        try:
            texte, rate = self.outils.appeler(nom, arguments, fin.is_set), False
        except OutilErreur as e:
            texte, rate = str(e), True
        except Exception as e:
            log.exception("outil %s", nom)
            return {"jsonrpc": "2.0", "id": qui, "error": {
                "code": INTERNE, "message": f"{type(e).__name__}: {e}"}}
        return _reponse(qui, {"content": [{"type": "text", "text": texte}], "isError": rate,
                              **({"resultType": "complete"} if moderne else {})})

    def fermer(self, attente=5):
        """L'IA est partie : une écoute en cours s'arrête, une écriture se termine."""
        self._file.put(None)
        self._fil.join(attente)
        for fin in list(self._annulations.values()):
            fin.set()
        self._fil.join(attente)


def _cle(qui):
    return json.dumps(qui)                       # 1 et « 1 » sont deux demandes


def _reponse(qui, resultat):
    return {"jsonrpc": "2.0", "id": qui, "result": resultat}


def servir(outils, entree=None, sortie=None):
    """Répond jusqu'à la fermeture de l'entrée. Un print() égaré ne casse pas le protocole."""
    entree = entree or sys.stdin.buffer
    sortie = sortie or sys.stdout.buffer
    vraie, sys.stdout = sys.stdout, sys.stderr

    def envoyer(message):
        try:
            sortie.write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")
            sortie.flush()
        except (BrokenPipeError, ValueError):    # l'IA est partie
            pass

    serveur = Serveur(outils, envoyer)
    try:
        for brut in entree:
            ligne = brut.decode("utf-8", "replace").strip()
            if ligne:
                serveur.ligne(ligne)
    except KeyboardInterrupt:
        pass
    finally:
        serveur.fermer()
        sys.stdout = vraie
    return 0
