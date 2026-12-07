"""Programmer une carte Arduino avec le programme générique Pepit (arduino/pepit_nano/).

Sans Qt : la page Cartes et la page Périphériques lancent la commande rendue ici (dans un
QProcess) et en affichent la sortie.

Les programmes déjà compilés viennent avec chaque version publiée de Pepit (dossier
firmware/, compilé par GitHub Actions). Dans un clone de développement, Pepit prend ce
que PlatformIO a compilé dans arduino/pepit_nano/.pio/build/, ou le compile (`pio`).

Outils : avrdude pour le Nano (paquet Ubuntu : sudo apt install avrdude), esptool pour
la D1 mini (installé avec Pepit, pur Python).
"""

import importlib.util
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ..chemins import PROGRAMME

SOURCE = PROGRAMME / "arduino" / "pepit_nano"
COMPILES = PROGRAMME / "firmware"            # programmes compilés d'une version publiée


@dataclass(frozen=True)
class Modele:
    cle: str            # « nano », « nano_ancien », « d1mini »
    nom: str            # affiché
    env: str            # environnement PlatformIO (platformio.ini)
    extension: str      # .hex (avrdude) ou .bin (esptool)
    outil: str          # « avrdude » ou « esptool »
    vitesse: int        # bauds du téléversement


MODELES = {
    "nano": Modele("nano", "Arduino Nano", "nano", ".hex", "avrdude", 115200),
    "nano_ancien": Modele("nano_ancien", "Arduino Nano, ancien chargeur (clones)",
                          "nano_ancien", ".hex", "avrdude", 57600),
    "d1mini": Modele("d1mini", "Wemos D1 mini (ESP8266)", "d1_mini", ".bin", "esptool", 460800),
}
# carte annoncée par sa présentation (« carte=d1mini ») → modèle proposé
PAR_CARTE = {"nano": "nano", "d1mini": "d1mini"}
# cartes que Pepit reconnaît mais ne sait pas programmer (autre processeur, autre outil) :
# le programme générique s'y téléverse avec l'IDE Arduino
SANS_TELEVERSEMENT = {"2341:0074": "Arduino Nano R4 (processeur Renesas RA4M1)"}


def non_programmable(vid_pid):
    """Texte d'explication si Pepit ne sait pas programmer cette carte, sinon None."""
    nom = SANS_TELEVERSEMENT.get((vid_pid or "").lower())
    if nom is None:
        return None
    return (f"{nom} : Pepit ne sait pas encore la programmer. Ouvrez"
            " arduino/pepit_nano/pepit_nano.ino dans l'IDE Arduino, choisissez cette carte et"
            " téléversez : le programme générique y fonctionne, et Pepit la reconnaît ensuite.")


def version_fournie(source=SOURCE):
    """Version du programme générique fourni avec ce Pepit (lue dans pepit_nano.ino)."""
    try:
        texte = (Path(source) / "pepit_nano.ino").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'const char VERSION\[\]\s*=\s*"([^"]+)"', texte)
    return m.group(1) if m else None


def plus_ancienne(version_carte, version_pepit):
    """La carte a-t-elle un programme plus ancien que celui que Pepit fournit ?"""
    def cle(v):
        return tuple(int(x) for x in re.findall(r"\d+", str(v or "0")))
    return version_pepit is not None and cle(version_carte) < cle(version_pepit)


def fichier(modele, compiles=COMPILES, source=SOURCE):
    """Le programme compilé pour ce modèle, ou None : d'abord celui de la version publiée
    (firmware/pepit_nano-<env>.hex|bin), sinon celui de PlatformIO s'il est à jour."""
    m = MODELES[modele] if isinstance(modele, str) else modele
    publie = Path(compiles) / f"pepit_nano-{m.env}{m.extension}"
    if publie.is_file():
        return publie
    build = Path(source) / ".pio" / "build" / m.env / f"firmware{m.extension}"
    ino = Path(source) / "pepit_nano.ino"
    if build.is_file() and ino.is_file() and build.stat().st_mtime >= max(
            f.stat().st_mtime for f in Path(source).glob("*") if f.is_file()):
        return build
    return None


def commande_compiler(modele, source=SOURCE):
    """Commande PlatformIO qui compile le programme (clone de développement), ou None."""
    pio = shutil.which("pio") or shutil.which("platformio")
    if pio is None:
        candidat = Path.home() / ".platformio" / "penv" / "bin" / "pio"
        pio = str(candidat) if candidat.is_file() else None
    if pio is None or not (Path(source) / "platformio.ini").is_file():
        return None
    m = MODELES[modele] if isinstance(modele, str) else modele
    return [pio, "run", "-d", str(source), "-e", m.env]


def outil_manquant(modele):
    """Texte de ce qu'il faut installer, ou None si l'outil est là."""
    m = MODELES[modele] if isinstance(modele, str) else modele
    if m.outil == "avrdude" and shutil.which("avrdude") is None:
        return "avrdude n'est pas installé : sudo apt install avrdude"
    if m.outil == "esptool" and importlib.util.find_spec("esptool") is None:
        return ("esptool n'est pas installé dans l'environnement de Pepit :"
                f" {sys.executable} -m pip install esptool")
    return None


def commande(modele, port, programme):
    """Commande qui téléverse `programme` sur la carte branchée sur `port` (/dev/ttyUSB0)."""
    m = MODELES[modele] if isinstance(modele, str) else modele
    if m.outil == "avrdude":
        return ["avrdude", "-p", "atmega328p", "-c", "arduino", "-P", str(port),
                "-b", str(m.vitesse), "-D", "-U", f"flash:w:{programme}:i"]
    return [sys.executable, "-m", "esptool", "--port", str(port), "--baud", str(m.vitesse),
            "write-flash", "0x0", str(programme)]


def ancien_chargeur(sortie):
    """La sortie d'avrdude dit-elle que la carte ne répond pas à 115200 bauds (un clone
    avec l'ancien chargeur, à 57600) ?"""
    return bool(re.search(r"not in sync|stk500_recv|stk500_getsync", sortie))
