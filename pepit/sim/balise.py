"""Trouver X-Plane sur le réseau par sa balise (« BECN »), sans rien régler.

Chaque X-Plane lancé annonce sa présence environ une fois par seconde sur le groupe
multicast 239.255.1.1, port 49707 (doc d'X-Plane, « Exchanging Data with X-Plane »,
chapitre « Discover X-Plane by a beacon »). L'annonce arrive aussi sur la machine qui fait
tourner X-Plane : la même écoute sert donc en local et pour un X-Plane sur un autre PC
(Pepit sur une Raspberry Pi, X-Plane sous Windows).

Trame : « BECN\\0 », puis la structure, sans bourrage, en petit-boutiste :
    uchar  version majeure de la balise (1)    uchar  version mineure (2 depuis X-Plane 11.50)
    int    application (1 X-Plane, 2 PlaneMaker) int    version d'X-Plane (104103 = 10.41r3)
    uint   rôle (1 maître, 2 visuel externe, 3 IOS) ushort port UDP d'X-Plane (49000)
    char[] nom de la machine, terminé par un zéro  ushort port RakNet (version mineure ≥ 2)

Vérifié le 2026-12-09 avec X-Plane 12.4.4 (Linux) : annonce lue sur la machine même,
version 124419, rôle 1, port 49000, nom de la machine.

Écoute seule : rien n'est jamais envoyé à X-Plane par ce module.
"""

import socket
import struct
import time
from dataclasses import dataclass

from .. import langues
from ..langues import N_, tr

GROUPE = "239.255.1.1"
PORT = 49707
OUBLI = 5.0              # s sans annonce → cet X-Plane est considéré parti
_ENTETE = struct.Struct("<BBiiIH")
ROLES = {1: N_("maître"), 2: N_("visuel externe"), 3: N_("poste instructeur")}


@dataclass
class Annonce:
    adresse: str         # adresse IP d'où vient l'annonce
    port: int            # port UDP d'X-Plane (49000 sauf réglage contraire)
    version: int         # 121400…
    role: int            # 1 maître
    nom: str             # nom de la machine
    vu: float = 0.0      # time.monotonic() de la dernière annonce

    @property
    def maitre(self):
        return self.role == 1

    @property
    def version_texte(self):
        """« 12 » pour 121400 : la version majeure, la seule dont le format soit sûr."""
        return str(self.version // 10000) if self.version >= 10000 else str(self.version)

    def __str__(self):
        if self.maitre:
            role = ""
        elif self.role in ROLES:
            role = ", " + langues.tr(ROLES[self.role])
        else:
            role = ", " + tr("rôle {n}").format(n=self.role)
        return tr("X-Plane {version} sur « {machine} » ({adresse}{role})").format(
            version=self.version_texte, machine=self.nom, adresse=self.adresse, role=role)


def lire(data, adresse, vu=0.0):
    """Trame reçue → Annonce, ou None si ce n'est pas une balise d'X-Plane comprise."""
    if not data.startswith(b"BECN\x00") or len(data) < 5 + _ENTETE.size:
        return None
    majeure, _mineure, appli, version, role, port = _ENTETE.unpack_from(data, 5)
    if majeure != 1 or appli != 1:          # autre format, ou PlaneMaker
        return None
    nom = data[5 + _ENTETE.size:].split(b"\x00", 1)[0].decode("utf-8", "replace").strip()
    return Annonce(adresse, port, version, role, nom or adresse, vu)


class Balise:
    """Écoute les balises. poll() ne bloque jamais ; appelée toutes les secondes ou deux."""

    def __init__(self, groupe=GROUPE, port=PORT):
        self.groupe, self.port = groupe, port
        self.sock = None
        self.erreur = ""                  # pourquoi l'écoute est impossible (pas de réseau…)
        self.annonces = {}                # (adresse, port) → Annonce

    def _ouvrir(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        try:
            # plusieurs programmes de la machine peuvent écouter la balise (doc d'X-Plane)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            sock.bind(("", self.port))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                            socket.inet_aton(self.groupe) + socket.inet_aton("0.0.0.0"))
            sock.setblocking(False)
        except OSError:
            sock.close()
            raise
        return sock

    def poll(self, now=None):
        """Lit les annonces en attente ; rend les X-Plane entendus depuis moins de OUBLI s."""
        now = time.monotonic() if now is None else now
        if self.sock is None:
            try:
                self.sock = self._ouvrir()
                self.erreur = ""
            except OSError as e:          # pas de réseau, ou port refusé : on réessaiera
                self.erreur = str(e)
                return self.vivantes(now)
        while True:
            try:
                data, (adresse, _port) = self.sock.recvfrom(2048)
            except (BlockingIOError, InterruptedError):
                break
            except OSError as e:          # interface perdue : rouvrir au prochain tour
                self.erreur = str(e)
                self.close()
                break
            a = lire(data, adresse, now)
            if a is not None:
                self.annonces[(a.adresse, a.port)] = a
        return self.vivantes(now)

    def vivantes(self, now=None):
        now = time.monotonic() if now is None else now
        self.annonces = {k: a for k, a in self.annonces.items() if now - a.vu < OUBLI}
        return sorted(self.annonces.values(), key=lambda a: (a.adresse, a.port))

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None
