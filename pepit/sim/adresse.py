"""Où est X-Plane : sur cette machine, ou sur un autre PC du réseau ?

Le réglage appartient à la machine (pas au profil, qui se partage) :
- « automatique » (par défaut) : la balise d'X-Plane (sim/balise.py) le trouve, ici ou
  ailleurs ; sans balise, Pepit l'attend sur cette machine ;
- « local » : toujours cette machine ;
- une adresse (« 192.168.1.20 », « pc-jeu », « 192.168.1.20:49001 ») : toujours celle-là.

Un profil qui écrit « adresse: » dans son sim.yaml l'emporte sur la balise, sauf s'il
désigne cette machine (127.0.0.1, la valeur des exemples) : c'est alors la valeur par défaut.

Pourquoi « 127.0.0.1 » quand X-Plane est sur cette machine, même trouvé par sa balise :
l'API web d'X-Plane (port 8086) n'écoute que les connexions locales (doc d'X-Plane,
vérifié le 2026-12-09), et l'adresse locale marche même sans réseau.
"""

import socket
import time
from dataclasses import dataclass

from ..langues import tr, trn

AUTO, LOCAL = "auto", "local"
LOCALE = "127.0.0.1"
PORT = 49000


@dataclass
class Choix:
    host: str
    port: int
    local: bool          # X-Plane sur cette machine (API web et « Lancer X-Plane » possibles)
    pourquoi: str        # pour l'utilisateur : « trouvé par sa balise »…
    nom: str = ""        # nom de la machine d'X-Plane, si sa balise l'a donné

    @property
    def cle(self):
        return (self.host, self.port)

    def __str__(self):
        if self.local:
            return tr("cette machine")
        return f"{self.nom} ({self.host})" if self.nom and self.nom != self.host else self.host


_cache = (-1e9, set())
GARDE = 30.0             # s : les adresses de la machine changent rarement


def adresses_locales():
    """Les adresses IPv4 de cette machine (sans rien envoyer sur le réseau), relues au plus
    toutes les GARDE secondes : la page Simulateur la demande toutes les 2 s."""
    global _cache
    if time.monotonic() - _cache[0] < GARDE:
        return _cache[1]
    out = {LOCALE, "localhost", "0.0.0.0"}
    try:
        out |= {ai[4][0] for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:                                 # connect() d'un socket UDP n'envoie rien :
        s.connect(("10.255.255.255", 1))  # il choisit seulement l'interface de sortie
        out.add(s.getsockname()[0])
    except OSError:
        pass
    finally:
        s.close()
    _cache = (time.monotonic(), out)
    return out


def est_locale(host, locales=None):
    host = (host or "").strip().lower()
    if not host or host == "localhost" or host.startswith("127."):
        return True
    return host in (adresses_locales() if locales is None else locales)


def lire_reglage(texte):
    """« 192.168.1.20:49001 » → (« 192.168.1.20 », 49001) ; port absent → None.
    Lève ValueError si le texte n'est pas une adresse."""
    texte = (texte or "").strip()
    if not texte or any(c.isspace() for c in texte) or "/" in texte:
        raise ValueError(tr("adresse invalide : « {adresse} »").format(adresse=texte))
    host, sep, port = texte.rpartition(":")
    if not sep:
        return texte, None
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise ValueError(tr("adresse invalide : « {adresse} » (port attendu après « : »)")
                         .format(adresse=texte))
    return host, int(port)


def choisir(reglage, annonces, profil=(LOCALE, PORT), locales=None):
    """Le X-Plane à joindre. reglage : AUTO, LOCAL ou une adresse ; annonces : les balises
    entendues (sim/balise.Annonce) ; profil : (host, port) du sim.yaml."""
    reglage = (reglage or AUTO).strip()
    locales = adresses_locales() if locales is None else locales
    p_host, p_port = profil
    if reglage == LOCAL:
        return Choix(LOCALE, p_port, True, tr("réglé sur cette machine"))
    if reglage != AUTO:
        try:
            host, port = lire_reglage(reglage)
        except ValueError:
            return Choix(LOCALE, p_port, True, tr("adresse réglée illisible ({reglage}), cette"
                                                  " machine en attendant").format(reglage=reglage))
        return Choix(host, port or p_port, est_locale(host, locales), tr("adresse réglée"))
    if not est_locale(p_host, locales):
        return Choix(p_host, p_port, False, tr("adresse écrite dans le profil (sim.yaml)"))
    maitres = [a for a in annonces if a.maitre] or list(annonces)
    if not maitres:
        return Choix(LOCALE, p_port, True, tr("en attente : X-Plane ne s'est pas encore annoncé"))
    ici = [a for a in maitres if est_locale(a.adresse, locales)]
    if ici:
        return Choix(LOCALE, ici[0].port, True, tr("trouvé sur cette machine par sa balise"),
                     ici[0].nom)
    a = maitres[0]
    n = len(maitres) - 1
    pourquoi = trn("trouvé sur le réseau par sa balise (et {n} autre)",
                   "trouvé sur le réseau par sa balise (et {n} autres)", n).format(n=n) \
        if n else tr("trouvé sur le réseau par sa balise")
    return Choix(a.adresse, a.port, False, pourquoi, a.nom)
