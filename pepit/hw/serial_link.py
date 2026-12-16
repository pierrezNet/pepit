"""Carte série (Arduino) reliée par le câble USB : port série brut, sans dépendance.

Les trames partent une à une, dans un fil : chacune attend l'accusé de réception (ACK)
de la carte avant la suivante, car un Arduino Mega n'a que 64 octets de tampon série et
ne lit plus rien pendant qu'il dessine. Ouvrir le port redémarre l'Arduino (ligne DTR) :
on attend qu'il se présente (« PEPIT … » sur une ligne) avant d'envoyer quoi que ce soit.
"""

import fcntl
import os
import queue
import select
import termios
import threading
import time
import tty

from ..langues import tr

VITESSES = {9600: termios.B9600, 19200: termios.B19200, 38400: termios.B38400,
            57600: termios.B57600, 115200: termios.B115200}
ACK = 0x06
ATTENTE_ACCUEIL = 10.0       # s : démarrage de l'Arduino après l'ouverture du port
ATTENTE_ACK = 2.0            # s : au-delà, la trame est perdue, on passe à la suivante


def ouvrir_port(path, vitesse):
    """Ouvre un port série en mode brut (8 bits, sans contrôle de flux) et en exclusivité
    (TIOCEXCL : une autre ouverture échoue, EBUSY, au lieu de lui voler ses octets) ; rend
    le descripteur. Ouvrir le port redémarre un Arduino (ligne DTR)."""
    if vitesse not in VITESSES:
        raise ValueError(tr("vitesse {vitesse} : {vitesses}").format(vitesse=vitesse,
                                                                   vitesses=sorted(VITESSES)))
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        tty.setraw(fd)
        attrs = termios.tcgetattr(fd)
        attrs[4] = attrs[5] = VITESSES[vitesse]               # vitesses d'entrée et de sortie
        attrs[2] |= termios.CLOCAL | termios.CREAD
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        termios.tcflush(fd, termios.TCIOFLUSH)
        fcntl.ioctl(fd, termios.TIOCEXCL)
    except Exception:
        os.close(fd)
        raise
    return fd


class SerialLink:
    def __init__(self, path, vitesse=115200, accueil=b"PEPIT"):
        if vitesse not in VITESSES:
            raise ValueError(tr("vitesse {vitesse} : {vitesses}").format(
                vitesse=vitesse, vitesses=sorted(VITESSES)))
        self.path, self.vitesse, self.accueil = path, vitesse, accueil
        self.ready = False           # la carte s'est présentée
        self.banner = ""             # sa ligne de présentation
        self.error = None            # texte de l'erreur qui a arrêté la liaison
        self.restarted = False       # la carte s'est (re)présentée : tout lui renvoyer
        self.envoyees = self.perdues = 0
        self._fd = None
        self._queue = queue.Queue()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._fd = ouvrir_port(self.path, self.vitesse)
        self._thread = threading.Thread(target=self._run, name=f"série {self.path}", daemon=True)
        self._thread.start()
        return self

    def send(self, frame):
        self._queue.put(bytes(frame))

    def pending(self):
        return self._queue.qsize()

    @property
    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    # ------------------------------------------------------------ fil de la liaison
    def _lire(self, delai):
        r, _, _ = select.select([self._fd], [], [], delai)
        if not r:
            return b""
        try:
            data = os.read(self._fd, 256)
        except BlockingIOError:
            return b""
        if not data:
            raise OSError(tr("carte débranchée"))
        return data

    def _ecrire(self, data):
        while data:
            _, w, _ = select.select([], [self._fd], [], 1.0)
            if not w:
                raise OSError(tr("écriture bloquée"))
            n = os.write(self._fd, data)
            data = data[n:]

    def _attendre_accueil(self, tampon=b""):
        fin = time.monotonic() + ATTENTE_ACCUEIL
        while not self._stop.is_set() and time.monotonic() < fin:
            tampon += self._lire(0.1)
            if self.accueil in tampon and b"\n" in tampon[tampon.index(self.accueil):]:
                ligne = tampon[tampon.index(self.accueil):].split(b"\n", 1)[0]
                self.banner = ligne.decode("utf-8", "replace").strip()
                self.ready = self.restarted = True
                return True
        return False

    def _run(self):
        try:
            if not self._attendre_accueil():
                if not self._stop.is_set():
                    self.error = tr("la carte ne s'est pas présentée ({accueil} attendu)").format(
                        accueil=self.accueil.decode())
                return
            while not self._stop.is_set():
                try:
                    frame = self._queue.get(timeout=0.1)
                except queue.Empty:
                    data = self._lire(0)            # la carte a redémarré ?
                    if self.accueil in data:
                        self._attendre_accueil(data)
                    continue
                self._ecrire(frame)
                fin, recu = time.monotonic() + ATTENTE_ACK, b""
                while time.monotonic() < fin and not self._stop.is_set():
                    recu += self._lire(0.02)
                    if bytes([ACK]) in recu:
                        break
                if bytes([ACK]) in recu:
                    self.envoyees += 1
                else:
                    self.perdues += 1
                if self.accueil in recu:            # redémarrée pendant l'envoi
                    self._attendre_accueil(recu)
        except OSError as e:
            self.error = str(e)
            self.ready = False
