"""Radar météo d'X-Plane 12 : les précipitations autour de l'avion, par UDP (paquet RADR).

On demande à X-Plane un nombre de points par image (« RADR », un octet nul, le nombre en
texte terminé par un nul) ; il balaie alors une grille d'environ 1 NM de maille sur
±3° de longitude et ±2° de latitude autour de l'avion, et renvoie à l'adresse d'où vient
la demande des paquets de points : « RADR », un octet, puis des points de 24 octets
(6 flottants : longitude, latitude, base et sommet des nuages en m, part de nuages, part
de précipitations de 0 à 1). Relevé sur X-Plane 12, le 2026-12-01 : 100 points par
paquet pour 100 demandés, balayage complet en ~8 s à ce rythme.

Une demande à 0 arrête l'envoi. Lecture seule : rien ne change dans le simulateur.
"""

import math
import socket
import struct
import time

POINT = struct.Struct("<6f")
RENOUVELER = 30.0          # s : la demande est renouvelée (X-Plane redémarré entre-temps)


def demande(points):
    return struct.pack("<4sx10s", b"RADR", str(int(points)).encode())


def lire_paquet(data):
    """Paquet RADR → [(longitude, latitude, précipitations, base, sommet)] ; base et sommet
    des nuages en m (sans nuage, X-Plane donne base 15 000 et sommet -1 000)."""
    if data[:4] != b"RADR":
        return []
    out = []
    for k in range((len(data) - 5) // POINT.size):
        lon, lat, base, sommet, _nuages, precip = POINT.unpack_from(data, 5 + POINT.size * k)
        out.append((lon, lat, precip, base, sommet))
    return out


def cle(lat, lon):
    """Maille d'environ 1 NM : minute de latitude, minute de longitude × cos(latitude)."""
    ilat = round(lat * 60)
    return ilat, round(lon * 60 * math.cos(math.radians(ilat / 60)))


class XPlaneRadar:
    def __init__(self, host="127.0.0.1", port=49000, points=400):
        self.addr, self.points = (host, port), points
        self.grille = {}           # maille → (précipitations 0 à 1, base, sommet en m)
        self.recus = 0             # points reçus depuis le début
        self._sock = None
        self._demande = -1e9
        self.demande_envoyee = False   # le flux a été demandé (l'arrêt n'est envoyé qu'alors)
        self.active = True             # faux : flux arrêté (radar OFF, STBY, TEST)

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("0.0.0.0", 0))
        self._sock.setblocking(False)
        return self

    def poll(self, now=None):
        """Lit les paquets arrivés (sans attendre) ; renouvelle la demande au besoin."""
        if self._sock is None:
            return 0
        now = time.monotonic() if now is None else now
        if self.demande_envoyee and not (self.active and self.points > 0):
            try:
                self._sock.sendto(demande(0), self.addr)       # plus besoin : arrêt
            except OSError:
                pass
            self.demande_envoyee, self._demande = False, -1e9
        elif self.points > 0 and self.active and now - self._demande > RENOUVELER:
            try:
                self._sock.sendto(demande(self.points), self.addr)
                self.demande_envoyee = True
            except OSError:
                pass
            self._demande = now
        n = 0
        while True:
            try:
                data, _ = self._sock.recvfrom(65536)
            except (BlockingIOError, OSError):
                break
            for lon, lat, precip, base, sommet in lire_paquet(data):
                self.grille[cle(lat, lon)] = (precip, base, sommet)
                n += 1
        self.recus += n
        return n

    def precipitations(self, lat, lon):
        return self.grille.get(cle(lat, lon), (0.0,))[0]

    def echo(self, lat, lon):
        """(précipitations, base, sommet) au point, ou None s'il n'a pas encore été balayé."""
        return self.grille.get(cle(lat, lon))

    def close(self):
        if self._sock is not None:
            if self.demande_envoyee:
                try:
                    self._sock.sendto(demande(0), self.addr)   # arrêt de l'envoi
                except OSError:
                    pass
            self._sock.close()
            self._sock = None
