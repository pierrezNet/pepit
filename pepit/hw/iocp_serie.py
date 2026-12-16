"""IOCP par le câble USB : le protocole de SIOC (hw/iocp.py), sur le port série d'une carte
Arduino sans wifi (Nano, Uno, Mega…).

Mêmes lignes de texte qu'en réseau, à 115200 bauds par défaut :
- la carte annonce les variables qu'elle veut recevoir : « Arn.Inicio:1:2: » ;
- Pepit lui envoie leurs valeurs (entiers), à l'annonce puis à chaque changement :
  « Arn.Resp:1=118000:2=127715: » ;
- la carte envoie ses entrées : « Arn.Resp:11=1: » (un cran d'encodeur, un appui…) ;
- « Arn.Vivo: » de temps en temps, dans les deux sens (la carte peut l'ignorer).

Ouvrir le port redémarre l'Arduino (ligne DTR) : rien n'est envoyé tant qu'elle ne s'est pas
annoncée. Les entrées sont rendues dans l'ordre d'arrivée (un appui et son relâché, reçus
dans le même instant, restent deux événements).
"""

import os
import select
import threading
import time

from ..langues import tr
from .iocp import VIVO_EVERY, VIVO_LINE, parse_line, resp_line
from .serial_link import ouvrir_port

LIGNE_MAX = 512          # octets : au-delà, la ligne reçue est jetée (carte qui déraille)


class IocpSerie:
    """Liaison IOCP sur un port série, dans son propre fil. Même usage que le serveur
    réseau : `set_values` (moteur), `poll_inputs` (entrées reçues), `wanted`."""

    def __init__(self, path, vitesse=115200):
        self.path, self.vitesse = path, vitesse
        self.values = {}
        self.wanted = set()          # variables annoncées par « Inicio »
        self.ready = False           # la carte s'est annoncée
        self.restarted = False       # elle s'est (ré)annoncée : à signaler au moteur
        self.error = None
        self._sent = {}
        self._inputs = []            # [(variable, valeur)] dans l'ordre d'arrivée
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._fd = None

    def start(self):
        self._fd = ouvrir_port(self.path, self.vitesse)
        self._thread = threading.Thread(target=self._run, name=f"IOCP {self.path}", daemon=True)
        self._thread.start()
        return self

    @property
    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def renvoyer(self):
        """Toutes les valeurs repartent vers la carte (page Cartes, essai)."""
        with self._lock:
            self._sent = {}

    def set_values(self, values):
        with self._lock:
            self.values.update(values)

    def poll_inputs(self):
        """[(variable, valeur)] reçues depuis le dernier appel, dans l'ordre."""
        with self._lock:
            out, self._inputs = self._inputs, []
        return out

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    # ------------------------------------------------------------ fil de la liaison
    def _ecrire(self, text):
        data = text.encode("ascii")
        while data and not self._stop.is_set():
            _, w, _ = select.select([], [self._fd], [], 0.5)
            if w:
                data = data[os.write(self._fd, data):]

    def _ligne(self, raw):
        msg = parse_line(raw.decode("ascii", "replace"))
        if msg is None:
            return
        kind, payload = msg
        if kind == "Inicio":
            with self._lock:
                self.wanted = set(payload)
                self.ready = self.restarted = True
            self._sent = {}                              # tout renvoyer
        elif kind == "Resp":
            with self._lock:
                self._inputs += list(payload.items())

    def _run(self):
        buf = b""
        last_vivo = time.monotonic()
        try:
            while not self._stop.is_set():
                r, _, _ = select.select([self._fd], [], [], 0.02)
                if r:
                    data = os.read(self._fd, 512)
                    if not data:
                        raise OSError(tr("carte débranchée"))
                    buf += data
                    while b"\n" in buf:
                        raw, buf = buf.split(b"\n", 1)
                        self._ligne(raw.rstrip(b"\r"))
                    if len(buf) > LIGNE_MAX:
                        buf = b""
                if not self.ready:
                    continue
                with self._lock:
                    changed = {v: x for v, x in self.values.items()
                               if v in self.wanted and self._sent.get(v) != int(round(x))}
                if changed:
                    self._sent.update({v: int(round(x)) for v, x in changed.items()})
                    self._ecrire(resp_line(changed))
                now = time.monotonic()
                if now - last_vivo >= VIVO_EVERY:
                    last_vivo = now
                    self._ecrire(VIVO_LINE)
        except OSError as e:
            self.error = str(e) or tr("erreur du port série")
