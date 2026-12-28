"""Régler une carte écran (arduino/pepit_ecran/) au câble USB : wifi, nom, port, adresse du
PC. La carte garde ces réglages dans sa mémoire ; le mot de passe n'est jamais relu, ni écrit
dans un journal. Sans Qt : la fenêtre « Programmer la carte » l'appelle dans un fil.

Le protocole est décrit en tête de arduino/pepit_ecran/pepit_ecran.ino.
"""

import fcntl
import os
import re
import select
import struct
import termios
import time
from dataclasses import dataclass

from ..langues import tr
from . import ecran_reseau
from .serial_link import ouvrir_port

VITESSE = 115200
PRESENCE = 12.0          # s : la carte redémarre, puis se présente
WIFI = 30.0              # s : le temps de joindre le wifi


@dataclass(frozen=True)
class Reglages:
    ssid: str
    cle: str = None          # None : garder le mot de passe de la carte ; "" : réseau ouvert
    nom: str = "pepit-ecran"
    port: int = ecran_reseau.DEFAULT_PORT
    hote: str = ""           # vide : la carte cherche Pepit

    def __repr__(self):      # jamais le mot de passe
        return f"Reglages(ssid={self.ssid!r}, nom={self.nom!r}, port={self.port}, hote={self.hote!r})"

    def erreur(self):
        """Ce qui ne va pas, ou None."""
        if not 1 <= len(self.ssid.encode()) <= 32:
            return tr("Le nom du wifi fait de 1 à 32 caractères.")
        if self.cle and not (8 <= len(self.cle.encode()) <= 63
                             or re.fullmatch(r"[0-9a-fA-F]{64}", self.cle)):
            return tr("Le mot de passe du wifi fait de 8 à 63 caractères.")
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,30}[A-Za-z0-9])?", self.nom):
            return tr("Le nom de la carte n'a que des lettres sans accent, des chiffres et des"
                      " tirets (32 caractères au plus).")
        if not 1024 <= self.port <= 65535:
            return tr("Le port va de 1024 à 65535.")
        if self.hote and not re.fullmatch(r"[A-Za-z0-9.-]{1,63}", self.hote):
            return tr("L'adresse du PC ressemble à 192.168.1.20 ; vide, la carte la trouve"
                      " toute seule.")
        return None

    def trame(self):
        champs = [("ssid", _hexa(self.ssid))]
        if self.cle is not None:
            champs.append(("cle", _hexa(self.cle)))
        champs += [("nom", _hexa(self.nom)), ("port", self.port), ("hote", _hexa(self.hote))]
        return ("R " + " ".join(f"{c}={v}" for c, v in champs) + "\n").encode()


def _hexa(texte):
    return texte.encode().hex()


def _texte(hexa):
    try:
        return bytes.fromhex(hexa).decode("utf-8", "replace")
    except ValueError:
        return ""


def lire_serie(ligne):
    """Présentation d'une carte écran au câble USB → dict (celle du réseau, plus programme,
    wifi, ip, pepit, port, nom, ssid, hote) ; None si ce n'en est pas une."""
    base = ecran_reseau.lire_presentation(ligne)
    if base is None:
        return None
    c = dict(m.split("=", 1) for m in ligne.split()[1:] if "=" in m)
    port = c.get("port", "")
    return dict(base, programme=c.get("programme"), wifi=c.get("wifi", "sans"),
                ip=c.get("ip", ""), pepit=c.get("pepit") == "1",
                port=int(port) if port.isdigit() else ecran_reseau.DEFAULT_PORT,
                nom=_texte(c.get("nom", "")), ssid=_texte(c.get("ssid", "")),
                hote=_texte(c.get("hote", "")))


def redemarrer(fd):
    """Redémarre un ESP32 par son port série, comme son bouton EN (RTS le réinitialise, DTR
    au repos : il démarre son programme). Un port qui n'a pas ces lignes : sans effet."""
    dtr, rts = struct.pack("I", termios.TIOCM_DTR), struct.pack("I", termios.TIOCM_RTS)
    try:
        fcntl.ioctl(fd, termios.TIOCMBIC, dtr)
        fcntl.ioctl(fd, termios.TIOCMBIS, rts)
        time.sleep(0.1)
        fcntl.ioctl(fd, termios.TIOCMBIC, rts)
    except OSError:
        pass


class _Port:
    def __init__(self, chemin):
        self.fd, self.tampon = ouvrir_port(chemin, VITESSE), b""

    def ecrire(self, data):
        while data:
            select.select([], [self.fd], [], 1)
            data = data[os.write(self.fd, data):]

    def lignes(self, delai):
        if select.select([self.fd], [], [], delai)[0]:
            self.tampon += os.read(self.fd, 512)
        *completes, self.tampon = self.tampon.split(b"\n")
        return [ligne.decode("ascii", "replace").strip() for ligne in completes]

    def presentation(self, delai, voulue=lambda p: True, annule=lambda: False):
        """Demande « ? » chaque seconde ; la première présentation voulue, sinon la dernière
        reçue (None si la carte est restée muette)."""
        fin, prochaine, derniere = time.monotonic() + delai, 0, None
        while time.monotonic() < fin and not annule():
            if time.monotonic() >= prochaine:
                self.ecrire(b"?\n")
                prochaine = time.monotonic() + 1
            for ligne in self.lignes(0.1):
                p = lire_serie(ligne)
                if p is not None:
                    derniere = p
                    if voulue(p):
                        return p
        return derniere

    def attendre(self, attendues, delai, annule=lambda: False):
        fin = time.monotonic() + delai
        while time.monotonic() < fin and not annule():
            for ligne in self.lignes(0.1):
                if ligne in attendues:
                    return ligne
        return None


def regler(chemin, reglages, etape=lambda texte: None, annule=lambda: False):
    """Donne ces réglages à la carte, attend qu'elle joigne le wifi. Rend (réussi, texte).
    `etape` reçoit l'avancement ; `annule` rend True pour abandonner."""
    probleme = reglages.erreur()
    if probleme:
        return False, probleme
    port = None
    try:
        port = _Port(chemin)
        etape(tr("La carte démarre…"))
        if port.presentation(PRESENCE / 2, annule=annule) is None and not annule():
            redemarrer(port.fd)
            if port.presentation(PRESENCE / 2, annule=annule) is None:
                return False, tr("La carte ne répond pas au câble USB. Débranchez-la,"
                                 " rebranchez-la, puis réessayez.")
        if annule():
            return False, tr("Abandonné.")
        etape(tr("Envoi des réglages…"))
        port.ecrire(reglages.trame())
        if port.attendre(("REGLE", "ERREUR"), 5, annule) != "REGLE":
            return False, tr("La carte n'a pas accepté les réglages.")
        etape(tr("La carte rejoint le wifi « {wifi} »…").format(wifi=reglages.ssid))
        # un mot de passe peut être « refusé » une fois à tort : on attend un second avis
        avis = []

        def conclu(p):
            if p["wifi"] in ("absent", "refuse"):
                avis.append(p["wifi"])
            return p["wifi"] == "ok" or len(avis) >= 12
        p = port.presentation(WIFI, conclu, annule)
        if annule():
            return False, tr("Abandonné.")
        return _bilan(p, reglages)
    except OSError as e:
        return False, tr("Port série : {erreur}").format(erreur=e.strerror or e)
    finally:
        if port is not None:
            os.close(port.fd)


def _bilan(p, reglages):
    wifi = p["wifi"] if p else None
    if wifi == "ok":
        return True, tr("La carte est sur le wifi, à l'adresse {ip}. Elle cherche Pepit sur le"
                        " port {port}.").format(ip=p["ip"], port=p["port"])
    if wifi == "refuse":
        return False, tr("Le wifi « {wifi} » refuse la carte : vérifiez le mot de passe.").format(
            wifi=reglages.ssid)
    if wifi == "absent":
        return False, tr("La carte ne trouve pas le wifi « {wifi} » : vérifiez son nom. Un ESP32"
                         " ne voit que les réseaux en 2,4 GHz.").format(wifi=reglages.ssid)
    return False, tr("Les réglages sont enregistrés, mais la carte n'a pas encore rejoint le"
                     " wifi. Elle continue d'essayer ; son écran dit où elle en est.")
