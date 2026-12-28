"""Chargement et validation de la configuration du cockpit.

Deux formes :
- un fichier unique (cartes + instruments + liaison simulateur) ;
- un dossier d'avion (ex. config/avions/b738-laminar/) : chaque fichier .yaml du dossier
  apporte des instruments (et éventuellement `sim:` ou `fonctions:`), et les cartes
  viennent du fichier `materiel.yaml` trouvé dans le dossier ou l'un de ses parents.
  Seules les cartes utilisées par les instruments sont ouvertes.

Les noms logiques de fonctions (« fonction: transpondeur.code ») sont résolus avec le
dictionnaire du simulateur (config/dictionnaire/xplane.yaml) complété par les sections
`fonctions:` du profil : voir logic/dictionary.py.
"""

import os
import re
from dataclasses import dataclass, field

import yaml

MATERIEL = "materiel.yaml"

from ..hw import ecran_reseau, fdbus, mcp, miroirs, nano, usbfmc
from ..langues import tr
from ..hw.cards import KNOWN, canonique, classify
from . import controls
from . import format as fmt
from .cadrans import CadranError, Catalogue
from .dictionary import Dictionary, DictionaryError, load_base


@dataclass
class CardSpec:
    id: str
    product: str
    usb_port: str = None
    tcp_port: int = None      # carte réseau IOCP : port d'écoute (8092 par défaut)
    usb: str = None           # carte série : VID:PID de sa puce USB (« 1a86:7523 »)
    vitesse: int = 115200     # carte série : bauds
    ecran: dict = None        # Nano Pepit : écran LCD en direct, broches {rs, e, d4…d7} ;
                              # PEPIT-ECRAN : {definition: (largeur, hauteur), rond: bool}
    programme: str = None     # carte wifi qui dessine elle-même : son programme (arduino/),
                              # dont Pepit copie l'écran pour l'aperçu (hw/miroirs)


@dataclass
class Instrument:
    id: str
    label: str
    card: str
    controls: dict = field(default_factory=dict)   # nom -> Control


@dataclass
class Cockpit:
    cards: dict
    instruments: dict
    sim: dict = None          # ex. {"type": "xplane", "host": "127.0.0.1", "port": 49000}
    dictionary: Dictionary = None   # fonctions connues (base du simulateur + profil)
    cadrans: Catalogue = None       # cadrans dessinés connus (fournis + profil)


class ConfigError(ValueError):
    """Erreur d'un profil. `fichier` : le fichier en cause quand on le sait (chemin
    absolu), `ligne` : sa ligne (1 = la première) ; la fenêtre propose de l'ouvrir. `noms` :
    les clés emboîtées qui y mènent, pour l'éditeur (son texte n'est pas sur le disque)."""

    noms = ()

    def __init__(self, message, fichier=None, ligne=None):
        super().__init__(message)
        self.fichier, self.ligne = fichier, ligne


def _situer(e, fichier, *noms):
    """Donne à l'erreur `e` son fichier (s'il lui manque) et, si on la trouve, la ligne où
    commence le dernier des `noms` emboîtés (instrument, puis commande)."""
    if e.fichier is None and fichier:
        e.fichier, e.noms = os.path.abspath(fichier), noms
        if e.ligne is None and noms:
            e.ligne = _ligne_de(e.fichier, noms)
    return e


def _ligne_de(fichier, noms):
    """Ligne (1 = la première) de la clé `noms[-1]`, cherchée après celles de `noms[:-1]`."""
    try:
        with open(fichier, encoding="utf-8") as f:
            lignes = f.read().splitlines()
    except OSError:
        return None
    n, trouvee = 0, None
    for nom in noms:
        motif = re.compile(rf"^\s*{re.escape(str(nom))}\s*:")
        for k in range(n, len(lignes)):
            if motif.match(lignes[k]):
                n, trouvee = k + 1, k + 1
                break
        else:
            return trouvee
    return trouvee


# le chargeur en C (libyaml) quand il est là : 5 à 10 fois plus rapide sur un gros profil
_CHARGEUR = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _read(path, textes=None):
    """Un fichier de profil, avec les noms du code (logic/format.py). `textes` : voir load."""
    text = (textes or {}).get(os.path.abspath(path))
    if text is None:
        with open(path) as f:
            text = f.read()
    for n, line in enumerate(text.splitlines(), 1):
        if line[:len(line) - len(line.lstrip())].count("\t"):
            raise ConfigError(tr("{fichier}, ligne {n} : tabulation dans l'indentation ;"
                                 " YAML n'accepte que des espaces").format(fichier=path, n=n),
                              os.path.abspath(path), n)
    try:
        data = yaml.load(text, Loader=_CHARGEUR) or {}
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        probleme = getattr(e, 'problem', e)
        texte = (tr("{fichier}, ligne {n} : YAML invalide ({probleme})").format(
                     fichier=path, n=mark.line + 1, probleme=probleme) if mark else
                 tr("{fichier} : YAML invalide ({probleme})").format(fichier=path, probleme=probleme))
        raise ConfigError(texte, os.path.abspath(path), mark.line + 1 if mark else None) from None
    if not isinstance(data, dict):
        raise ConfigError(tr("{fichier} : le fichier doit contenir des sections (cartes,"
                             " instruments…)").format(fichier=path), os.path.abspath(path))
    try:
        return fmt.lire(data)
    except fmt.FormatError as e:
        texte = str(e)
        if "format" not in data:                # d'avant le format 1, et pas converti
            texte += tr(". Profil d'une ancienne version ? « pepit convertir {fichier} » le met"
                        " à jour.").format(fichier=_court(path))
        raise _situer(ConfigError(texte), path, *e.noms) from None


def _court(chemin):
    """Chemin lisible : relatif au dossier courant (les réglages) s'il y est."""
    try:
        rel = os.path.relpath(chemin)
    except ValueError:
        return chemin
    return chemin if rel.startswith("..") else rel


def find_materiel(folder):
    """materiel.yaml du dossier ou du plus proche parent ; None s'il n'y en a pas."""
    folder = os.path.abspath(folder)
    while True:
        candidate = os.path.join(folder, MATERIEL)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def load(path, textes=None):
    """`textes` : {chemin absolu: texte} de fichiers en cours d'écriture dans l'éditeur, lus à
    la place de ce qui est sur le disque."""
    if not os.path.isdir(path):
        return parse(_read(path, textes))
    materiel = find_materiel(path)
    if materiel is None:
        raise ConfigError(tr("{dossier} : aucun {fichier} dans ce dossier ni au-dessus").format(
            dossier=path, fichier=MATERIEL))
    data = {"cards": dict(_read(materiel, textes).get("cards") or {}), "instruments": {}, "fonctions": {},
            "_materiel": materiel, "_instruments_origine": {}, "_dossier": path}
    files = sorted(f for f in os.listdir(path) if f.endswith((".yaml", ".yml")) and f != MATERIEL)
    if not files:
        raise ConfigError(tr("{dossier} : aucun fichier .yaml d'instruments").format(dossier=path))
    for name in files:
        try:
            _lire_partie(data, path, name, textes)
        except ConfigError as e:
            raise _situer(e, os.path.join(path, name))
    used = {spec.get("card") for spec in data["instruments"].values()}
    data["_cartes_declarees"] = sorted(data["cards"])      # pour le message d'erreur
    data["cards"] = {cid: c for cid, c in data["cards"].items() if cid in used}
    return parse(data)


def _lire_partie(data, path, name, textes=None):
    """Un fichier d'instruments du dossier d'un profil, ajouté à `data`."""
    part = _read(os.path.join(path, name), textes)
    for iid, spec in (part.get("instruments") or {}).items():
        if iid in data["instruments"]:
            raise ConfigError(tr("{fichier} : instrument « {instrument} » déjà défini dans un"
                                 " autre fichier").format(fichier=name, instrument=iid))
        data["instruments"][iid] = spec
        data["_instruments_origine"][iid] = name
    data["cards"].update(part.get("cards") or {})      # carte propre à cet avion
    for fname, entry in (part.get("fonctions") or {}).items():
        if fname in data["fonctions"]:
            raise ConfigError(tr("{fichier} : fonction « {fonction} » déjà définie dans un"
                                 " autre fichier").format(fichier=name, fonction=fname))
        data["fonctions"][fname] = entry
        data.setdefault("_fonctions_origine", {})[fname] = \
            f"{os.path.basename(os.path.abspath(path))}/{name}"
    for nom, entree in (part.get("cadrans") or {}).items():
        if nom in data.setdefault("cadrans", {}):
            raise ConfigError(tr("{fichier} : cadran « {cadran} » déjà défini dans un"
                                 " autre fichier").format(fichier=name, cadran=nom))
        data["cadrans"][nom] = entree
        data.setdefault("_cadrans_origine", {})[nom] = \
            f"{os.path.basename(os.path.abspath(path))}/{name}"
    if "sim" in part:
        if "sim" in data:
            raise ConfigError(tr("{fichier} : section sim déjà définie dans un autre"
                                 " fichier").format(fichier=name))
        data["sim"] = part["sim"]
        data["_sim_origine"] = name
    for cid in part.get("cards") or {}:
        data.setdefault("_cartes_origine", {})[cid] = name


def _ecran_carte(cid, ecran):
    """`ecran` d'une carte PEPIT-ECRAN (facultatif : la carte dit elle-même sa définition
    en se connectant ; ceci sert à l'aperçu avant)."""
    ecran = {} if ecran is None else ecran
    d = ecran.get("definition", ecran_reseau.DEFINITION) if isinstance(ecran, dict) else None
    if not isinstance(ecran, dict) or set(ecran) - {"definition", "rond"} \
            or not isinstance(d, (list, tuple)) or len(d) != 2 \
            or not all(type(n) is int and 0 < n <= ecran_reseau.COTE_MAX for n in d) \
            or not isinstance(ecran.get("rond", False), bool):
        raise ConfigError(tr("carte {carte} : ecran = {{definition: [largeur, hauteur],"
                             " rond: true ou false}}").format(carte=cid))
    return {"definition": tuple(d), "rond": ecran.get("rond", False)}


def parse(data, calibrations=None):
    """`data` : les sections d'un profil, avec les noms du code (format.lire). `calibrations` : jauges FDBUS {(adresse, sortie): Calibration} ; par défaut lues
    dans config/fdbus.yaml (réglées dans le banc de test), seulement si une jauge en a besoin."""
    products = {p for c in KNOWN for p in c.products}
    cards = {}
    for cid, spec in (data.get("cards") or {}).items():
        try:
            if spec.get("product") not in products:
                raise ConfigError(tr("carte {carte} : produit {produit} inconnu (connus :"
                                     " {connus})").format(carte=cid, produit=repr(spec.get('product')),
                                                         connus=sorted(products)))
            spec = dict(spec, product=canonique(spec["product"]))      # PEPIT-NANO : ancien nom
            if spec["product"] in ("SERIE", "IOCP-USB") and not spec.get("usb"):
                raise ConfigError(tr("carte {carte} : une carte série demande « usb: VID:PID »"
                                     " (puce USB)").format(carte=cid))
            ecran = spec.get("ecran")
            if spec["product"] == "PEPIT-ECRAN":
                ecran = _ecran_carte(cid, ecran)
            elif ecran is not None:
                if spec["product"] != "PEPIT-GENERIQUE":
                    raise ConfigError(tr("carte {carte} : « ecran » est pour une carte"
                                         " PEPIT-GENERIQUE (programme générique Pepit)").format(carte=cid))
                erreur = nano.verifier_ecran(ecran)
                if erreur:
                    raise ConfigError(tr("carte {carte} : {erreur}").format(carte=cid, erreur=erreur))
            programme = spec.get("programme")
            if programme is not None and programme not in miroirs.PROGRAMMES:
                raise ConfigError(tr("carte {carte} : programme {programme} inconnu (connus :"
                                     " {connus})").format(carte=cid, programme=repr(programme),
                                                         connus=", ".join(miroirs.PROGRAMMES)))
            cards[cid] = CardSpec(cid, spec["product"], spec.get("usb_port"),
                                  int(spec["port"]) if spec.get("port") is not None else None,
                                  str(spec["usb"]).lower() if spec.get("usb") else None,
                                  int(spec.get("vitesse", 115200)), ecran, programme)
        except ConfigError as e:
            origine = (data.get("_cartes_origine") or {}).get(cid)
            raise _situer(e, os.path.join(data["_dossier"], origine) if origine and
                          data.get("_dossier") else data.get("_materiel"), "cartes", cid)
    dictionary = _dictionary(data)
    catalogue = None                        # lu au premier besoin (une planche)
    instruments = {}
    for iid, spec in (data.get("instruments") or {}).items():
        commande = None                     # celle en cours : sa ligne dans le fichier
        try:
            card = spec.get("card")
            if card not in cards:
                fichier = (data.get("_instruments_origine") or {}).get(iid)
                materiel = data.get("_materiel")
                declarees = ", ".join(data.get("_cartes_declarees") or sorted(cards)) or tr("aucune")
                if materiel:
                    texte = tr("instrument {instrument} : carte {carte} non déclarée. Cartes"
                               " déclarées : {declarees} (section « cartes » de {fichier}). Le nom"
                               " après « carte: » doit être l'une d'elles.").format(
                        instrument=iid, carte=repr(card), declarees=declarees,
                        fichier=_court(materiel))
                else:
                    texte = tr("instrument {instrument} : carte {carte} non déclarée. Cartes"
                               " déclarées : {declarees}. Le nom après « carte: » doit être l'une"
                               " d'elles.").format(instrument=iid, carte=repr(card),
                                                    declarees=declarees)
                raise ConfigError((f"{fichier}, " if fichier else "") + texte)
            ctrls = {}
            used = {}
            for name, cspec in _developper(iid, spec.get("controls") or {}).items():
                commande = name.split(".")[0]      # « boitier.enc2_radio » : le boîtier
                try:
                    cspec = dictionary.resolve(cspec, f"{iid}.{name}")
                    if cspec.get("type") == "planche":
                        if catalogue is None:
                            catalogue = _catalogue(data)
                        cspec = dict(cspec, cadrans=_poser(catalogue, cspec.get("cadrans"),
                                                           dictionary, f"{iid}.{name}"))
                        if isinstance(cspec.get("eclairage"), dict):     # fonctions → datarefs
                            cspec["eclairage"] = {
                                k: v if k == "seuil" else
                                catalogue.brancher(v, dictionary, f"{iid}.{name}.eclairage.{k}")
                                for k, v in cspec["eclairage"].items()}
                    ctrl = controls.make(name, cspec)
                except (DictionaryError, CadranError) as e:
                    raise ConfigError(str(e)) from None
                except (TypeError, ValueError) as e:
                    raise ConfigError(f"{iid}.{name} : {e}") from None
                out = classify(cards[card].product).out_protocol
                if ctrl.display is not None and (out != "mcp" or ctrl.display not in mcp.DISPLAYS):
                    raise ConfigError(
                        tr("{commande} : afficheur {nom} inconnu sur cette carte (connus :"
                           " {connus})").format(commande=f"{iid}.{name}", nom=repr(ctrl.display),
                                                connus=", ".join(mcp.DISPLAYS)) if out == "mcp" else
                        tr("{commande} : afficheur {nom} inconnu sur cette carte").format(
                            commande=f"{iid}.{name}", nom=repr(ctrl.display)))
                if hasattr(ctrl, "radio_display") and out != "radio_airbus":
                    raise ConfigError(tr("{commande} : {type} demande une radio OpenCockpits"
                                         " Airbus").format(commande=f"{iid}.{name}", type=fmt.nom_type(ctrl.type)))
                if hasattr(ctrl, "led_states"):
                    names = {"mcp": mcp.LEDS, "usbfmc": usbfmc.LEDS}.get(out)
                    if names is None:
                        raise ConfigError(tr("{commande} : {type} demande une carte à voyants"
                                             " (MCP, CDU)").format(commande=f"{iid}.{name}",
                                                                   type=fmt.nom_type(ctrl.type)))
                    bad = sorted(set(ctrl.led_states()) - set(names))
                    if bad:
                        raise ConfigError(tr("{commande} : voyants inconnus {voyants} (connus :"
                                             " {connus})").format(commande=f"{iid}.{name}", voyants=bad,
                                                                  connus=", ".join(names)))
                if hasattr(ctrl, "resolve"):
                    if out != "fdbus":
                        raise ConfigError(tr("{commande} : une jauge demande la carte EFDE"
                                             " FDBUS").format(commande=f"{iid}.{name}"))
                    if calibrations is None:
                        calibrations = fdbus.load_calibrations()
                    try:
                        ctrl.resolve(calibrations)
                    except ValueError as e:
                        raise ConfigError(f"{iid}.{name} : {e}") from None
                if getattr(ctrl, "ecran", False) and classify(cards[card].product).protocol not in (
                        "ecran", "web", "ecran_reseau"):
                    raise ConfigError(tr("{commande} : {type} se dessine sur un écran du PC"
                                         " (carte « produit: ECRAN »), une tablette (« produit:"
                                         " WEB ») ou une carte ESP32 (« produit: PEPIT-ECRAN »)").format(commande=f"{iid}.{name}", type=fmt.nom_type(ctrl.type)))
                if ctrl.type.startswith("iocp_") and \
                        classify(cards[card].product).protocol not in ("iocp", "iocp_serie"):
                    raise ConfigError(tr("{commande} : {type} demande une carte IOCP"
                                         " (« produit: IOCP » en wifi, « produit: IOCP-USB » par le"
                                         " câble)").format(commande=f"{iid}.{name}", type=fmt.nom_type(ctrl.type)))
                if ctrl.type == "lcd_text" and out != "nano_lcd":
                    raise ConfigError(tr("{commande} : ecran_lcd demande l'écran d'une carte au"
                                         " programme générique Pepit (« produit: PEPIT-GENERIQUE »)")
                                      .format(commande=f"{iid}.{name}"))
                if hasattr(ctrl, "on_key") and out != "usbfmc":
                    raise ConfigError(tr("{commande} : {type} demande un clavier (CDU)").format(
                        commande=f"{iid}.{name}", type=fmt.nom_type(ctrl.type)))
                if ctrl.led is not None and (out != "mcp" or ctrl.led not in mcp.LEDS):
                    raise ConfigError(
                        tr("{commande} : voyant {nom} inconnu sur cette carte (connus :"
                           " {connus})").format(commande=f"{iid}.{name}", nom=repr(ctrl.led),
                                                connus=", ".join(mcp.LEDS)) if out == "mcp" else
                        tr("{commande} : voyant {nom} inconnu sur cette carte").format(
                            commande=f"{iid}.{name}", nom=repr(ctrl.led)))
                for i in ctrl.indexes:
                    quand = _modes_de(ctrl, i)              # None : dans tous les modes
                    for autre, quand_autre in used.get(i, ()):
                        if quand is None or quand_autre is None or quand & quand_autre:
                            if quand is None or quand_autre is None:
                                texte = tr("{commande} : entrée {entree} déjà utilisée par"
                                           " {autre}").format(commande=f"{iid}.{name}", entree=i,
                                                              autre=autre)
                            else:
                                texte = tr("{commande} : entrée {entree} déjà utilisée par {autre}"
                                           " (en mode {modes})").format(
                                    commande=f"{iid}.{name}", entree=i, autre=autre,
                                    modes=", ".join(sorted(quand & quand_autre)))
                            raise ConfigError(texte)
                    used.setdefault(i, []).append((name, quand))
                ctrls[name] = ctrl
            for name, ctrl in ctrls.items():
                commande = name
                src = getattr(ctrl, "altitude_from", None)
                if src is not None:
                    if src not in ctrls or not isinstance(ctrls[src], controls.Encoder):
                        raise ConfigError(tr("{commande} : altitude_de {source} n'est pas un"
                                             " encodeur de cet instrument").format(
                            commande=f"{iid}.{name}", source=repr(src)))
                    ctrl.altitude_control = ctrls[src]
            instruments[iid] = Instrument(iid, spec.get("label", iid), card, ctrls)
        except ConfigError as e:
            origine = (data.get("_instruments_origine") or {}).get(iid)
            if origine and data.get("_dossier"):
                noms = ("instruments", iid) + (("commandes", commande) if commande else ())
                raise _situer(e, os.path.join(data["_dossier"], origine), *noms)
            raise
    _relier_modes(instruments)
    sim = data.get("sim")
    if sim is not None:
        sim = dict(sim)
        if not isinstance(sim, dict) or sim.get("type", "xplane") != "xplane":
            origine = data.get("_sim_origine")
            raise _situer(ConfigError(tr("sim : seul « type: xplane » est pris en charge")),
                          os.path.join(data["_dossier"], origine)
                          if origine and data.get("_dossier") else None, "sim")
        sim = {"type": "xplane", "host": sim.get("host", "127.0.0.1"),
               "port": int(sim.get("port", 49000)),
               "web_port": int(sim.get("web_port", 8086)),     # API web (X-Plane 12.1.1+)
               "aircraft": aircraft_codes(sim.get("avion"))}   # profil choisi selon l'avion
    if catalogue is None and data.get("cadrans"):
        catalogue = _catalogue(data)        # cadrans propres à l'avion : vérifiés aussi
    return Cockpit(cards, instruments, sim, dictionary, catalogue)


def _developper(iid, controls_spec):
    """Un « type: boitier » (logic/boitier.py) devient ses commandes ordinaires (modes,
    encodeurs, poussoirs, écran), nommées « boitier.enc2_radio »… à sa place."""
    from .boitier import BoitierError, developper
    out = {}
    for name, cspec in controls_spec.items():
        if isinstance(cspec, dict) and cspec.get("type") == "boitier":
            try:
                for sous, s in developper(name, cspec).items():
                    out[f"{name}.{sous}"] = s
            except BoitierError as e:
                raise ConfigError(f"{iid}.{e}") from None
        else:
            out[name] = cspec
    return out


def _modes_de(ctrl, i):
    """Modes où la commande lit l'entrée i : None (tous), ou un ensemble de noms. La commande
    « modes » ne lit une entrée que dans les modes où elle sert à changer de mode."""
    if ctrl.type == "modes":
        return {m for m in ctrl.modes if i in ctrl.entrees_du_mode(m)}
    return set(ctrl.modes_actifs) if ctrl.modes_actifs else None


def _relier_modes(instruments):
    """Chaque commande qui déclare un mode (« mode: pilote »), ou un écran aux lignes par
    mode, est reliée à la commande « modes » de sa carte (une seule par carte)."""
    par_carte = {}
    for inst in instruments.values():
        for name, c in inst.controls.items():
            if c.type == "modes":
                if inst.card in par_carte:
                    raise ConfigError(tr("{commande} : la carte {carte} a déjà ses modes"
                                         " ({autre})").format(commande=f"{inst.id}.{name}",
                                                              carte=inst.card,
                                                              autre=par_carte[inst.card][0]))
                par_carte[inst.card] = (f"{inst.id}.{name}", c)
    for inst in instruments.values():
        for name, c in inst.controls.items():
            voulus = set(c.modes_actifs or ())
            voulus |= set(getattr(c, "par_mode", None) or ())
            if not voulus:
                continue
            if inst.card not in par_carte:
                raise ConfigError(tr("{commande} : « mode » demande une commande « type: modes »"
                                     " sur la carte {carte}").format(commande=f"{inst.id}.{name}",
                                                                     carte=inst.card))
            qui, src = par_carte[inst.card]
            inconnus = sorted(voulus - set(src.modes))
            if inconnus:
                raise ConfigError(tr("{commande} : mode inconnu {inconnus} (modes de {qui} :"
                                     " {modes})").format(commande=f"{inst.id}.{name}",
                                                         inconnus=", ".join(inconnus), qui=qui,
                                                         modes=", ".join(src.modes)))
            c.mode_source = src


def aircraft_codes(value):
    """`avion: B462` ou `avion: [B461, B462]` → ("B462",) : codes OACI de l'avion du profil."""
    if value is None:
        return ()
    codes = [value] if isinstance(value, str) else value
    if not isinstance(codes, (list, tuple)) or not all(
            isinstance(c, str) and re.fullmatch(r"[A-Za-z0-9]{2,4}", c) for c in codes):
        raise ConfigError(tr("sim.avion : code(s) OACI attendu(s) (ex. B462), pas {valeur}")
                          .format(valeur=repr(value)))
    return tuple(c.upper() for c in codes)


def _catalogue(data):
    """Catalogue des cadrans : ceux fournis (config/cadrans/), puis sections `cadrans:`."""
    try:
        catalogue = Catalogue.fourni()
        origine = data.get("_cadrans_origine", {})
        for nom, entree in (data.get("cadrans") or {}).items():
            catalogue.extend({nom: entree}, origine.get(nom, "configuration"),
                             data.get("_dossier"))      # ses SVG : dans le dossier de l'avion
    except CadranError as e:
        raise ConfigError(str(e)) from None
    return catalogue


def _poser(catalogue, cadrans, dictionary, where):
    """La section « cadrans » d'une planche → [cadrans.Pose]."""
    if not isinstance(cadrans, dict) or not cadrans:
        raise CadranError(tr("{ou} : cadrans: {{nom: {{cadran: <nom au catalogue>,"
                             " position: [x, y]}}, au moins un").format(ou=where))
    return [catalogue.poser(nom, spec, dictionary, f"{where}.cadrans.{nom}")
            for nom, spec in cadrans.items()]


def _dictionary(data):
    """Dictionnaire des fonctions : base du simulateur déclaré, puis sections `fonctions:`."""
    sim = data.get("sim")
    simulator = sim.get("type", "xplane") if isinstance(sim, dict) else None
    try:
        dictionary = Dictionary()
        if simulator:
            base = load_base(simulator)
            dictionary.extend(base, f"dictionnaire/{simulator}.yaml")
        origin = data.get("_fonctions_origine", {})
        for fname, entry in (data.get("fonctions") or {}).items():
            dictionary.extend({fname: entry}, origin.get(fname, "configuration"))
    except DictionaryError as e:
        raise ConfigError(str(e)) from None
    return dictionary
