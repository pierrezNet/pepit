"""Chercher ce qu'une commande du cockpit doit faire dans le simulateur (assistant
« Assigner ») : les fonctions du dictionnaire d'abord (déjà vérifiées), puis les commandes
d'X-Plane (avec leur description), puis ses datarefs modifiables.

La recherche se fait par mots-clés (tous doivent apparaître dans le nom ou la
description), sans tenir compte des accents ni des majuscules.
"""

import unicodedata
from dataclasses import dataclass, field

FONCTION, COMMANDE, DATAREF = "fonction", "commande", "dataref"
ORDRE = {FONCTION: 0, COMMANDE: 1, DATAREF: 2}
# d'où vient un élément : le dictionnaire de Pepit (vérifié), l'avion (thranda/…, laminar/…,
# FJCC/…) ou X-Plane lui-même (sim/…), souvent sans effet sur un avion qui a sa propre logique
PEPIT, AVION, XPLANE = "Pepit", "avion", "X-Plane"
ORIGINES = (PEPIT, AVION, XPLANE)
NUMERIQUES = {"int", "float", "double"}
# commandes des deux positions d'un interrupteur, dans X-Plane (position ON d'abord)
PAIRES = (("_on", "_off"), ("_set", "_release"), ("_open", "_close"), ("_engage", "_disengage"),
          ("_arm", "_disarm"), ("_extend", "_retract"), ("_start", "_stop"), ("_up", "_dn"),
          ("_up", "_down"))


# mots des deux sens d'un encodeur, dans les noms de commandes (sens horaire d'abord)
SENS = (("up", "down"), ("up", "dn"), ("inc", "dec"), ("increase", "decrease"), ("cw", "ccw"),
        ("right", "left"), ("plus", "minus"), ("more", "less"))


BASCULES = ("_toggle", "_tog")   # X-Plane écrit les deux (landing_01_light_tog)


def est_bascule(commande):
    return commande.endswith(BASCULES)


def base_bascule(commande):
    """« sim/lights/landing_01_light_tog » → « sim/lights/landing_01_light »."""
    for fin in BASCULES:
        if commande.endswith(fin):
            return commande[: -len(fin)]
    return commande


@dataclass(frozen=True)
class Element:
    kind: str                 # fonction, commande ou dataref
    name: str                 # nom logique (fonction) ou nom X-Plane
    description: str = ""
    writable: bool = False    # dataref modifiable
    value_type: str = ""      # dataref : int, float, float_array…
    fields: tuple = ()        # fonction : ses champs (dataref, commande, commande_on…)

    @property
    def origine(self):
        if self.kind == FONCTION:
            return PEPIT
        return XPLANE if self.name.startswith("sim/") else AVION

    @property
    def is_command(self):
        return self.kind == COMMANDE or (self.kind == FONCTION and "commande" in self.fields)

    @property
    def is_switch_function(self):
        return self.kind == FONCTION and bool({"commande_on", "commande_off", "bascule"}
                                              & set(self.fields))

    @property
    def is_writable_value(self):
        return (self.kind == DATAREF and self.writable) or \
            (self.kind == FONCTION and "dataref" in self.fields)


def sans_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower())
                   if unicodedata.category(c) != "Mn")


@dataclass
class Catalogue:
    elements: list = field(default_factory=list)

    @classmethod
    def construire(cls, dictionary=None, commandes=(), datarefs=()):
        """`dictionary` : logic.dictionary.Dictionary ; `commandes`, `datarefs` : listes de
        l'API web d'X-Plane (sim/xplane_catalog.lister)."""
        out = []
        for name, entry in sorted((dictionary.functions if dictionary else {}).items()):
            out.append(Element(FONCTION, name, str(entry.get("description", "")),
                               fields=tuple(sorted(entry))))
        for c in commandes:
            out.append(Element(COMMANDE, c["name"], str(c.get("description", ""))))
        for d in datarefs:
            vt = str(d.get("value_type", ""))
            if vt in NUMERIQUES or vt.endswith("_array"):
                out.append(Element(DATAREF, d["name"], writable=bool(d.get("is_writable")),
                                   value_type=vt))
        return cls(out)

    def rechercher(self, texte, accepte=None, limite=60, origines=None):
        """Éléments dont le nom ou la description contient tous les mots de `texte` ;
        `accepte(element)` filtre selon ce que la commande du cockpit peut faire, `origines`
        selon d'où ils viennent (Pepit, avion, X-Plane). `limite=None` : tous. Dans chaque
        sorte (fonction, commande, dataref), ceux de l'avion passent avant ceux d'X-Plane."""
        mots = sans_accents(texte).replace("/", " ").replace("_", " ").split()
        if not mots:
            return []
        trouves = []
        for e in self.elements:
            if accepte is not None and not accepte(e):
                continue
            if origines is not None and e.origine not in origines:
                continue
            cible = sans_accents(e.name + " " + e.description).replace("_", " ").replace("/", " ")
            if all(m in cible for m in mots):
                nom = sans_accents(e.name).replace("_", " ").replace("/", " ").split()
                exacts = sum(1 for m in mots if m in nom)
                trouves.append((ORDRE[e.kind], ORIGINES.index(e.origine), -exacts, len(e.name),
                                e.name, e))
        trouves.sort(key=lambda r: r[:5])
        return [r[-1] for r in (trouves if limite is None else trouves[:limite])]

    def exact(self, texte):
        """L'élément dont le nom complet a été collé (« thranda/electrical/StarterSel »,
        « …/AnnLtA[5] » : l'indice est ignoré), ou None."""
        nom = texte.strip()
        if nom.endswith("]") and "[" in nom:
            nom = nom.split("[", 1)[0]
        if "/" not in nom and "." not in nom:
            return None
        return next((e for e in self.elements if e.name == nom), None)

    def _commandes(self):
        return {e.name for e in self.elements if e.kind == COMMANDE}

    def oppose(self, commande):
        """Commande de l'autre position d'un interrupteur : …_on ↔ …_off, …_set ↔ …_release…"""
        noms = self._commandes()
        for a, b in PAIRES:
            for x, y in ((a, b), (b, a)):
                if commande.endswith(x) and commande[: -len(x)] + y in noms:
                    return commande[: -len(x)] + y
        return None

    def paire(self, commande):
        """(commande ON, commande OFF) pour un interrupteur. Une bascule (…_toggle) est
        remplacée par la paire qui existe (park_brake_toggle → park_brake_set / _release) ;
        sinon (None, None) : il faudra la bascule et l'état lu dans X-Plane."""
        if est_bascule(commande):
            base = base_bascule(commande)
            noms = self._commandes()
            for on, off in PAIRES:
                if base + on in noms and base + off in noms:
                    return base + on, base + off
            return None, None
        autre = self.oppose(commande)
        for on, off in PAIRES:
            if commande.endswith(off) and autre:             # « _off » choisi : on remet dans l'ordre
                return autre, commande
        if autre is None:            # bascule sans suffixe qui a sa paire (monitor_audio_nav1
            noms = self._commandes()  # → monitor_audio_nav1_on / _off)
            for on, off in PAIRES:
                if commande + on in noms and commande + off in noms:
                    return commande + on, commande + off
            haut, bas = self._haut_bas(commande)
            if bas is not None:       # Thranda : SwitchUp49 (ON) / SwitchDn49 (OFF)
                return haut, bas
        return commande, autre

    def _haut_bas(self, commande):
        """(commande Up, commande Dn) quand le dernier segment porte Up ou Dn/Down collé
        au reste (SwitchUp49 ↔ SwitchDn49) ; (commande, None) sinon."""
        fin = commande.rsplit("/", 1)[-1]
        if not any(m in fin for m in ("Up", "Dn", "Down")):
            return commande, None
        autre = self.sens_inverse(commande)
        if autre is None:
            return commande, None
        return (commande, autre) if "Up" in fin else (autre, commande)

    def sens_inverse(self, commande):
        """Commande de l'autre sens d'un encodeur, mot pour mot dans le dernier segment :
        stby_com1_fine_up_833 ↔ stby_com1_fine_down_833, heading_up ↔ heading_down…"""
        noms = self._commandes()
        base, _, fin = commande.rpartition("/")
        mots = fin.split("_")
        for a, b in SENS:
            for x, y in ((a, b), (b, a)):
                for i, m in enumerate(mots):
                    if m.lower() == x:
                        autre = "_".join(mots[:i] + [y if m.islower() else y.capitalize()]
                                         + mots[i + 1:])
                        nom = f"{base}/{autre}" if base else autre
                        if nom in noms:
                            return nom
        for a, b in SENS:                         # noms collés : RheostatUp09 ↔ RheostatDn09
            for x, y in ((a.capitalize(), b.capitalize()), (b.capitalize(), a.capitalize())):
                if x in fin:
                    nom = f"{base}/{fin.replace(x, y, 1)}" if base else fin.replace(x, y, 1)
                    if nom in noms:
                        return nom
        return None

    def paire_encodeur(self, commande):
        """(commande sens horaire, commande sens inverse) d'un encodeur, quelle que soit celle
        choisie ; (commande, None) si l'autre sens n'est pas trouvé."""
        autre = self.sens_inverse(commande)
        if autre is None:
            return commande, None
        fin = commande.rsplit("/", 1)[-1]
        mots = {m.lower() for m in fin.split("_")}
        moins = any(b in mots or b.capitalize() in fin for _a, b in SENS)
        return (autre, commande) if moins else (commande, autre)

    def etat_de(self, commande):
        """Dataref qui donne l'état d'une bascule (pour garder l'interrupteur et l'avion
        d'accord) : celui dont le nom reprend le plus de mots de la commande."""
        mots = [m for m in sans_accents(commande.rsplit("/", 1)[-1]).split("_")
                if m and m not in ("toggle", "cmd", "command")]
        meilleur, score = None, 0
        for e in self.elements:
            if e.kind != DATAREF or e.value_type not in NUMERIQUES:
                continue
            nom = sans_accents(e.name)
            trouves = sum(1 for m in mots if m in nom)
            if not trouves:          # rien en commun : le bonus cockpit2 seul ne suffit pas
                continue
            n = trouves + (0.5 if "/cockpit2/" in e.name else 0)
            if n > score and n >= len(mots) - 0.5:
                meilleur, score = e.name, n
        return meilleur


# ce que chaque commande du cockpit peut piloter
def acceptables(kind):
    if kind == "poussoir":                       # une commande, ou une valeur tant qu'on appuie
        return lambda e: e.is_command or e.is_writable_value
    if kind == "interrupteur":
        return lambda e: e.is_command or e.is_switch_function or e.is_writable_value
    if kind == "encodeur":                       # une valeur, ou une commande par cran
        return lambda e: e.is_writable_value or e.is_command
    return lambda e: e.is_writable_value          # sélecteur : une valeur à écrire
