"""Petit écran sur une carte ESP32 au programme générique Pepit (arduino/pepit_ecran/),
en wifi : Pepit dessine et envoie l'image, la carte ne fait que l'afficher.

La carte cherche Pepit : elle diffuse « PEPIT-ECRAN? 8094 » sur le réseau local (UDP, au
port de la carte) ; Pepit répond « PEPIT-ECRAN! 8094 ». Elle se connecte alors à l'adresse qui
a répondu (TCP, même port, 8094 par défaut), ou à celle qu'on lui a donnée (reglage_ecran.py),
et se présente d'une ligne :

    PEPIT-ECRAN version=1 ecran=st7687s largeur=128 hauteur=128 rond=1

Pepit envoie ensuite des messages : un en-tête de 17 octets (petit-boutiste), puis les
données :

    « PEPI », type (1 octet), x, y, largeur, hauteur (2 octets chacun), taille (4 octets)

    type 1 : une zone de l'image, en RGB565 petit-boutiste, ligne par ligne
    type 2 : fin de l'image, sans données (x : son numéro) ; la carte montre l'image et
             répond « OK <numéro> »

Seules les zones changées partent. Une image n'est envoyée qu'après le « OK » de la
précédente : une carte lente saute des images, elle ne prend jamais de retard. Sans
changement, une image vide part toutes les 2 s : chacun sait que l'autre est là.

`image` garde les pixels de la dernière image donnée à la carte : c'est elle que montre la
page Simulateur.
"""

import logging
import socket
import struct
import threading
import time

from .page_web import adresse_locale

log = logging.getLogger(__name__)

DEFAULT_PORT = 8094           # 8086 : API web d'X-Plane, 8092 : IOCP, 8093 : tablette
VERSION = 1
DEFINITION = (240, 240)       # tant que la carte n'a pas dit la sienne
COTE_MAX = 1024               # px : au-delà, la présentation n'est pas crue
ENTETE = struct.Struct("<4sBHHHHI")
MAGIE = b"PEPI"
ZONE, FIN = 1, 2
BANDE = 16                    # lignes : l'image est comparée bande par bande
VIVANT = 2.0                  # s : une image vide au moins toutes les VIVANT secondes
DELAI = 6.0                   # s : carte muette, liaison abandonnée


def lire_presentation(ligne):
    """« PEPIT-ECRAN version=1 largeur=… » → dict, ou None si ce n'est pas une carte écran."""
    mots = ligne.split()
    if not mots or mots[0] != "PEPIT-ECRAN":
        return None
    champs = dict(m.split("=", 1) for m in mots[1:] if "=" in m)
    try:
        version, l, h = (int(champs[c]) for c in ("version", "largeur", "hauteur"))
    except (KeyError, ValueError):
        return None
    if version != VERSION or not (0 < l <= COTE_MAX and 0 < h <= COTE_MAX):
        return None
    return {"version": version, "ecran": champs.get("ecran", "?"), "taille": (l, h),
            "rond": champs.get("rond") == "1"}


def zones(avant, apres, largeur, hauteur):
    """Rectangles (x, y, l, h) qui diffèrent entre deux images RGB565, un par bande au
    plus ; toute l'image si `avant` est None ou d'une autre taille."""
    if avant is None or len(avant) != len(apres):
        return [(0, 0, largeur, hauteur)]
    pas, out = largeur * 2, []
    for y0 in range(0, hauteur, BANDE):
        y1 = min(hauteur, y0 + BANDE)
        if avant[y0 * pas:y1 * pas] == apres[y0 * pas:y1 * pas]:
            continue
        lignes, ecart = [], 0
        for y in range(y0, y1):
            a, b = avant[y * pas:(y + 1) * pas], apres[y * pas:(y + 1) * pas]
            if a != b:
                lignes.append(y)
                ecart |= int.from_bytes(a, "little") ^ int.from_bytes(b, "little")
        x0 = ((ecart & -ecart).bit_length() - 1) // 16      # premier et dernier points changés
        x1 = (ecart.bit_length() - 1) // 16 + 1
        out.append((x0, lignes[0], x1 - x0, lignes[-1] - lignes[0] + 1))
    return out


def messages(avant, apres, largeur, hauteur, numero):
    """Les octets à envoyer pour passer d'une image à l'autre, fin d'image comprise."""
    pas, out = largeur * 2, []
    for x, y, l, h in zones(avant, apres, largeur, hauteur):
        data = b"".join(apres[j * pas + 2 * x:j * pas + 2 * (x + l)] for j in range(y, y + h))
        out += [ENTETE.pack(MAGIE, ZONE, x, y, l, h, len(data)), data]
    out.append(ENTETE.pack(MAGIE, FIN, numero, 0, 0, 0, 0))
    return b"".join(out)


def ouvrir(hote, port):
    return socket.create_server((hote, port), reuse_port=False)


def ouvrir_recherche(hote, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind((hote, port))
    except OSError:
        s.close()
        raise
    return s


class EcranReseau:
    """Le serveur d'une carte écran. Une seule carte à la fois : une nouvelle connexion
    remplace l'ancienne (carte redémarrée)."""

    def __init__(self, port=DEFAULT_PORT, hote="0.0.0.0", definition=None, rond=False):
        self.port, self.hote = port, hote
        self.taille = tuple(definition or DEFINITION)
        self.rond = rond
        self.image = b""              # dernière image donnée à la carte (RGB565)
        self.definition_image = self.taille
        self.version = 0              # change avec l'image (aperçu)
        self.envoyees = 0             # images montrées par la carte
        self.carte = None             # (adresse, présentation) de la carte connectée
        self._cond = threading.Condition()
        self._client = None
        self._serveur = None
        self._recherche = None
        self._arret = False

    # --- côté Pepit
    def publier(self, pixels, taille):
        """Donne l'image à montrer (RGB565, de cette taille) ; ne fait rien si c'est déjà
        elle."""
        pixels = bytes(pixels)
        if len(pixels) != taille[0] * taille[1] * 2:
            raise ValueError(f"image de {len(pixels)} octets pour {taille[0]} × {taille[1]}")
        with self._cond:
            if pixels == self.image and tuple(taille) == self.definition_image:
                return
            self.image, self.definition_image = pixels, tuple(taille)
            self.version += 1
            self._cond.notify_all()

    def clients(self):
        """[(adresse, (largeur, hauteur))] de la carte connectée, comme PageWeb."""
        carte = self.carte
        return [(carte[0], carte[1]["taille"])] if carte else []

    def adresse(self):
        return f"{adresse_locale()}:{self.port}"

    def start(self):
        self._serveur = ouvrir(self.hote, self.port)
        threading.Thread(target=self._accueillir, name="écran wifi", daemon=True).start()
        port = self._serveur.getsockname()[1]
        try:
            self._recherche = ouvrir_recherche(self.hote, port)
        except OSError as e:              # une carte qui connaît l'adresse du PC marche encore
            log.warning("recherche des cartes écran impossible (UDP %s) : %s", port, e)
        else:
            threading.Thread(target=self._repondre, args=(port,), name="recherche écran",
                             daemon=True).start()
        return self

    def stop(self):
        with self._cond:
            self._arret = True
            client = self._client
            self._cond.notify_all()
        for s in (client, self._serveur, self._recherche):
            if s is not None:
                _fermer(s)

    # --- fils du serveur
    def _repondre(self, port):
        question, reponse = b"PEPIT-ECRAN? %d" % port, b"PEPIT-ECRAN! %d" % port
        while not self._arret:
            try:
                recu, qui = self._recherche.recvfrom(64)
                if self._arret:
                    return
                if recu == question:
                    self._recherche.sendto(reponse, qui)
            except OSError:
                if self._arret:
                    return
                time.sleep(0.2)               # réseau absent un instant : on continue

    def _accueillir(self):
        while not self._arret:
            try:
                sock, (ip, _port) = self._serveur.accept()
            except OSError:
                return
            threading.Thread(target=self._servir, args=(sock, ip), name=f"écran {ip}",
                             daemon=True).start()

    def _servir(self, sock, ip):
        try:
            sock.settimeout(DELAI)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            recu = _Lignes(sock)
            presentation = lire_presentation(recu.ligne())
            if presentation is None:
                return
            with self._cond:
                ancien, self._client = self._client, sock
                self.carte = (ip, presentation)
                self.taille, self.rond = presentation["taille"], presentation["rond"]
            if ancien is not None:
                _fermer(ancien)
            self._envoyer(sock, recu, presentation["taille"])
        except (OSError, ValueError):
            pass                              # carte partie : elle se reconnecte toute seule
        finally:
            with self._cond:
                if self._client is sock:
                    self._client = self.carte = None
            _fermer(sock)

    def _envoyer(self, sock, recu, taille):
        montree, numero = None, 0
        while True:
            with self._cond:
                fin = time.monotonic() + VIVANT
                while not self._arret and self._client is sock and \
                        (not self.image or self.image is montree
                         or self.definition_image != taille):
                    reste = fin - time.monotonic()
                    if reste <= 0:
                        break
                    self._cond.wait(reste)
                if self._arret or self._client is not sock:
                    return
                image = self.image if self.definition_image == taille and self.image else montree
            numero = (numero + 1) & 0xFFFF
            if image is montree:              # rien de neuf : seulement « je suis là »
                sock.sendall(ENTETE.pack(MAGIE, FIN, numero, 0, 0, 0, 0))
            else:
                sock.sendall(messages(montree, image, *taille, numero))
            if recu.ligne() != f"OK {numero}":
                raise ValueError("réponse inattendue de la carte")
            if image is not montree:
                montree = image
                self.envoyees += 1


class _Lignes:
    """Lignes de texte reçues d'une carte, courtes et bornées."""

    def __init__(self, sock):
        self.sock, self.reste = sock, b""

    def ligne(self):
        while b"\n" not in self.reste:
            if len(self.reste) > 256:
                raise ValueError("ligne trop longue")
            data = self.sock.recv(256)
            if not data:
                raise OSError("connexion fermée")
            self.reste += data
        ligne, self.reste = self.reste.split(b"\n", 1)
        return ligne.decode("ascii", "replace").strip()


def _fermer(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)       # réveille le fil qui attend dessus
    except OSError:
        pass
    sock.close()
