"""Arduino Nano avec le programme générique Pepit (arduino/pepit_nano/) : la carte ne
connaît pas son montage ; le câblage se règle dans Pepit (page Cartes, assistant).

Protocole, lignes de texte sur le port série (115200 bauds) :
- carte → Pepit : « PEPIT NANO 1 entrees=2-12,14-19 ecran=i2c:27 » au démarrage (et sur
  « ? ») ; « E 0000C » : état des entrées à chaque changement et chaque seconde, bit n =
  broche n actionnée (à la masse) ;
- Pepit → carte : « ? » (se présenter) ; « T0 texte » : ligne 0 ou 1 de l'écran ;
  « L 4 5 14 12 13 16 » : écran branché en direct (sans module I2C), broches RS, E, D4 à D7,
  envoyées à chaque connexion (la carte ne peut pas les deviner) ; elle répond « ECRAN direct »,
  ou « ECRAN i2c » si elle a un module I2C, « ECRAN erreur » pour une broche impossible ;
  « S 0 4 5 » : écran graphique 12864 (ST7920) en série, broches RS, R/W, E ; réponse
  « ECRAN st7920 » ; « O 11 1 » : broche 11 en sortie, à 1 (LED d'un mode) ou 0.

Détection : ouvrir un port série redémarre l'Arduino, et ce n'est peut-être pas un Nano
Pepit (le radar, un autre montage). Le sondeur n'essaie donc que les puces USB des
Arduino, une fois par branchement, sans gêner un port déjà ouvert par Pepit (ouverture
exclusive) ; il écoute la présentation, n'écrit « ? » que si rien n'est venu.
"""

import errno
import os
import re
import select
import threading
import time
from pathlib import Path

from ..langues import tr
from .serial_link import ouvrir_port

VITESSE = 115200
ENTREES = 20                 # entrées numérotées comme les broches : D2 = 2 … A5 = 19
ATTENTE_ACCUEIL = 3.0        # s : démarrage de l'Arduino après l'ouverture du port
DELAI_NOUVEL_ESSAI = 5.0     # s : une carte muette est sondée une seconde fois
# puces USB des Arduino (et de leurs clones) : CH340, CH9102, FTDI, Arduino d'origine
PUCES = {"1a86:7523", "1a86:55d4", "0403:6001", "2341:0043", "2341:0001", "2341:0010",
         "2341:0042", "2a03:0043",
         "2341:0074"}             # Arduino Nano R4 (Renesas RA4M1, USB natif : /dev/ttyACM…)
LIGNE_MAX = 256

# caractères de l'écran (HD44780, jeu A00) : flèches et degré de la ROM ; « ↔ » : caractère
# personnalisé 0 défini par le programme de la carte
CARACTERES = {"→": 0x7E, "←": 0x7F, "°": 0xDF, "↔": 0x00}

# cartes qui font tourner le programme générique (« carte= » de la présentation, « nano »
# par défaut) : nom affiché ; Wemos D1 mini (ESP8266) : entrée n = GPIO n, broches D0 à D8
NOMS = {"nano": "Pepit Nano", "d1mini": "Pepit D1 mini"}
LIBELLES = {"nano": "Arduino Nano", "d1mini": "Wemos D1 mini"}
BROCHES_D1MINI = {16: "D0", 5: "D1", 4: "D2", 0: "D3", 2: "D4", 14: "D5", 12: "D6", 13: "D7",
                  15: "D8"}


def carte_de(nom):
    """Nom affiché (« Pepit D1 mini ») → carte (« d1mini ») ; « nano » par défaut."""
    return next((c for c, n in NOMS.items() if n == nom), "nano")


# écran branché en direct : ses broches, dans l'ordre de la trame « L »
BROCHES_ECRAN = ("rs", "e", "d4", "d5", "d6", "d7")
# écrans pilotés en direct : leurs broches, dans l'ordre de la trame (« L » ou « S »)
#  - hd44780 : LCD 16 × 2 sans module I2C, en 4 bits (RS, E, DB4 à DB7 ; R/W à la masse) ;
#  - st7920 : écran graphique 12864 en série (PSB à la masse) : RS = sélection, R/W =
#    données, E = horloge ; 4 lignes de 16 caractères
TYPES_ECRAN = {"hd44780": ("rs", "e", "d4", "d5", "d6", "d7"), "st7920": ("rs", "rw", "e")}
TRAMES_ECRAN = {"hd44780": b"L", "st7920": b"S"}
LIGNES_ECRAN = {"hd44780": 2, "st7920": 4}
# câblage proposé quand rien n'est encore réglé (celui du programme IOCP pour le Nano)
ECRAN_DEFAUT = {"nano": {"rs": "D12", "e": "D11", "d4": "A0", "d5": "A1", "d6": "A2", "d7": "A3"},
                "d1mini": {"rs": "D2", "e": "D1", "d4": "D5", "d5": "D6", "d6": "D7",
                           "d7": "D0"}}
ST7920_DEFAUT = {"nano": {"type": "st7920", "rs": "D10", "rw": "D11", "e": "D13"},
                 "d1mini": {"type": "st7920", "rs": "D3", "rw": "D2", "e": "D1"}}
# broches possibles pour l'écran (des sorties) : le port série exclu
SORTIES = {"nano": set(range(2, 20)), "d1mini": {0, 2, 4, 5, 12, 13, 14, 15, 16}}


def numero_broche(nom, carte="nano"):
    """Nom de broche → numéro d'entrée : Nano « D2 » → 2, « A0 » → 14 ; D1 mini « D5 » → 14 ;
    « GPIO14 » ou 14 tels quels. ValueError si le nom n'existe pas sur cette carte."""
    if isinstance(nom, int) and not isinstance(nom, bool):
        return nom
    texte = str(nom).strip().upper()
    m = re.fullmatch(r"GPIO(\d+)", texte)
    if m:
        return int(m.group(1))
    if carte == "d1mini":
        for numero, d in BROCHES_D1MINI.items():
            if d == texte:
                return numero
    else:
        m = re.fullmatch(r"([DA])(\d+)", texte)
        if m and (m.group(1) == "D" and int(m.group(2)) <= 13 or
                  m.group(1) == "A" and int(m.group(2)) <= 5):
            return int(m.group(2)) + (14 if m.group(1) == "A" else 0)
    raise ValueError(tr("broche {nom} inconnue sur {carte}").format(
        nom=repr(nom), carte=LIBELLES.get(carte, carte)))


def type_ecran(spec):
    return spec.get("type", "hd44780") if isinstance(spec, dict) else None


def verifier_ecran(spec):
    """Câblage d'un écran en direct (materiel.yaml) : {rs, e, d4, d5, d6, d7} (LCD 16 × 2),
    ou {type: st7920, rs, rw, e} (12864 en série) → erreur en texte, ou None s'il est bien
    formé (les noms se vérifient à la connexion : ils dépendent de la carte)."""
    sorte = type_ecran(spec)
    if sorte not in TYPES_ECRAN:
        return tr("ecran.type : {type} inconnu (connus : {connus})").format(
            type=repr(sorte), connus=", ".join(TYPES_ECRAN))
    broches = TYPES_ECRAN[sorte]
    if set(spec) - {"type"} != set(broches):
        return tr("ecran : il faut les broches {broches}").format(broches=", ".join(broches))
    for cle, nom in spec.items():
        if cle == "type":
            continue
        if not (isinstance(nom, int) and not isinstance(nom, bool) or
                re.fullmatch(r"(?i)(D\d+|A\d|GPIO\d+)", str(nom).strip())):
            return tr("ecran.{cle} : {nom} n'est pas une broche (D2, A0, GPIO14…)").format(
                cle=cle, nom=repr(nom))
    return None


def trame_ecran(spec, carte="nano"):
    """Câblage de l'écran en direct → b"L 4 5 14 12 13 16\n" (16 × 2), b"S 0 4 5\n"
    (12864) ; ValueError si une broche n'existe pas, n'est pas une sortie possible, ou sert
    deux fois."""
    erreur = verifier_ecran(spec)
    if erreur:
        raise ValueError(erreur)
    sorte = type_ecran(spec)
    broches = TYPES_ECRAN[sorte]
    numeros = [numero_broche(spec[cle], carte) for cle in broches]
    for cle, n in zip(broches, numeros):
        if n not in SORTIES.get(carte, SORTIES["nano"]):
            raise ValueError(tr("ecran.{cle} : la broche {broche} ne peut pas piloter l'écran"
                                " sur {carte}").format(cle=cle, broche=nom_broche(n, carte),
                                                        carte=LIBELLES.get(carte, carte)))
    if len(set(numeros)) != len(numeros):
        raise ValueError(tr("ecran : une même broche sert deux fois"))
    return TRAMES_ECRAN[sorte] + b" " + " ".join(map(str, numeros)).encode() + b"\n"


# câblage des écrans en direct, par carte (sa prise USB) : réglé dans la page Cartes, valable
# pour tous les profils ; un « ecran: » dans materiel.yaml passe avant
from ..chemins import reglage  # noqa: E402

FICHIER_ECRANS = reglage("nano.yaml")
_ENTETE = """\
# Écrans LCD branchés en direct (sans module I2C) sur les cartes au programme générique
# Pepit (Nano, D1 mini), écrit par la page Cartes. Par prise USB (« port 1-14 » dans la
# page Cartes) : les broches de l'écran (LCD 16 × 2 : RS, E, D4 à D7 ; « type: st7920 »,
# écran 12864 en série : RS, R/W, E). Pepit les envoie à la carte à chaque connexion.
"""


def charger_ecrans(path=FICHIER_ECRANS):
    """{prise USB: {rs, e, d4…d7}} ; les entrées mal formées sont ignorées."""
    import yaml
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except (FileNotFoundError, OSError):
        return {}
    ecrans = data.get("ecrans") if isinstance(data, dict) else None
    return {str(port): spec for port, spec in (ecrans or {}).items()
            if verifier_ecran(spec) is None}


def enregistrer_ecran(port, spec, path=FICHIER_ECRANS):
    """Câblage de l'écran de la carte branchée sur `port` ; None : plus d'écran en direct."""
    import yaml
    ecrans = charger_ecrans(path)
    if spec is None:
        ecrans.pop(str(port), None)
    else:
        erreur = verifier_ecran(spec)
        if erreur:
            raise ValueError(erreur)
        sorte = type_ecran(spec)
        ecrans[str(port)] = ({"type": sorte} if sorte != "hd44780" else {}) | \
            {cle: spec[cle] for cle in TYPES_ECRAN[sorte]}
    texte = _ENTETE + yaml.safe_dump({"ecrans": ecrans}, allow_unicode=True,
                                     sort_keys=False, default_flow_style=None)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(texte, encoding="utf-8")
    os.replace(tmp, path)


def nom_broche(i, carte="nano"):
    """Entrée i → nom de sa broche : Nano 2 → « D2 », 14 → « A0 » ; D1 mini 14 → « D5 »."""
    if carte == "d1mini":
        return BROCHES_D1MINI.get(i, f"GPIO{i}")
    return f"D{i}" if i < 14 else f"A{i - 14}"


def conseil_broche(i, carte="nano"):
    """Ce qu'il faut savoir d'une broche avant d'y câbler une entrée (bulle de la page Cartes)."""
    nom = nom_broche(i, carte)
    if carte == "d1mini":
        if i == 16:
            return tr("D0 (GPIO16) : pas de tirage interne, pas une entrée")
        if i == 15:
            return tr("D8 (GPIO15) : tirée à la masse sur la carte, pas une entrée")
        if i in (4, 5):
            texte = tr("Entrée {i} = broche {nom} (GPIO{i}) : l'écran I2C s'il y en a un")
        elif i in (0, 2):
            texte = tr("Entrée {i} = broche {nom} (GPIO{i}) : pas à la masse au démarrage")
        else:
            texte = tr("Entrée {i} = broche {nom} (GPIO{i})")
        return texte.format(i=i, nom=nom)
    if i in (0, 1):
        return tr("{nom} : port série, pas une entrée").format(nom=nom)
    if i == 13:
        return tr("D13 : la LED de la carte, pas une entrée")
    return tr("Entrée {i} = broche {nom} (A4, A5 : l'écran I2C s'il y en a un)").format(
        i=i, nom=nom)


def lire_accueil(ligne):
    """« PEPIT NANO 1 entrees=2-12,14-19 ecran=i2c:27 [carte=d1mini] » → {version, entrees,
    ecran, carte} ; None si ce n'est pas la présentation d'un Nano Pepit."""
    m = re.match(r"PEPIT NANO (\S+)(.*)$", ligne.strip())
    if not m:
        return None
    champs = dict(re.findall(r"(\w+)=(\S+)", m.group(2)))
    entrees = []
    for plage in champs.get("entrees", "").split(","):
        if not plage:
            continue
        debut, _, fin = plage.partition("-")
        try:
            entrees += list(range(int(debut), int(fin or debut) + 1))
        except ValueError:
            pass
    return {"version": m.group(1), "entrees": entrees, "ecran": champs.get("ecran", "aucun"),
            "carte": champs.get("carte", "nano")}


def lire_etat(ligne, n=ENTREES):
    """« E 0000C » → [0, 0, 1, 1, 0, …] (n valeurs, 1 = actionnée) ; None si illisible."""
    ligne = ligne.strip()
    if not ligne.startswith("E "):
        return None
    try:
        masque = int(ligne[2:], 16)
    except ValueError:
        return None
    return [(masque >> i) & 1 for i in range(n)]


def trame_ligne(n, texte, largeur=16):
    """Ligne n de l'écran → b"T0 …\\n" : texte complété ou coupé à la largeur, caractères
    de l'écran (flèches, degré), « ? » pour ce qu'il n'a pas."""
    octets = bytearray()
    for c in texte[:largeur].ljust(largeur):
        if c in CARACTERES:
            octets.append(CARACTERES[c])
        elif 32 <= ord(c) < 127:
            octets.append(ord(c))
        else:
            octets.append(ord("?"))
    return b"T%d " % n + bytes(octets) + b"\n"


class NanoPort:
    """Le port série d'un Nano Pepit, pour une carte ouverte (hw/device.py) : lignes lues,
    trames écrites."""

    def __init__(self, path, vitesse=VITESSE):
        self.path = path
        self.fd = ouvrir_port(path, vitesse)          # exclusif : le sondeur ne s'y glisse pas
        self._buf = b""

    def lignes(self, timeout=0.02):
        """Lignes reçues (texte), [] si rien. Lève OSError si la carte est débranchée."""
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return []
        data = os.read(self.fd, 512)
        if not data:
            raise OSError(tr("carte débranchée"))
        self._buf += data
        out = []
        while b"\n" in self._buf:
            raw, self._buf = self._buf.split(b"\n", 1)
            out.append(raw.rstrip(b"\r").decode("ascii", "replace"))
        if len(self._buf) > LIGNE_MAX:
            self._buf = b""
        return out

    def write(self, data):
        data = bytes(data)
        while data:
            _, w, _ = select.select([], [self.fd], [], 0.5)
            if not w:
                raise OSError(tr("la carte ne lit plus"))
            data = data[os.write(self.fd, data):]
        return True

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def port_occupe(path):
    """Un autre programme (téléversement, moniteur série…) a-t-il ce port ouvert ? Seuls
    les programmes de l'utilisateur sont visibles, c'est le cas qui compte (PlatformIO)."""
    try:
        cible = os.path.realpath(path)
        pids = [p for p in os.listdir("/proc") if p.isdigit() and int(p) != os.getpid()]
    except OSError:
        return False
    for pid in pids:
        try:
            for fd in os.listdir(f"/proc/{pid}/fd"):
                if os.readlink(f"/proc/{pid}/fd/{fd}") == cible:
                    return True
        except OSError:
            continue
    return False


def sonder(path, attente=ATTENTE_ACCUEIL, vitesse=VITESSE):
    """Ouvre le port, écoute la présentation ; demande « ? » à mi-temps si rien n'est venu
    (carte qui ne redémarre pas à l'ouverture). Rend la présentation lue, ou None.
    Lève OSError si le port ne s'ouvre pas (occupé : EBUSY, interdit : EACCES), ou s'il est
    déjà ouvert par un autre programme (un téléversement en cours : ne pas s'y mêler)."""
    if port_occupe(path):
        raise OSError(errno.EBUSY, tr("{port} : ouvert par un autre programme").format(port=path))
    port = NanoPort(path, vitesse)
    try:
        debut, demandes = time.monotonic(), 0
        while time.monotonic() - debut < attente:
            for ligne in port.lignes(0.05):
                accueil = lire_accueil(ligne)
                if accueil is not None:
                    return accueil
            # « ? » au tiers puis aux deux tiers de l'attente : une carte qui démarrait
            # encore à la première question (D1 mini tout juste branchée) répond à la seconde
            if demandes < 2 and time.monotonic() - debut > attente * (demandes + 1) / 3:
                demandes += 1
                port.write(b"?\n")
        return None
    finally:
        port.close()


class Sondeur:
    """Nano Pepit branchés : chaque port série d'une puce d'Arduino est sondé une fois par
    branchement, dans un fil (le sondage prend quelques secondes). `trouves()` rend ceux
    qui ont répondu ; `sur_nouveau` est appelé (depuis le fil) quand un Nano apparaît."""

    def __init__(self, lister=None, sonde=sonder):
        if lister is None:
            from . import usb
            lister = usb.scan
        self._lister, self._sonde = lister, sonde
        self.sur_nouveau = None
        self._oui = {}            # clé → (UsbDevice, nœud, présentation)
        self._non = set()         # clés sondées sans réponse (pas un Nano Pepit)
        self._muettes = {}        # clé → heure du nouvel essai (une seule fois)
        self._en_cours = set()
        self._lock = threading.Lock()

    @staticmethod
    def _cle(d, noeud):
        return (d.vid_pid, d.port, d.serial, noeud)

    def trouves(self):
        """[(UsbDevice, nœud /dev/tty…, présentation)] des Nano Pepit branchés ; lance le
        sondage des ports pas encore essayés."""
        presents = {}
        for d in self._lister():
            if d.vid_pid in PUCES:
                for n in d.nodes:
                    if n.kind == "serie":
                        presents[self._cle(d, n.path)] = (d, n.path)
        with self._lock:
            for cle in list(self._oui):            # débranchés : oubliés (resondés au retour)
                if cle not in presents:
                    del self._oui[cle]
            self._non &= set(presents)
            maintenant = time.monotonic()
            for cle, quand in list(self._muettes.items()):
                if cle not in presents:
                    del self._muettes[cle]
                elif quand is not None and maintenant >= quand and cle in self._non:
                    self._non.discard(cle)              # second et dernier essai
                    self._muettes[cle] = None
            a_sonder = [c for c in presents
                        if c not in self._oui and c not in self._non and c not in self._en_cours]
            self._en_cours.update(a_sonder)
            out = list(self._oui.values())
        for cle in a_sonder:
            d, noeud = presents[cle]
            threading.Thread(target=self._essayer, args=(cle, d, noeud), daemon=True,
                             name=f"sondage {noeud}").start()
        return out

    def attendre(self, delai):
        """Attend la fin des sondages en cours (au plus `delai` s)."""
        fin = time.monotonic() + delai
        while time.monotonic() < fin:
            with self._lock:
                if not self._en_cours:
                    return
            time.sleep(0.05)

    def resonder(self):
        """Toutes les cartes qui n'ont pas répondu sont à sonder de nouveau (bouton
        « Actualiser » de la page Cartes)."""
        with self._lock:
            self._non.clear()
            self._muettes.clear()

    def oublier(self, noeud):
        """Ce port est à resonder (carte reprogrammée, accès autorisé…)."""
        with self._lock:
            self._non = {c for c in self._non if c[3] != noeud}
            self._oui = {c: v for c, v in self._oui.items() if c[3] != noeud}

    def _essayer(self, cle, d, noeud):
        try:
            accueil = self._sonde(noeud)
        except OSError as e:
            accueil = None
            # accès refusé, ou port occupé (téléversement en cours) : réessayé plus tard
            if e.errno in (errno.EACCES, errno.EPERM, errno.EBUSY):
                with self._lock:
                    self._en_cours.discard(cle)
                return
        with self._lock:
            self._en_cours.discard(cle)
            if accueil is None:
                self._non.add(cle)                     # pas un Nano Pepit, ou muette
                if cle not in self._muettes:           # elle démarrait peut-être : un
                    self._muettes[cle] = time.monotonic() + DELAI_NOUVEL_ESSAI   # autre essai
                return
            self._oui[cle] = (d, noeud, accueil)
        if self.sur_nouveau is not None:
            self.sur_nouveau()


SONDEUR = None


def sondeur():
    """Le sondeur commun (créé au premier appel)."""
    global SONDEUR
    if SONDEUR is None:
        SONDEUR = Sondeur()
    return SONDEUR
