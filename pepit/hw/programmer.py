"""Programmer une carte avec un programme générique Pepit : arduino/pepit_nano/ (Nano, D1
mini) ou arduino/pepit_ecran/ (ESP32 avec un petit écran, réglé ensuite par
hw/reglage_ecran.py).

Sans Qt : la page Cartes et la page Périphériques lancent la commande rendue ici (dans un
QProcess) et en affichent la sortie.

Les programmes déjà compilés viennent avec chaque version publiée de Pepit (dossier
firmware/, compilé par GitHub Actions). Dans un clone de développement, Pepit prend ce
que PlatformIO a compilé dans arduino/<projet>/.pio/build/, ou le compile (`pio`).

Outils : avrdude pour le Nano (paquet Ubuntu : sudo apt install avrdude), esptool pour
la D1 mini et l'ESP32 (installé avec Pepit, pur Python).
"""

import importlib.util
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ..chemins import PROGRAMME
from .. import langues
from ..langues import N_, tr
from . import nano

ARDUINO = PROGRAMME / "arduino"
SOURCE = ARDUINO / "pepit_nano"
ECRAN = "pepit_ecran"                        # projet des cartes écran
# puces USB des cartes à programmer : celles des Arduino, plus la CP2102 de beaucoup d'ESP32.
# Pepit ne sonde pas celle-ci de lui-même (nano.PUCES) : la carte peut être tout autre chose.
PUCES = nano.PUCES | {"10c4:ea60"}
COMPILES = PROGRAMME / "firmware"            # programmes compilés d'une version publiée


@dataclass(frozen=True)
class Modele:
    cle: str            # « nano », « nano_ancien », « d1mini »
    libelle: str        # affiché (traduit par `nom`)
    env: str            # environnement PlatformIO (platformio.ini)
    extension: str      # .hex (avrdude) ou .bin (esptool)
    outil: str          # « avrdude » ou « esptool »
    vitesse: int        # bauds du téléversement
    projet: str = "pepit_nano"      # dossier de arduino/

    @property
    def nom(self):
        """Le nom affiché, dans la langue de l'interface."""
        return langues.tr(self.libelle)


MODELES = {
    "nano": Modele("nano", "Arduino Nano", "nano", ".hex", "avrdude", 115200),
    "nano_ancien": Modele("nano_ancien", N_("Arduino Nano, ancien chargeur (clones)"),
                          "nano_ancien", ".hex", "avrdude", 57600),
    "d1mini": Modele("d1mini", "Wemos D1 mini (ESP8266)", "d1_mini", ".bin", "esptool", 460800),
    "ecran_st7687s": Modele("ecran_st7687s", N_("ESP32 + écran rond DFRobot 2,2\" (ST7687S)"),
                            "st7687s", ".bin", "esptool", 460800, ECRAN),
}


def est_ecran(modele):
    """Ce modèle est-il une carte écran (à régler ensuite : wifi…) ?"""
    return modele in MODELES and MODELES[modele].projet == ECRAN


# carte annoncée par sa présentation (« carte=d1mini ») → modèle proposé
PAR_CARTE = {"nano": "nano", "d1mini": "d1mini"}
# cartes que Pepit reconnaît mais ne sait pas programmer (autre processeur, autre outil) :
# le programme générique s'y téléverse avec l'IDE Arduino
SANS_TELEVERSEMENT = {"2341:0074": N_("Arduino Nano R4 (processeur Renesas RA4M1)"),
                      "2341:0010": "Arduino Mega 2560", "2341:0042": "Arduino Mega 2560 R3"}


def non_programmable(vid_pid):
    """Texte d'explication si Pepit ne sait pas programmer cette carte, sinon None."""
    nom = SANS_TELEVERSEMENT.get((vid_pid or "").lower())
    if nom is None:
        return None
    if "Mega" in nom:
        return tr("{nom} : le programme générique Pepit n'existe pas pour cette carte. Elle a"
                  " sans doute son propre programme (le radar, par exemple) : rien à faire"
                  " ici.").format(nom=langues.tr(nom))
    return tr("{nom} : Pepit ne sait pas encore la programmer. Ouvrez"
              " arduino/pepit_nano/pepit_nano.ino dans l'IDE Arduino, choisissez cette carte"
              " et téléversez : le programme générique y fonctionne, et Pepit la reconnaît"
              " ensuite.").format(nom=langues.tr(nom))


# ce que contient la carte, avant de l'effacer
GENERIQUE, AUTRE, MUET, OCCUPEE = "generique", "autre", "muet", "occupee"
CARTE_ECRAN = "ecran"
# messages du chargeur d'un ESP32 au démarrage : ils ne disent rien du programme
_CHARGEUR = re.compile(r"ets [A-Z][a-z]{2} |rst:0x|configsip:|clk_drv:|mode:|load:0x|entry 0x|ho \d"
                       r"|flash read err|invalid header|waiting for download|csum err")


def identifier(port, attente=2.5):
    """Ce que contient la carte de `port`, sans rien y écrire d'autre que « ? » :
    (GENERIQUE, présentation) ; (AUTRE, premières lignes reçues) : un autre programme
    (le radar…), qu'un téléversement effacerait ; (MUET, []) : rien n'a répondu (carte
    neuve, ou programme silencieux) ; (OCCUPEE, texte) : port pris (le cockpit, un moniteur
    série…) ; (CARTE_ECRAN, présentation) : une carte écran Pepit. Ouvrir le port redémarre un
    Arduino classique : sans conséquence. Un ESP32 ne redémarre pas : s'il ne dit rien, on le
    redémarre et on écoute une seconde fois."""
    import os
    import select
    import time
    from . import reglage_ecran
    from .serial_link import ouvrir_port
    if nano.port_occupe(port):
        return OCCUPEE, tr("ouvert par un autre programme")
    try:
        fd = ouvrir_port(port, nano.VITESSE)
    except OSError as e:
        return OCCUPEE, str(e)
    lignes, tampon = [], b""
    try:
        for tour in range(2):
            if tour:
                reglage_ecran.redemarrer(fd)
            debut, demande = time.monotonic(), False
            while time.monotonic() - debut < attente:
                if not demande and time.monotonic() - debut > attente / 2:
                    demande = True
                    os.write(fd, b"?\n")
                r, _, _ = select.select([fd], [], [], 0.1)
                if not r:
                    continue
                tampon += os.read(fd, 512)
                while b"\n" in tampon:
                    brute, tampon = tampon.split(b"\n", 1)
                    texte = brute.decode("ascii", "replace").strip()
                    accueil = nano.lire_accueil(texte)
                    if accueil is not None:
                        return GENERIQUE, accueil
                    accueil = reglage_ecran.lire_serie(texte)
                    if accueil is not None:
                        return CARTE_ECRAN, accueil
                    if texte and not _CHARGEUR.match(texte) and \
                            sum(c.isprintable() for c in texte) >= len(texte) * 0.8:
                        lignes.append(texte[:80])   # du texte lisible : un vrai programme
            if lignes:
                break
    finally:
        os.close(fd)
    return (AUTRE, lignes[:3]) if lignes else (MUET, [])


def version_fournie(source=SOURCE, projet="pepit_nano"):
    """Version du programme générique fourni avec ce Pepit (lue dans son .ino)."""
    try:
        texte = (Path(source) / f"{projet}.ino").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'const char VERSION\[\]\s*=\s*"([^"]+)"', texte)
    return m.group(1) if m else None


def plus_ancienne(version_carte, version_pepit):
    """La carte a-t-elle un programme plus ancien que celui que Pepit fournit ?"""
    def cle(v):
        return tuple(int(x) for x in re.findall(r"\d+", str(v or "0")))
    return version_pepit is not None and cle(version_carte) < cle(version_pepit)


def _modele(modele):
    return MODELES[modele] if isinstance(modele, str) else modele


def _source(m, source):
    return Path(source) if source is not None else ARDUINO / m.projet


def fichier(modele, compiles=COMPILES, source=None):
    """Le programme compilé pour ce modèle, ou None : d'abord celui de la version publiée
    (firmware/<projet>-<env>.hex|bin), sinon celui de PlatformIO s'il est à jour. Pour un
    ESP32, il faut aussi les fichiers qui l'accompagnent (voir `morceaux`)."""
    m = _modele(modele)
    source = _source(m, source)
    trouve = None
    publie = Path(compiles) / f"{m.projet}-{m.env}{m.extension}"
    build = source / ".pio" / "build" / m.env / f"firmware{m.extension}"
    ino = source / f"{m.projet}.ino"
    if publie.is_file():
        trouve = publie
    elif build.is_file() and ino.is_file() and build.stat().st_mtime >= max(
            f.stat().st_mtime for f in source.glob("*") if f.is_file()):
        trouve = build
    if trouve is not None and m.projet == ECRAN and \
            not all(f is not None and f.is_file() for _adresse, f in morceaux(trouve)):
        return None
    return trouve


def morceaux(programme):
    """[(adresse, fichier)] à écrire dans un ESP32 : chargeur, table des partitions, choix du
    programme à démarrer, programme. La zone des réglages (NVS, 0x9000 à 0xE000) n'y est pas :
    le wifi de la carte survit à une mise à jour."""
    programme = Path(programme)
    if programme.name == "firmware.bin":                 # PlatformIO
        dossier = programme.parent
        noms = dossier / "bootloader.bin", dossier / "partitions.bin", _boot_app0()
    else:                                                # version publiée
        noms = tuple(programme.with_name(f"{programme.stem}-{n}.bin")
                     for n in ("bootloader", "partitions", "boot_app0"))
    return list(zip(("0x1000", "0x8000", "0xe000", "0x10000"), noms + (programme,)))


def _boot_app0():
    paquets = Path.home() / ".platformio" / "packages"
    return next(iter(sorted(paquets.glob(
        "framework-arduinoespressif32*/tools/partitions/boot_app0.bin"))), None)


def commande_compiler(modele, source=None):
    """Commande PlatformIO qui compile le programme (clone de développement), ou None."""
    m = _modele(modele)
    source = _source(m, source)
    pio = shutil.which("pio") or shutil.which("platformio")
    if pio is None:
        candidat = Path.home() / ".platformio" / "penv" / "bin" / "pio"
        pio = str(candidat) if candidat.is_file() else None
    if pio is None or not (source / "platformio.ini").is_file():
        return None
    return [pio, "run", "-d", str(source), "-e", m.env]


def outil_manquant(modele):
    """Texte de ce qu'il faut installer, ou None si l'outil est là."""
    m = _modele(modele)
    if m.outil == "avrdude" and shutil.which("avrdude") is None:
        return tr("avrdude n'est pas installé : sudo apt install avrdude")
    if m.outil == "esptool" and importlib.util.find_spec("esptool") is None:
        return tr("esptool n'est pas installé dans l'environnement de Pepit :"
                  " {python} -m pip install esptool").format(python=sys.executable)
    return None


def commande(modele, port, programme):
    """Commande qui téléverse `programme` sur la carte branchée sur `port` (/dev/ttyUSB0)."""
    m = _modele(modele)
    if m.outil == "avrdude":
        return ["avrdude", "-p", "atmega328p", "-c", "arduino", "-P", str(port),
                "-b", str(m.vitesse), "-D", "-U", f"flash:w:{programme}:i"]
    if m.projet == ECRAN:
        return [sys.executable, "-m", "esptool", "--chip", "esp32", "--port", str(port),
                "--baud", str(m.vitesse), "write-flash",
                *(str(x) for paire in morceaux(programme) for x in paire)]
    return [sys.executable, "-m", "esptool", "--port", str(port), "--baud", str(m.vitesse),
            "write-flash", "0x0", str(programme)]


def ancien_chargeur(sortie):
    """La sortie d'avrdude dit-elle que la carte ne répond pas à 115200 bauds (un clone
    avec l'ancien chargeur, à 57600) ?"""
    return bool(re.search(r"not in sync|stk500_recv|stk500_getsync", sortie))
