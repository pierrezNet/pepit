"""Ce qu'une IA peut demander à Pepit : les outils du serveur MCP (pepit/serveur_mcp.py).

Chaque outil rend un texte (YAML pour les listes). Les fautes d'un profil sont celles de
l'éditeur (logic/edition.py), la recherche celle de l'assistant (logic/catalogue.py).

Ce que ces outils ne font pas, exprès : envoyer quoi que ce soit à X-Plane, y lire la
valeur d'un dataref (un relevé en masse peut faire planter un avion), allumer une sortie
d'une carte. Un seul écrit, `ecrire` : un fichier de profil, sans faute, sur la version que
l'IA a lue, l'original gardé dans config/sauvegardes.
"""

import hashlib
import os
import re
import time
from pathlib import Path

import yaml

from .. import __version__, langues
from ..chemins import CONFIG, PROGRAMME
from ..hw.cards import canonique
from ..langues import N_, tr
from ..sim import xplane_catalog
from . import assign, config, conversion, diff, edition, fichiers, profiles
from . import format as fmt
from .assistant import Proposition
from .cadrans import CadranError
from .catalogue import AVION, COMMANDE, DATAREF, FONCTION, PEPIT, XPLANE, Catalogue, sans_accents
from .dictionary import Dictionary, load_base

DOCS = PROGRAMME / "docs"
PAGES = {                                    # outil « documentation » : nom → page du site
    "organisation": "configuration/index", "types": "configuration/types",
    "dictionnaire": "configuration/dictionnaire", "cadrans": "configuration/cadrans",
    "lexique": "configuration/lexique", "migration": "configuration/migration",
    "cartes": "materiel/cartes", "cartes-wifi": "materiel/cartes-wifi"}
PAGE_ENTIERE = 9000                          # caractères ; au-delà, on choisit une section
TEXTE_MAX = 500_000
CATALOGUE_GARDE = 120                        # s avant de relire la liste d'X-Plane
SECONDES = 20
SECONDES_MAX = 45                            # les IA abandonnent un outil trop long
SORTES = (FONCTION, COMMANDE, DATAREF)
ORIGINES = {"pepit": PEPIT, "avion": AVION, "xplane": XPLANE}


class OutilErreur(Exception):
    """L'outil n'a pas pu répondre ; le message est pour l'IA (et l'utilisateur)."""


def _texte(description, **plus):
    return {"type": "string", "description": description, **plus}


PROFIL = _texte(N_("Nom du profil (« bae146-jf »). Sans lui : celui que Pepit a chargé."))
FICHIER = _texte(N_("Nom du fichier dans le profil (« radio.yaml »), ou « materiel.yaml »."))
CONTENU = _texte(N_("Le texte complet du fichier, commentaires compris."))

# (nom, titre, description, paramètres, obligatoires) ; traduits par decrire()
OUTILS = (
    ("etat", N_("État de Pepit"), N_(
        "Point de départ : version de Pepit, profil chargé, avion chargé dans X-Plane, liste"
        " des profils."), {}, ()),
    ("cartes", N_("Cartes du cockpit"), N_(
        "Les cartes branchées, et celles que déclare materiel.yaml avec leurs entrées déjà"
        " utilisées par le profil."), {"profil": PROFIL}, ()),
    ("ecouter", N_("Reconnaître une commande"), N_(
        "Écoute toutes les cartes et dit quelle commande du cockpit l'utilisateur actionne :"
        " la carte, les entrées, le type (poussoir, interrupteur, encodeur, sélecteur, axe)."
        " Demandez-lui d'abord de se préparer, puis d'actionner une seule commande."),
     {"profil": PROFIL, "secondes": {
         "type": "integer", "minimum": 1, "maximum": SECONDES_MAX,
         "description": N_("Durée d'attente, 20 par défaut.")}}, ()),
    ("chercher", N_("Chercher une fonction"), N_(
        "Cherche une action ou une valeur du simulateur : fonctions du dictionnaire de Pepit"
        " (à préférer, déjà vérifiées), puis commandes et datarefs d'X-Plane et de l'avion"
        " s'il est lancé. N'inventez jamais un nom : prenez-le ici."),
     {"texte": _texte(N_("Un ou plusieurs mots, tous exigés. Les noms d'X-Plane sont en"
                         " anglais : « landing light ».")),
      "sorte": _texte(N_("Une seule sorte de résultats."), enum=list(SORTES)),
      "origine": _texte(N_("Une seule origine : Pepit, l'avion chargé ou X-Plane."),
                        enum=list(ORIGINES)),
      "limite": {"type": "integer", "minimum": 1, "maximum": 200,
                 "description": N_("Nombre de résultats, 30 par défaut.")},
      "profil": PROFIL}, ("texte",)),
    ("documentation", N_("Documentation des profils"), N_(
        "Comment s'écrit un profil. « types » décrit chaque type de commande : lisez la"
        " section du type avant de l'écrire."),
     {"page": _texte(N_("La page."), enum=list(PAGES)),
      "section": _texte(N_("Un mot du titre de la section, ou le nom d'un type (« encodeur »)."))}, ("page",)),
    ("lire", N_("Lire un profil"), N_(
        "Sans fichier : les fichiers du profil, leurs instruments, et l'erreur du profil s'il"
        " en a une. Avec un fichier : son texte et son empreinte, nécessaire pour l'écrire."),
     {"profil": PROFIL, "fichier": FICHIER}, ()),
    ("verifier", N_("Vérifier un fichier"), N_(
        "Dit les fautes d'un texte sans rien écrire, et ce qui changerait dans le fichier."
        " À faire avant de proposer un changement."),
     {"profil": PROFIL, "fichier": FICHIER, "texte": CONTENU}, ("fichier", "texte")),
    ("ecrire", N_("Écrire un fichier"), N_(
        "Remplace un fichier du profil, ou en crée un. Montrez d'abord le changement à"
        " l'utilisateur et attendez son accord. Refusé s'il reste une faute ou si le fichier a"
        " changé depuis sa lecture. L'original est gardé ; Pepit relit le profil aussitôt."),
     {"profil": PROFIL, "fichier": FICHIER, "texte": CONTENU,
      "empreinte": _texte(N_("Celle donnée par « lire ». Absente pour un nouveau fichier."))},
     ("fichier", "texte")),
)
ECRIVENT = {"ecrire"}


def _yaml(data):
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)


def empreinte_de(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


class Outils:
    """`demander(demande, attente, annule)` : question au Pepit ouvert, None s'il ne l'est pas
    (app/instance.demander). `direct` : les cartes sans lui (logic/ecoute.Direct). `defaut` :
    le profil retenu par Pepit."""

    def __init__(self, demander, direct, defaut="", reglages=CONFIG, ecriture=True,
                 lister=xplane_catalog.lister):
        self.demander, self.direct, self.defaut = demander, direct, defaut
        self.config = Path(reglages)
        self.ecriture = ecriture
        self._lister = lister
        self._xplane = {}                        # adresse → (heure, commandes, datarefs)
        # volet de l'assistant : proposer(Proposition) → « » si l'utilisateur l'a appliquée,
        # sinon la raison. None (serveur MCP) : « ecrire » écrit, l'accord est au client.
        self.proposer = None

    # ------------------------------------------------------------ appel
    def decrire(self):
        """[(nom, titre, description, schéma JSON, écrit ?)], dans la langue de Pepit."""
        out = []
        for nom, titre, description, params, requis in OUTILS:
            if nom in ECRIVENT and not self.ecriture:
                continue
            props = {k: {**p, "description": langues.tr(p["description"])}
                     for k, p in params.items()}
            out.append((nom, langues.tr(titre), langues.tr(description),
                        {"type": "object", "properties": props, "required": list(requis),
                         "additionalProperties": False}, nom in ECRIVENT))
        return out

    def connait(self, nom):
        return any(nom == o[0] for o in self.decrire())

    def appeler(self, nom, arguments, annule=lambda: False):
        """Le texte de la réponse. OutilErreur si l'outil ne peut pas répondre."""
        params, requis = next((o[3], o[4]) for o in OUTILS if o[0] == nom)
        args = {k: v for k, v in (arguments or {}).items() if v is not None}
        for k, v in args.items():
            if k not in params:
                raise OutilErreur(tr("paramètre inconnu : {nom} (attendus : {liste})").format(
                    nom=k, liste=", ".join(params) or "-"))
            _controler(k, v, params[k])
        for k in requis:
            if k not in args:
                raise OutilErreur(tr("paramètre manquant : {nom}").format(nom=k))
        if nom == "ecouter":
            args["annule"] = annule
        try:
            out = getattr(self, nom)(**args)
        except (OSError, UnicodeError, yaml.YAMLError) as e:
            raise OutilErreur(str(e)) from e
        return out if isinstance(out, str) else _yaml(out)

    # ------------------------------------------------------------ profils
    def _profils(self):
        return profiles.list_profiles(str(self.config.parent), f"{self.config.name}/avions")

    def _ouvert(self):
        """L'état du Pepit ouvert, ou None. S'il se tait : erreur."""
        rep = self.demander({"demande": "etat"}, 5)
        return self._valable(rep)

    @staticmethod
    def _valable(rep):
        if rep is not None and rep.get("erreur"):
            raise OutilErreur(tr("Pepit n'a pas pu répondre : {erreur}").format(
                erreur=rep["erreur"]))
        return rep

    def _dossier(self, profil=None):
        """Le dossier d'un profil, choisi dans la liste (jamais un chemin libre)."""
        connus = {p.name: os.path.join(self.config.parent, p.path) for p in self._profils()}
        if not profil:
            try:
                ouvert = self._ouvert()
            except (OSError, OutilErreur):           # il se tait : le profil retenu suffira
                ouvert = None
            profil = (ouvert or {}).get("profil") or (
                self.defaut and os.path.basename(os.path.normpath(self.defaut)))
            if not profil:
                raise OutilErreur(tr("aucun profil chargé dans Pepit : précisez lequel ({liste})")
                                  .format(liste=", ".join(connus) or "-"))
        if profil not in connus:
            raise OutilErreur(tr("profil inconnu : « {nom} » (connus : {liste})").format(
                nom=profil, liste=", ".join(connus) or "-"))
        return os.path.abspath(connus[profil])

    def _chemin(self, dossier, fichier):
        if not re.fullmatch(r"[\w-]+\.ya?ml", fichier):
            raise OutilErreur(tr("nom de fichier attendu, sans dossier (« radio.yaml »), pas"
                                 " « {nom} »").format(nom=fichier))
        if fichier == config.MATERIEL:
            chemin = config.find_materiel(dossier)
            if chemin is not None and Path(chemin).resolve().is_relative_to(self.config.resolve()):
                return chemin
        return os.path.join(dossier, fichier)

    @staticmethod
    def _charger(dossier):
        """(cockpit ou None, erreur ou « »)."""
        try:
            return config.load(dossier), ""
        except (config.ConfigError, CadranError) as e:
            return None, str(e)

    # ------------------------------------------------------------ outils
    def etat(self):
        ouvert = self._ouvert()
        out = {"pepit": __version__, "pepit_ouvert": ouvert is not None}
        if ouvert is not None:
            out.update(profil_charge=ouvert["profil"], xplane_connecte=ouvert["xplane"],
                       avion_dans_xplane=ouvert["avion"])
            if ouvert.get("erreur_profil"):
                out["erreur_du_profil"] = ouvert["erreur_profil"]
        elif self.defaut:
            out["profil_retenu"] = os.path.basename(os.path.normpath(self.defaut))
        out["dossier"] = str(self.config / "avions")
        out["profils"] = [{"nom": p.name, "avions": list(p.aircraft),
                           "genre": langues.tr(profiles.rubrique(p))} for p in self._profils()]
        return out

    def cartes(self, profil=None):
        dossier = self._dossier(profil)
        rep = self._valable(self.demander({"demande": "cartes"}, 5))
        branchees = rep["cartes"] if rep is not None else self.direct.cartes()
        materiel, declarees = self._declarees(dossier)
        cockpit, erreur = self._charger(dossier)
        presentes = {}
        for b in branchees:
            b["carte"] = self._carte(materiel, b)
            presentes[b["carte"]] = True
        out = {"profil": os.path.basename(dossier), "branchees": branchees, "declarees": []}
        for cid, spec in declarees.items():
            carte = {"carte": cid, "produit": spec.get("product"), "branchee": cid in presentes}
            if canonique(spec.get("product")) in ("IOCP", "WEB", "ECRAN", "SERIE"):
                del carte["branchee"]            # pas une carte USB que l'on énumère
            if cockpit is not None and cid in cockpit.cards:
                carte["instruments"] = [i.id for i in cockpit.instruments.values()
                                        if i.card == cid]
                carte["entrees_utilisees"] = {
                    n: ", ".join(q for q, _m in qui)
                    for n, qui in sorted(assign.occupants(cockpit, cid).items(),
                                         key=lambda x: str(x[0]).zfill(4))}
            out["declarees"].append(carte)
        if erreur:
            out["erreur_du_profil"] = erreur
        return out

    @staticmethod
    def _declarees(dossier):
        materiel = config.find_materiel(dossier)
        if materiel is None:
            return None, {}
        with open(materiel, encoding="utf-8") as f:
            cartes = fmt.lire(yaml.safe_load(f) or {}, strict=False).get("cards") or {}
        return materiel, {str(k): v for k, v in cartes.items() if isinstance(v, dict)}

    @staticmethod
    def _carte(materiel, fiche):
        """Le nom de cette carte branchée dans materiel.yaml, ou None."""
        usb = fiche["usb"] if fiche["produit"] == "JOYSTICK" else None
        return materiel and assign.carte_du_materiel(materiel, fiche["produit"],
                                                     fiche["port_usb"], usb)

    def ecouter(self, profil=None, secondes=SECONDES, annule=lambda: False):
        dossier = self._dossier(profil)
        rep = self._valable(self.demander({"demande": "ecouter", "secondes": secondes},
                                          secondes + 10, annule))
        if rep is None and not annule():
            rep = self.direct.ecouter(secondes, annule)
        if rep is None:                          # annulé : personne ne lira la réponse
            return ""
        materiel, _d = self._declarees(dossier)
        cockpit, _e = self._charger(dossier)
        for a in rep["actionne"]:
            a["carte"] = cid = self._carte(materiel, a)
            if cid is None:
                a["remarque"] = tr("carte absente de materiel.yaml : à y déclarer d'abord")
            elif cockpit is not None and "geste" in a:
                prises = assign.entrees_prises(cockpit, cid, a["geste"]["entrees"])
                if prises:
                    a["deja_utilisees"] = prises
        if not rep["actionne"]:
            rep["remarque"] = (tr("rien n'a bougé pendant l'écoute") if rep["ecoutees"] else
                               tr("aucune carte à écouter : ni branchée, ni accessible"))
        if not rep["refusees"]:
            del rep["refusees"]
        return rep

    def chercher(self, texte, sorte=None, origine=None, limite=30, profil=None):
        cockpit, _e = self._charger(self._dossier(profil))
        dictionnaire = cockpit.dictionary if cockpit is not None else Dictionary(
            load_base("xplane"))
        sim = (cockpit.sim if cockpit is not None else None) or {}
        adresse = (sim.get("host", "127.0.0.1"), sim.get("web_port", 8086))
        remarque = ""
        try:
            commandes, datarefs = self._catalogue(adresse)
        except OSError:
            commandes, datarefs = (), ()
            remarque = tr("X-Plane ne répond pas : seules les fonctions du dictionnaire sont"
                          " cherchées. Ses commandes et ses datarefs demandent qu'il soit lancé"
                          " sur cette machine, avion chargé.")
        trouves = Catalogue.construire(dictionnaire, commandes, datarefs).rechercher(
            texte, accepte=None if sorte is None else lambda e: e.kind == sorte, limite=None,
            origines=None if origine is None else {ORIGINES[origine]})
        out = {"trouves": len(trouves), "resultats": []}
        for e in trouves[:limite]:
            r = {"nom": e.name, "sorte": e.kind}
            if e.description:
                r["description"] = e.description
            if e.kind == FONCTION:
                r["definition"] = {k: v for k, v in dictionnaire.functions[e.name].items()
                                   if k != "description"}
            elif e.kind == DATAREF:
                r.update(type=e.value_type, modifiable=e.writable)
            out["resultats"].append(r)
        if remarque:
            out["remarque"] = remarque
        return out

    def _catalogue(self, adresse):
        t = time.monotonic()
        garde = self._xplane.get(adresse)
        if garde is None or t - garde[0] > CATALOGUE_GARDE:
            garde = self._xplane[adresse] = (t, *self._lister(*adresse))
        return garde[1:]

    def documentation(self, page, section=None):
        base = DOCS / PAGES[page]
        anglais = base.with_name(base.name + ".en.md")
        chemin = anglais if langues.langue() == "en" and anglais.is_file() \
            else base.with_name(base.name + ".md")
        if not chemin.is_file():
            raise OutilErreur(tr("page absente de cette installation : {page}").format(page=page))
        texte = _alleger(chemin.read_text(encoding="utf-8"))
        titres = _titres(texte)
        lignes = texte.splitlines()
        if section:
            voulu = sans_accents(section)
            for i, (n, niveau, titre) in enumerate(titres):
                if voulu in sans_accents(titre):
                    fin = next((m for m, niv, _t in titres[i + 1:] if niv <= niveau), len(lignes))
                    return "\n".join(lignes[n:fin]).strip() + "\n"
            trouve = _autour(texte, titres, voulu)
            if trouve:
                return trouve
            raise OutilErreur(tr("pas de section « {section} » ; sections : {liste}").format(
                section=section, liste=" ; ".join(t for _n, _niv, t in titres[1:])))
        if len(texte) <= PAGE_ENTIERE:
            return texte
        # le début (jusqu'à la deuxième section), puis les titres des autres
        parties = [n for n, niveau, _t in titres if niveau == 2]
        fin = parties[1] if len(parties) > 1 else len(lignes)
        return ("\n".join(lignes[:fin]).strip() + "\n\n"
                + tr("Page longue. Demandez une section :") + "\n"
                + "\n".join(f"- {t}" for n, _niv, t in titres if n >= fin) + "\n")

    def lire(self, profil=None, fichier=None):
        dossier = self._dossier(profil)
        if fichier is not None:
            chemin = self._chemin(dossier, fichier)
            if not os.path.isfile(chemin):
                raise OutilErreur(tr("« {fichier} » n'existe pas dans ce profil").format(
                    fichier=fichier))
            f = fichiers.Fichier(chemin)
            return f"# empreinte : {empreinte_de(f.base)}\n# fichier : {chemin}\n\n{f.base}"
        liste, materiel = fichiers.du_profil(dossier)
        _c, erreur = self._charger(dossier)
        out = {"profil": os.path.basename(dossier), "fichiers": []}
        for chemin in liste + ([materiel] if materiel else []):
            ligne = {"fichier": os.path.basename(chemin)}
            try:
                with open(chemin, encoding="utf-8") as f:
                    data = fmt.lire(yaml.safe_load(f) or {}, strict=False)
                for cle, nom in (("instruments", "instruments"), ("cards", "cartes")):
                    if data.get(cle):
                        ligne[nom] = [str(k) for k in data[cle]]
            except (OSError, yaml.YAMLError, AttributeError, TypeError):
                ligne["illisible"] = True
            if chemin == materiel:
                ligne["commun"] = tr("partagé par tous les profils")
            out["fichiers"].append(ligne)
        out["erreur_du_profil"] = erreur or None
        return out

    def _examiner(self, dossier, chemin, texte):
        """(Fichier, [fautes], [avertissements]) d'un texte proposé."""
        if len(texte) > TEXTE_MAX:
            raise OutilErreur(tr("texte trop long pour un fichier de profil"))
        f = fichiers.Fichier(chemin)
        fautes = [tr("ligne {n} : {message}").format(n=p.ligne + 1, message=p.message)
                  for p in edition.problemes(texte, chemin, dossier)]
        if not fautes:
            fautes = self._casses(dossier, chemin, texte)
        from ..hw import screens
        avis = [] if f.neuf else [p.message for p in edition.renommages(
            f.base, texte, screens.regles(screens.load_screens(self.config / "ecrans.yaml")))]
        return f, fautes, avis

    def _casses(self, dossier, chemin, texte):
        """Les profils qui se chargent aujourd'hui et ne se chargeraient plus : la faute est
        dans un autre de leurs fichiers (une carte renommée, une fonction retirée)."""
        dossiers = [dossier]
        if os.path.basename(chemin) == config.MATERIEL:
            dossiers = [os.path.abspath(os.path.join(self.config.parent, p.path))
                        for p in self._profils()]
        out = []
        for d in dossiers:
            try:
                config.load(d, {os.path.abspath(chemin): texte})
            except (config.ConfigError, CadranError) as e:
                if not self._charger(d)[1]:
                    out.append(tr("le profil {profil} ne se chargerait plus : {erreur}").format(
                        profil=os.path.basename(d), erreur=e))
        return out

    @staticmethod
    def _changements(f, texte):
        return "\n".join(f"{s} {t}" for s, t in
                         diff.lignes(None if f.neuf else f.base, texte, 2)) or tr("aucun")

    def verifier(self, fichier, texte, profil=None):
        dossier = self._dossier(profil)
        f, fautes, avis = self._examiner(dossier, self._chemin(dossier, fichier), texte)
        out = {"fautes": fautes, "nouveau_fichier": f.neuf}
        if avis:
            out["avertissements"] = avis
        return _yaml(out) + "\n" + tr("Changements :") + "\n" + self._changements(f, texte) + "\n"

    def ecrire(self, fichier, texte, empreinte=None, profil=None):
        dossier = self._dossier(profil)
        chemin = self._chemin(dossier, fichier)
        if not texte.endswith("\n"):
            texte += "\n"
        f, fautes, avis = self._examiner(dossier, chemin, texte)
        if fautes:
            raise OutilErreur(tr("rien n'est écrit, il reste des fautes :") + "\n"
                              + "\n".join(f"- {x}" for x in fautes))
        if not f.neuf and empreinte != empreinte_de(f.base):
            raise OutilErreur(tr("rien n'est écrit : {fichier} existe et l'empreinte n'est pas la"
                                 " sienne. Relisez-le, il a pu changer entre-temps.").format(
                                     fichier=fichier) if empreinte else
                              tr("rien n'est écrit : {fichier} existe déjà. Lisez-le d'abord et"
                                 " donnez son empreinte.").format(fichier=fichier))
        if not f.neuf and texte == f.base:
            return tr("Rien à changer dans {fichier}.").format(fichier=fichier)
        changements = self._changements(f, texte)
        copies = []

        def enregistrer(texte):
            if not f.neuf:
                copies.append(conversion.sauver(Path(chemin).resolve(), self.config.resolve(),
                                                "avant-ia"))
            f.enregistrer(texte)

        if self.proposer is None:
            enregistrer(texte)
        else:
            raison = self.proposer(Proposition(
                chemin, None if f.neuf else f.base, texte,
                f"{os.path.basename(os.path.dirname(chemin))}/{f.nom}", ecrire=enregistrer))
            if raison:
                return raison
        out = [tr("{fichier} est écrit.").format(fichier=chemin)]
        out += [tr("Original gardé : {copie}").format(copie=c) for c in copies]
        out += avis + ["empreinte : " + empreinte_de(texte), "", changements]
        return "\n".join(out) + "\n"


def _controler(nom, v, schema):
    """La valeur d'un paramètre suit-elle son schéma ?"""
    if schema["type"] == "integer":
        bien = isinstance(v, int) and not isinstance(v, bool) and \
            schema["minimum"] <= v <= schema["maximum"]
        attendu = f"{schema['minimum']}..{schema['maximum']}"
    else:
        choix = schema.get("enum")
        bien = isinstance(v, str) and (choix is None or v in choix)
        attendu = ", ".join(choix) if choix else tr("un texte")
    if not bien:
        raise OutilErreur(tr("{nom} : {valeur} ne convient pas (attendu : {attendu})").format(
            nom=nom, valeur=repr(v)[:80], attendu=attendu))


def _titres(texte):
    """[(ligne, niveau, titre)], hors des blocs de code."""
    out, code = [], False
    for n, ligne in enumerate(texte.splitlines()):
        if ligne.lstrip().startswith("```"):
            code = not code
        m = None if code else re.match(r"(#+) (.+)", ligne)
        if m:
            out.append((n, len(m[1]), m[2].replace("`", "")))
    return out


def _autour(texte, titres, voulu):
    """Un mot qui n'est dans aucun titre (« poussoir ») : sa ligne dans les tableaux, puis la
    première partie qui en parle après la vue d'ensemble. « » s'il n'est nulle part."""
    lignes = texte.splitlines()
    code = f"`{voulu}`"
    rangees = [x for x in lignes if x.startswith("|") and code in sans_accents(x)]
    parties = [n for n, niveau, _t in titres if niveau == 2] + [len(lignes)]
    for debut, fin in zip(parties[1:], parties[2:]):
        partie = "\n".join(lignes[debut:fin])
        if voulu in sans_accents(partie):
            return "\n".join([*rangees, "", partie.strip()]).strip() + "\n"
    return "\n".join(rangees) + "\n" if rangees else ""


def _alleger(texte):
    """Une page du site sans ses images, ses ancres ni les adresses de ses liens."""
    texte = re.sub(r"<figure.*?</figure>\n*", "", texte, flags=re.S)
    texte = re.sub(r"!\[[^\]]*\]\([^)]*\)(\{[^}]*\})?", "", texte)
    texte = re.sub(r"^(#+ .*?) *\{ #[\w-]+ \}$", r"\1", texte, flags=re.M)
    return re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", texte)
