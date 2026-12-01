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
NUMERIQUES = {"int", "float", "double"}


@dataclass(frozen=True)
class Element:
    kind: str                 # fonction, commande ou dataref
    name: str                 # nom logique (fonction) ou nom X-Plane
    description: str = ""
    writable: bool = False    # dataref modifiable
    value_type: str = ""      # dataref : int, float, float_array…
    fields: tuple = ()        # fonction : ses champs (dataref, commande, commande_on…)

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

    def rechercher(self, texte, accepte=None, limite=60):
        """Éléments dont le nom ou la description contient tous les mots de `texte` ;
        `accepte(element)` filtre selon ce que la commande du cockpit peut faire."""
        mots = sans_accents(texte).replace("/", " ").replace("_", " ").split()
        if not mots:
            return []
        trouves = []
        for e in self.elements:
            if accepte is not None and not accepte(e):
                continue
            cible = sans_accents(e.name + " " + e.description).replace("_", " ").replace("/", " ")
            if all(m in cible for m in mots):
                nom = sans_accents(e.name).replace("_", " ").replace("/", " ").split()
                exacts = sum(1 for m in mots if m in nom)
                trouves.append((ORDRE[e.kind], -exacts, len(e.name), e.name, e))
        trouves.sort(key=lambda r: r[:4])
        return [r[-1] for r in trouves[:limite]]

    def oppose(self, commande):
        """Commande de l'autre position d'un interrupteur : …_on ↔ …_off, …_up ↔ …_down."""
        paires = (("_on", "_off"), ("_up", "_dn"), ("_up", "_down"), ("on", "off"))
        noms = {e.name for e in self.elements if e.kind == COMMANDE}
        for a, b in paires:
            for x, y in ((a, b), (b, a)):
                if commande.endswith(x) and commande[: -len(x)] + y in noms:
                    return commande[: -len(x)] + y
        return None


# ce que chaque commande du cockpit peut piloter
def acceptables(kind):
    if kind == "poussoir":
        return lambda e: e.is_command
    if kind == "interrupteur":
        return lambda e: e.is_command or e.is_switch_function or e.is_writable_value
    return lambda e: e.is_writable_value          # sélecteur, encodeur : une valeur à écrire
