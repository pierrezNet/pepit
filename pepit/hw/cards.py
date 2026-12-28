"""Registre des types de cartes connus et classification par nom de produit.

Les valeurs « vérifié » ont été observées sur du matériel réel ; les autres viennent
de la lecture de xpiocards (libiocards.c) et restent à confirmer.
"""

from dataclasses import dataclass

from ..langues import N_


@dataclass(frozen=True)
class CardType:
    key: str
    label: str
    products: tuple          # chaînes USB « product » reconnues
    protocol: str            # « mastercard » ou « unknown »
    active_level: int        # valeur rapportée quand une entrée est actionnée
    inputs: int              # nombre d'entrées utilisables (numérotation SIOC 0..)
    outputs: int
    axes: int
    max_cards: int = 1       # Master Cards derrière une USB Expansion
    send_init: bool = True   # False = écoute passive uniquement (rien n'est écrit)
    init: bool = True        # False = la carte émet sans trame d'initialisation
    verified: str = ""
    displays: int = 0        # positions de chiffres 7 segments pilotables (0 = aucune)
    out_protocol: str = ""   # protocole de sortie spécifique (ex. « mcp ») ; vide = Master
    encoder_transitions: int = 1   # changements d'état par cran d'encodeur (MCP : 1 ; KY-040 : 4)


MASTERCARD = CardType(
    key="oc_usbexpansion",
    label="OpenCockpits USB Expansion + Master Card",
    products=("IOCardUSB",),
    protocol="mastercard",
    active_level=0,            # vérifié : 1 au repos quand la Master est alimentée
    inputs=72, outputs=45, axes=4, max_cards=4,
    verified="entrées (1 Master)",
)

EFDE_IO32 = CardType(
    key="efde_io32",
    label="EFDE IO32",
    products=("USB32I04AD",),
    protocol="mastercard",     # vérifié : même protocole que la Master OpenCockpits
    active_level=1,            # vérifié : 0 au repos, 1 actionnée
    inputs=32, outputs=32, axes=4,
    verified="entrées 0-13, axes, sortie 42",
)

OC_MCP = CardType(
    key="oc_mcp",
    label="OpenCockpits MCP",
    products=("IOCard-MCP",),
    protocol="bitmap",         # vérifié : état complet de 64 bits toutes les ~40 ms
    active_level=1,            # vérifié sur 2 poussoirs et 1 interrupteur
    inputs=64, outputs=0, axes=0,   # pas de sorties « Master » : voir out_protocol
    out_protocol="mcp",             # afficheurs + LED : protocole propre (hw/mcp.py)
    verified="entrées ; 6 afficheurs et 15 LED (protocole MCP, validé à la webcam)",
)

EFDE_DME = CardType(
    key="efde_dme",
    label="EFDE DME",
    products=("DME USB",),
    protocol="dme",            # vérifié : octet 0 = 0x01 SEL, 0x02 PWR ; écran : hw/dme.py
    active_level=1,
    inputs=2, outputs=0, axes=0,
    init=False,                # vérifié : émet sans initialisation
    out_protocol="dme",
    verified="boutons SEL et PWR ; écran et voyants (protocole EFDE, validé à la webcam)",
)

OC_RADIO_AIRBUS = CardType(
    key="oc_radio_airbus",
    label="OpenCockpits radio Airbus",
    products=("IOCard-RadioAirb",),
    protocol="bitmap",         # vérifié : muette avant l'init, puis état complet de 64 bits ~40 ms
    active_level=1,            # poussoirs actifs à 0 (comme le MCP), ON/OFF actif à 1
    inputs=64, outputs=0, axes=0,
    out_protocol="radio_airbus",   # afficheurs et voyants : hw/radio_airbus.py
    verified="entrées ; 2 afficheurs, points décimaux et 8 voyants (webcam)",
)

OC_USBFMC = CardType(
    key="oc_usbfmc",
    label="OpenCockpits CDU",
    products=("USBFMC V1.0",),
    protocol="keys",           # vérifié : une trame par appui, octet 0 = n° de touche
    active_level=1,
    inputs=88, outputs=0, axes=0,
    init=False,                # réveillée par une trame de voyants (hw/usbfmc.py)
    out_protocol="usbfmc",     # vérifié : octet 0 = masque des 5 voyants
    verified="touches (7 vérifiées, table de l'ancien script SIOC) ; 5 voyants (webcam)",
)

EFDE_FDBUS = CardType(
    key="efde_fdbus",
    label=N_("EFDE FDBUS (jauges)"),
    products=("FDBUS",),
    protocol="fdbus",          # vérifié : exploration du bus puis paramètres de chaque module
    active_level=1,
    inputs=0, outputs=0, axes=0,
    init=False,                # initialisation propre au bus : hw/fdbus.py
    out_protocol="fdbus",
    verified="initialisation ; moteur X27 (IVSI) et carte analogique 12 V (volets), webcam",
)

TCA_QENG = CardType(
    key="tca_qeng",
    label=N_("Thrustmaster TCA Q-Eng 1&2 (manettes des gaz)"),
    products=("TCA Q-Eng 1&2",),
    protocol="evdev",          # joystick standard : axes lus par evdev (hw/evdev.py)
    active_level=1,
    inputs=0, outputs=0, axes=7,
    send_init=False,           # rien n'est jamais écrit
    init=False,
    verified="axes 0 et 1 = manettes gauche et droite (0 = plein gaz), 2026-11-24",
)

JOYSTICK = CardType(
    key="joystick",
    label=N_("Manette USB (joystick, boutons du commerce)"),
    # tout joystick que Pepit ne connaît pas par son nom (Thrustmaster MFD, boîtier de
    # boutons…) : reconnu par sa puce USB (« usb: VID:PID »), comme une carte série
    products=("JOYSTICK",),
    protocol="evdev",          # boutons et axes lus par evdev (hw/evdev.py), jamais écrit
    active_level=1,
    inputs=0, outputs=0, axes=0,
    send_init=False,
    init=False,
    verified="boutons lus comme ceux de la TCA (même lecture evdev), 2026-12-12",
)

IOCP = CardType(
    key="iocp",
    label=N_("Carte réseau IOCP (Arduino / ESP8266 écrit pour SIOC)"),
    products=("IOCP",),
    protocol="iocp",           # serveur TCP : la carte se connecte à nous (hw/iocp.py)
    active_level=1,
    inputs=0, outputs=0, axes=0,
    init=False,
    verified="protocole relu dans le programme de l'afficheur carburant ESP8266",
)

SERIE = CardType(
    key="serie",
    label=N_("Carte série (Arduino) par le câble USB"),
    products=("SERIE",),
    protocol="serie",          # port série : trames avec accusé de réception (hw/serial_link.py)
    active_level=1,
    inputs=0, outputs=0, axes=0,
    init=False,
    verified="Arduino Mega 2560 (puce CH340) et écran du radar météo, 2026-12-01",
)

IOCP_USB = CardType(
    key="iocp_usb",
    label=N_("Carte IOCP par le câble USB (Arduino sans wifi : Nano, Uno, Mega)"),
    products=("IOCP-USB",),
    protocol="iocp_serie",     # protocole IOCP de SIOC sur le port série (hw/iocp_serie.py)
    active_level=1,
    inputs=0, outputs=0, axes=0,
    init=False,
    verified="protocole essayé sur un port série simulé (tests), 2026-12-03",
)

PEPIT_NANO = CardType(
    key="pepit_nano",
    label=N_("Arduino Nano (programme générique Pepit)"),
    # PEPIT-GENERIQUE : toute carte au programme générique (Nano, D1 mini) ; PEPIT-NANO,
    # l'ancien nom, reste accepté dans les profils (voir canonique)
    products=("PEPIT-GENERIQUE", "PEPIT-NANO"),
    protocol="pepit_nano",     # port série, lignes de texte (hw/nano.py)
    active_level=1,
    inputs=20,                 # numérotées comme les broches : D2 = 2 … A5 = 19
    outputs=0, axes=0,
    init=False,
    out_protocol="nano_lcd",   # lignes de texte de l'écran LCD 16x2
    encoder_transitions=4,     # module KY-040 : un cran = un cycle complet
    verified="protocole essayé sur un port série simulé (tests), 2026-12-03",
)

ECRAN = CardType(
    key="ecran",
    label=N_("Écran du PC (HDMI, DisplayPort) : Pepit y dessine un instrument"),
    products=("ECRAN",),
    protocol="ecran",          # rien à ouvrir : sortie vidéo réglée dans config/ecrans.yaml
    active_level=1,
    inputs=0, outputs=0, axes=0,
    init=False,
)

WEB = CardType(
    key="web",
    label=N_("Écran en réseau : une tablette affiche la page que Pepit sert (wifi)"),
    products=("WEB",),
    protocol="web",            # serveur HTTP : la tablette vient chercher l'image (hw/page_web.py)
    active_level=1,
    inputs=0, outputs=0, axes=0,
    init=False,
)

PEPIT_ECRAN = CardType(
    key="pepit_ecran",
    label=N_("Petit écran sur une carte ESP32 au programme générique Pepit (wifi)"),
    products=("PEPIT-ECRAN",),
    protocol="ecran_reseau",   # Pepit dessine et envoie l'image (hw/ecran_reseau.py)
    active_level=1,
    inputs=0, outputs=0, axes=0,
    init=False,
)

UNKNOWN = CardType(
    key="unknown", label=N_("Carte inconnue"), products=(), protocol="unknown",
    active_level=1, inputs=0, outputs=0, axes=0, send_init=False,
)

KNOWN = (MASTERCARD, EFDE_IO32, OC_MCP, EFDE_DME, OC_USBFMC, OC_RADIO_AIRBUS, EFDE_FDBUS,
         TCA_QENG, JOYSTICK, IOCP, IOCP_USB, SERIE, PEPIT_NANO, ECRAN, WEB,
         PEPIT_ECRAN)


def classify(product: str) -> CardType:
    for card in KNOWN:
        if product in card.products:
            return card
    return UNKNOWN


# Fabricants de cartes de cockpit : une carte inconnue de ces fabricants est montrée
# (en écoute seule) au lieu d'être ignorée comme un clavier ou une souris.
# Les cartes OpenCockpits récentes (USBFMC) s'annoncent « Opencockpits », les autres « Manuel Velez ».
# Le bus des jauges EFDE (FDBUS) s'annonce « E.F.D.E. », les autres cartes EFDE « EFDE ».
COCKPIT_MAKERS = {"Manuel Velez": "OpenCockpits", "Opencockpits": "OpenCockpits", "EFDE": "EFDE",
                  "E.F.D.E.": "EFDE"}


def maker(manufacturer: str):
    """Nom commercial du fabricant si c'est un fabricant de cartes de cockpit, sinon None."""
    for key, name in COCKPIT_MAKERS.items():
        if manufacturer.strip().startswith(key):
            return name
    return None


# anciens noms de produit acceptés dans les profils → le nom que Pepit donne à la carte
ALIAS = {"PEPIT-NANO": "PEPIT-GENERIQUE"}


def canonique(product):
    """« PEPIT-NANO » (ancien nom) → « PEPIT-GENERIQUE » ; les autres noms tels quels."""
    return ALIAS.get(product, product)
