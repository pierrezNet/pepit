"""Écouter toutes les cartes à la fois : quelle commande du cockpit vient-on d'actionner ?

L'assistant de la page Cartes écoute une carte choisie (logic/learn.py) ; ici on ne sait pas
laquelle. Sert au serveur MCP (logic/outils.py), dans Pepit ouvert (app/service.py, sur les
cartes qu'il partage) ou sans lui (`Direct`). Rien n'est envoyé à X-Plane.
"""

import queue
import time

from ..hw import manager
from ..hw.cards import canonique
from ..hw.hub import DeviceHub
from .learn import Learner

PROTOCOLES = {"mastercard", "bitmap", "keys", "dme", "evdev", "pepit_nano"}  # qui ont des entrées
CALME = 1.5                       # s sans rien qui bouge : le geste est fini
AXE_01, AXE_BRUT = 0.15, 25       # course minimale d'un axe : 0..1 (manettes), 0..255 (cartes)


def ecoutable(detected):
    return detected.type.protocol in PROTOCOLES


def fiche(detected):
    """Ce qu'on dit d'une carte branchée."""
    i, t = detected.info, detected.type
    return {"nom": detected.label, "produit": canonique(i.product), "port_usb": i.usb_port,
            "usb": i.vid_pid, "entrees": t.inputs, "sorties": t.outputs, "axes": t.axes,
            "ecoutable": ecoutable(detected)}


class _Carte:
    """Ce qui a bougé sur une carte depuis le début de l'écoute."""

    def __init__(self, detected, card):
        self.detected, self.card = detected, card
        self.file = card.listen()
        self.geste = None                        # Learner, une fois le repos connu
        self.axes = {}                           # n° → [départ, mini, maxi, dernier retenu]
        self.touches = []                        # clavier du CDU : noms des touches

    def lire(self):
        """Vrai si quelque chose vient de bouger."""
        bouge = False
        while True:
            try:
                ev = self.file.get_nowait()
            except queue.Empty:
                return bouge
            if ev.kind == "ready":
                self.geste = Learner(ev.value)
            elif ev.kind == "input" and self.geste is not None:
                n = len(self.geste.events)
                self.geste.feed(ev.index, ev.value, ev.t)
                bouge |= len(self.geste.events) > n
            elif ev.kind == "key":
                self.touches.append(ev.value)
                bouge = True
            elif ev.kind == "axis":
                bouge |= self._axe(ev.index, ev.value)

    def _seuil(self):
        return AXE_01 if self.card.type.protocol == "evdev" else AXE_BRUT

    def _axe(self, n, v):
        a = self.axes.setdefault(n, [v, v, v, v])
        a[1], a[2] = min(a[1], v), max(a[2], v)
        if abs(v - a[3]) < self._seuil() / 3:            # tremblement
            return False
        a[3] = v
        return a[2] - a[1] >= self._seuil()

    def resultat(self):
        """Ce qui a bougé, ou None."""
        geste = self.geste.result() if self.geste is not None else None
        axes = [{"axe": n, "depart": round(a[0], 3), "mini": round(a[1], 3),
                 "maxi": round(a[2], 3), "arrivee": round(a[3], 3)}
                for n, a in sorted(self.axes.items()) if a[2] - a[1] >= self._seuil()]
        if geste is None and not axes and not self.touches:
            return None
        out = fiche(self.detected)
        if geste is not None:
            out["geste"] = {"type": geste.kind, "entrees": list(geste.positions or geste.inputs),
                            "texte": geste.describe(),
                            **({"remarque": geste.message} if geste.message else {})}
        if axes:
            out["axes_bouges"] = axes
        if self.touches:
            out["touches"] = self.touches
        return out


class Ecoute:
    """`cartes` : [(manager.Detected, hw.device.Card ouverte)]. Appeler `avancer` souvent,
    jusqu'à ce qu'elle rende vrai, puis `resultat` et `fermer`."""

    def __init__(self, cartes, secondes, maintenant=time.monotonic):
        self._maintenant = maintenant
        self.fin = maintenant() + secondes
        self.dernier = None
        self.cartes = [_Carte(d, c) for d, c in cartes]

    def avancer(self):
        t = self._maintenant()
        for c in self.cartes:
            if c.lire():
                self.dernier = t
        return t >= self.fin or (self.dernier is not None and t - self.dernier >= CALME)

    def resultat(self):
        return [r for r in (c.resultat() for c in self.cartes) if r is not None]

    def fermer(self):
        for c in self.cartes:
            c.card.unlisten(c.file)
        self.cartes = []


def ouvrir(hub):
    """([(détectée, carte ouverte)], [« nom : raison »]) des cartes à écouter."""
    ouvertes, refusees = [], []
    for d in hub.refresh():
        if not ecoutable(d):
            continue
        try:
            ouvertes.append((d, hub.open(d)))
        except OSError as e:                             # droits, carte prise, en programmation
            refusees.append(f"{d.label} : {e}")
    return ouvertes, refusees


class Direct:
    """Pepit n'est pas ouvert : les cartes sont ouvertes le temps de l'écoute."""

    def __init__(self, hub=DeviceHub):
        self._hub = hub

    @staticmethod
    def _attendre_nano():
        from ..hw import nano
        manager.scan()                                   # lance le sondage des Arduino
        nano.sondeur().attendre(nano.ATTENTE_ACCUEIL + 1)

    def cartes(self):
        self._attendre_nano()
        return [fiche(d) for d in manager.scan()]

    def ecouter(self, secondes, annule=lambda: False):
        self._attendre_nano()
        hub = self._hub()
        try:
            ouvertes, refusees = ouvrir(hub)
            ecoute = Ecoute(ouvertes, secondes)
            while not ecoute.avancer() and not annule():
                time.sleep(0.02)
            out = {"actionne": ecoute.resultat(), "ecoutees": len(ouvertes), "refusees": refusees}
            ecoute.fermer()
            return out
        finally:
            hub.close()
