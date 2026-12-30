"""Une seule instance de Pepit.

Le premier lanceur devient l'instance et ouvre un canal local (QLocalServer), réservé au
compte de l'utilisateur. Les lanceurs suivants s'y connectent, transmettent la page à
afficher (« afficher<TAB>cartes ») et se terminent : lancer pepit-cartes puis
pepit-peripheriques ajoute la page Périphériques au Pepit déjà ouvert.

Le serveur MCP (pepit/serveur_mcp.py) passe par le même canal pour poser une question
(« demande<TAB>{json} ») ; il garde la connexion ouverte jusqu'à la réponse, sur une ligne.
"""

import json
import os
import time

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

SEP = "\t"
DEMANDE = "demande" + SEP


class SansReponse(OSError):
    """Pepit est ouvert, mais n'a pas répondu (version plus ancienne, ou figé)."""


def server_name():
    return f"pepit-{os.getuid()}"


def encode(*fields):
    return SEP.join(str(f) for f in fields)


def decode(line):
    return [f for f in line.strip().split(SEP) if f != ""]


def send(message, name=None, timeout=500):
    """Transmet `message` à l'instance déjà ouverte ; False s'il n'y en a pas."""
    sock = QLocalSocket()
    sock.connectToServer(name or server_name())
    if not sock.waitForConnected(timeout):
        return False
    sock.write((message + "\n").encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(timeout)
    sock.disconnectFromServer()
    return True


def demander(demande, attente=5.0, annule=lambda: False, name=None):
    """Pose une question à l'instance ouverte (app/service.py) et attend sa réponse. None si
    Pepit n'est pas ouvert ou si `annule()` ; SansReponse s'il se tait."""
    sock = QLocalSocket()
    sock.connectToServer(name or server_name())
    if not sock.waitForConnected(500):
        return None
    try:
        sock.write((DEMANDE + json.dumps(demande) + "\n").encode("utf-8"))
        sock.waitForBytesWritten(500)
        fin = time.monotonic() + attente
        while not sock.canReadLine():
            if annule():
                return None
            if time.monotonic() > fin or sock.state() != QLocalSocket.ConnectedState:
                raise SansReponse
            sock.waitForReadyRead(1)             # court : il bloque les autres fils Python
            time.sleep(0.02)
        return json.loads(bytes(sock.readLine()).decode("utf-8"))
    finally:
        sock.abort()


def au_pepit_ouvert(demande, attente, annule=lambda: False):
    """demander(), pour les outils d'une IA (logic/outils.Outils)."""
    from ..langues import tr
    from ..logic.outils import OutilErreur
    try:
        return demander(demande, attente, annule)
    except SansReponse:
        raise OutilErreur(tr(
            "Pepit est ouvert mais ne répond pas. S'il vient d'être mis à jour, quittez-le"
            " et relancez-le.")) from None


class Instance(QObject):
    """Le canal de l'instance : `message` est émis pour chaque ligne reçue d'un lanceur,
    `demande` pour chaque question."""

    message = Signal(str)
    demande = Signal(int, str)           # (n° du demandeur, json) : voir repondre()
    parti = Signal(int)                  # ce demandeur a fermé la connexion

    def __init__(self, name=None, parent=None):
        super().__init__(parent)
        self.name = name or server_name()
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)   # ce compte seulement
        self.server.newConnection.connect(self._accept)
        self._demandeurs = {}                    # n° → connexion qui attend une réponse
        self._numero = 0

    def listen(self):
        if self.server.listen(self.name):
            return True
        # canal laissé par un Pepit arrêté brutalement : personne ne répond, on le reprend
        QLocalServer.removeServer(self.name)
        return self.server.listen(self.name)

    def close(self):
        self.server.close()

    def _accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            # pas de lambda qui garde le socket : détruit avec le serveur, Python le
            # détruirait une seconde fois en libérant la lambda (plantage, vu en test)
            sock.readyRead.connect(self._lire)
            sock.disconnected.connect(self._deconnecte)
            self._read(sock)                     # ce qui est déjà arrivé

    def _deconnecte(self):
        sock = self.sender()
        if sock is None:
            return
        for qui, s in list(self._demandeurs.items()):
            if s is sock:
                del self._demandeurs[qui]
                self.parti.emit(qui)
        sock.deleteLater()

    def repondre(self, qui, texte):
        """La réponse à une demande ; sans effet si le demandeur est parti."""
        sock = self._demandeurs.get(qui)
        if sock is not None:
            sock.write((texte + "\n").encode("utf-8"))
            sock.flush()

    def _lire(self):
        sock = self.sender()
        if sock is not None:
            self._read(sock)

    def _read(self, sock):
        while sock.canReadLine():
            line = bytes(sock.readLine()).decode("utf-8", "replace").strip()
            if line.startswith(DEMANDE):
                self._numero += 1
                self._demandeurs[self._numero] = sock
                self.demande.emit(self._numero, line[len(DEMANDE):])
            elif line:
                self.message.emit(line)
