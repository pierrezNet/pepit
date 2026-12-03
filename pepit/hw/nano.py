"""Arduino Nano avec le programme générique Pepit (arduino/pepit_nano/) : la carte ne
connaît pas son montage ; le câblage se règle dans Pepit (page Cartes, assistant).

Protocole, lignes de texte sur le port série (115200 bauds) :
- carte → Pepit : « PEPIT NANO 1 entrees=2-12,14-19 ecran=i2c:27 » au démarrage (et sur
  « ? ») ; « E 0000C » : état des entrées à chaque changement et chaque seconde, bit n =
  broche n actionnée (à la masse) ;
- Pepit → carte : « ? » (se présenter) ; « T0 texte » : ligne 0 ou 1 de l'écran.

Détection : ouvrir un port série redémarre l'Arduino, et ce n'est peut-être pas un Nano
Pepit (le radar, un autre montage). Le sondeur n'essaie donc que les puces USB des
Arduino, une fois par branchement, sans gêner un port déjà ouvert par Pepit (ouverture
exclusive) ; il écoute la présentation, n'écrit « ? » que si rien n'est venu.
"""

import errno
import os
import re
import select
import threading
import time

from .serial_link import ouvrir_port

VITESSE = 115200
ENTREES = 20                 # entrées numérotées comme les broches : D2 = 2 … A5 = 19
ATTENTE_ACCUEIL = 3.0        # s : démarrage de l'Arduino après l'ouverture du port
# puces USB des Arduino (et de leurs clones) : CH340, CH9102, FTDI, Arduino d'origine
PUCES = {"1a86:7523", "1a86:55d4", "0403:6001", "2341:0043", "2341:0001", "2341:0010",
         "2341:0042", "2a03:0043"}
LIGNE_MAX = 256

# caractères de l'écran (HD44780, jeu A00) : flèches et degré de la ROM ; « ↔ » : caractère
# personnalisé 0 défini par le programme de la carte
CARACTERES = {"→": 0x7E, "←": 0x7F, "°": 0xDF, "↔": 0x00}


def lire_accueil(ligne):
    """« PEPIT NANO 1 entrees=2-12,14-19 ecran=i2c:27 » → {version, entrees, ecran} ; None
    si ce n'est pas la présentation d'un Nano Pepit."""
    m = re.match(r"PEPIT NANO (\S+)(.*)$", ligne.strip())
    if not m:
        return None
    champs = dict(re.findall(r"(\w+)=(\S+)", m.group(2)))
    entrees = []
    for plage in champs.get("entrees", "").split(","):
        if not plage:
            continue
        debut, _, fin = plage.partition("-")
        try:
            entrees += list(range(int(debut), int(fin or debut) + 1))
        except ValueError:
            pass
    return {"version": m.group(1), "entrees": entrees, "ecran": champs.get("ecran", "aucun")}


def lire_etat(ligne, n=ENTREES):
    """« E 0000C » → [0, 0, 1, 1, 0, …] (n valeurs, 1 = actionnée) ; None si illisible."""
    ligne = ligne.strip()
    if not ligne.startswith("E "):
        return None
    try:
        masque = int(ligne[2:], 16)
    except ValueError:
        return None
    return [(masque >> i) & 1 for i in range(n)]


def trame_ligne(n, texte, largeur=16):
    """Ligne n de l'écran → b"T0 …\\n" : texte complété ou coupé à la largeur, caractères
    de l'écran (flèches, degré), « ? » pour ce qu'il n'a pas."""
    octets = bytearray()
    for c in texte[:largeur].ljust(largeur):
        if c in CARACTERES:
            octets.append(CARACTERES[c])
        elif 32 <= ord(c) < 127:
            octets.append(ord(c))
        else:
            octets.append(ord("?"))
    return b"T%d " % n + bytes(octets) + b"\n"


class NanoPort:
    """Le port série d'un Nano Pepit, pour une carte ouverte (hw/device.py) : lignes lues,
    trames écrites."""

    def __init__(self, path, vitesse=VITESSE):
        self.path = path
        self.fd = ouvrir_port(path, vitesse)          # exclusif : le sondeur ne s'y glisse pas
        self._buf = b""

    def lignes(self, timeout=0.02):
        """Lignes reçues (texte), [] si rien. Lève OSError si la carte est débranchée."""
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return []
        data = os.read(self.fd, 512)
        if not data:
            raise OSError("carte débranchée")
        self._buf += data
        out = []
        while b"\n" in self._buf:
            raw, self._buf = self._buf.split(b"\n", 1)
            out.append(raw.rstrip(b"\r").decode("ascii", "replace"))
        if len(self._buf) > LIGNE_MAX:
            self._buf = b""
        return out

    def write(self, data):
        data = bytes(data)
        while data:
            _, w, _ = select.select([], [self.fd], [], 0.5)
            if not w:
                raise OSError("la carte ne lit plus")
            data = data[os.write(self.fd, data):]
        return True

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def sonder(path, attente=ATTENTE_ACCUEIL, vitesse=VITESSE):
    """Ouvre le port, écoute la présentation ; demande « ? » à mi-temps si rien n'est venu
    (carte qui ne redémarre pas à l'ouverture). Rend la présentation lue, ou None.
    Lève OSError si le port ne s'ouvre pas (occupé : EBUSY, interdit : EACCES)."""
    port = NanoPort(path, vitesse)
    try:
        debut, demande = time.monotonic(), False
        while time.monotonic() - debut < attente:
            for ligne in port.lignes(0.05):
                accueil = lire_accueil(ligne)
                if accueil is not None:
                    return accueil
            if not demande and time.monotonic() - debut > attente / 2:
                demande = True
                port.write(b"?\n")
        return None
    finally:
        port.close()


class Sondeur:
    """Nano Pepit branchés : chaque port série d'une puce d'Arduino est sondé une fois par
    branchement, dans un fil (le sondage prend quelques secondes). `trouves()` rend ceux
    qui ont répondu ; `sur_nouveau` est appelé (depuis le fil) quand un Nano apparaît."""

    def __init__(self, lister=None, sonde=sonder):
        if lister is None:
            from . import usb
            lister = usb.scan
        self._lister, self._sonde = lister, sonde
        self.sur_nouveau = None
        self._oui = {}            # clé → (UsbDevice, nœud, présentation)
        self._non = set()         # clés sondées sans réponse, ou occupées par autre chose
        self._en_cours = set()
        self._lock = threading.Lock()

    @staticmethod
    def _cle(d, noeud):
        return (d.vid_pid, d.port, d.serial, noeud)

    def trouves(self):
        """[(UsbDevice, nœud /dev/tty…, présentation)] des Nano Pepit branchés ; lance le
        sondage des ports pas encore essayés."""
        presents = {}
        for d in self._lister():
            if d.vid_pid in PUCES:
                for n in d.nodes:
                    if n.kind == "serie":
                        presents[self._cle(d, n.path)] = (d, n.path)
        with self._lock:
            for cle in list(self._oui):            # débranchés : oubliés (resondés au retour)
                if cle not in presents:
                    del self._oui[cle]
            self._non &= set(presents)
            a_sonder = [c for c in presents
                        if c not in self._oui and c not in self._non and c not in self._en_cours]
            self._en_cours.update(a_sonder)
            out = list(self._oui.values())
        for cle in a_sonder:
            d, noeud = presents[cle]
            threading.Thread(target=self._essayer, args=(cle, d, noeud), daemon=True,
                             name=f"sondage {noeud}").start()
        return out

    def attendre(self, delai):
        """Attend la fin des sondages en cours (au plus `delai` s)."""
        fin = time.monotonic() + delai
        while time.monotonic() < fin:
            with self._lock:
                if not self._en_cours:
                    return
            time.sleep(0.05)

    def oublier(self, noeud):
        """Ce port est à resonder (carte reprogrammée, accès autorisé…)."""
        with self._lock:
            self._non = {c for c in self._non if c[3] != noeud}
            self._oui = {c: v for c, v in self._oui.items() if c[3] != noeud}

    def _essayer(self, cle, d, noeud):
        try:
            accueil = self._sonde(noeud)
        except OSError as e:
            accueil = None
            if e.errno in (errno.EACCES, errno.EPERM):  # accès refusé : réessayé plus tard
                with self._lock:
                    self._en_cours.discard(cle)
                return
        with self._lock:
            self._en_cours.discard(cle)
            if accueil is None:
                self._non.add(cle)                     # pas un Nano Pepit, ou port occupé
                return
            self._oui[cle] = (d, noeud, accueil)
        if self.sur_nouveau is not None:
            self.sur_nouveau()


SONDEUR = None


def sondeur():
    """Le sondeur commun (créé au premier appel)."""
    global SONDEUR
    if SONDEUR is None:
        SONDEUR = Sondeur()
    return SONDEUR
