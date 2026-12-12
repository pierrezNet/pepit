"""Détection et classification des cartes branchées."""

from dataclasses import dataclass

from .cards import JOYSTICK, UNKNOWN, CardType, classify, maker
from .hidraw import HidInfo, enumerate_hid


@dataclass(frozen=True)
class Detected:
    info: HidInfo
    type: CardType

    @property
    def known(self):
        return self.type is not UNKNOWN

    @property
    def maker(self):
        return maker(self.info.manufacturer)

    @property
    def cockpit(self):
        """Carte de cockpit : modèle connu, ou fabricant de cockpit (modèle non pris en charge)."""
        return self.known or self.maker is not None

    @property
    def label(self):
        if self.known:
            if self.type is JOYSTICK:                   # son vrai nom : « Thrustmaster F16 MFD 2 »
                return f"{self.info.hid_name} (manette USB)"
            if self.type.protocol == "pepit_nano":      # Nano ou D1 mini : selon sa présentation
                from .nano import LIBELLES, carte_de
                return self.type.label.replace("Arduino Nano",
                                               LIBELLES[carte_de(self.info.hid_name)])
            return self.type.label
        if self.maker:
            return f"{self.maker} {self.info.product} (non prise en charge, écoute seule)"
        return f"{self.info.hid_name or self.info.product} (inconnu)"


def scan(include_unknown=False, nano=True):
    """Cartes de cockpit présentes, y compris les modèles non pris en charge de fabricants
    de cockpit. `include_unknown` ajoute tous les autres périphériques HID (claviers…).
    `nano` : les Arduino Nano au programme générique Pepit (port série), déjà reconnus ;
    un Nano tout juste branché le sera quelques secondes plus tard (hw/nano.py)."""
    found = [_joystick(info) or Detected(info, classify(info.product))
             for info in enumerate_hid()]
    if nano:
        found += nanos()
    return [d for d in found if include_unknown or d.cockpit]


def _joystick(info, est_joystick=None):
    """Un joystick que Pepit ne connaît pas par son nom devient une manette USB : produit
    « JOYSTICK » (comme le Nano devient PEPIT-GENERIQUE), son vrai nom gardé dans hid_name.
    None pour tout le reste (carte connue, clavier, souris…)."""
    if classify(info.product) is not UNKNOWN:
        return None                      # la TCA garde son type à elle
    if est_joystick is None:
        from .evdev import est_joystick
    if not est_joystick(info.path):
        return None
    nom = info.hid_name or info.product or f"manette {info.vid_pid}"
    return Detected(HidInfo(info.path, nom, "JOYSTICK", info.manufacturer, info.usb_port,
                            info.vid_pid), JOYSTICK)


def nanos():
    from . import nano
    from .cards import PEPIT_NANO
    return [Detected(HidInfo(noeud, nano.NOMS.get(accueil.get("carte"), "Pepit Nano"),
                             "PEPIT-GENERIQUE", "Pepit", d.port, d.vid_pid),
                     PEPIT_NANO) for d, noeud, accueil in nano.sondeur().trouves()]


def find(port=None):
    """Première carte PRISE EN CHARGE, ou celle branchée sur le port USB donné (ex. « 1-14 »)."""
    for d in scan():
        if (port is None and d.known) or (port is not None and d.info.usb_port == port):
            return d
    return None
