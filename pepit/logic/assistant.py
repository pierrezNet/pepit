"""Le volet de l'assistant, côté logique (sans Qt) : ce qu'un fournisseur répond et ce que
le panneau affiche (gui/coque.PanneauAssistant).

Contrat (guide d'implémentation de la 0.9, §6) :
- un fournisseur (`Fournisseur`) répond par des messages, des propositions et des
  suggestions, tout de suite ou au fil de l'eau (`DIFFERE` : logic/claude.py) ;
- un message est fait de texte et de repères : `[[13|entree_13]]` s'affiche « 13 » et,
  cliqué, demande à la page de surligner `entree_13` (page.surligner) ;
- une proposition change un fichier, mais seulement sur « Appliquer » ; elle n'écrit pas
  si le fichier a changé depuis qu'elle a été faite (PropositionPerimee) ;
- une suggestion propose des choix (l'assistant d'assignation : une fonction à choisir).

`Factice` répond par des exemples écrits d'avance, sur des copies dans un dossier jetable :
« Appliquer » y est vrai, mais ne touche jamais au profil. Pepit le branche quand la
variable d'environnement PEPIT_ASSISTANT vaut « factice ».
"""

import os
import re
import shutil
import tempfile
import weakref
from dataclasses import dataclass, field

from . import diff
from ..langues import N_, tr

VARIABLE = "PEPIT_ASSISTANT"            # « factice » : les exemples, pour voir le volet
UTILISATEUR, ASSISTANT = "utilisateur", "assistant"
PROPOSEE, APPLIQUEE, REFUSEE = "proposee", "appliquee", "refusee"
PERIMEE = "perimee"                     # dit à `suite` seulement : rien n'est écrit
# ce qu'un fournisseur différé dit au volet : (quoi, valeur)
ETAT = "etat"                           # ce qu'il est en train de faire (texte)
TEXTE = "texte"                         # la suite de sa réponse (texte)
COUPURE = "coupure"                     # la suite sera un autre message
PROPOSITION = "proposition"             # une Proposition, qui attend une décision
COUT = "cout"                           # dépense de la conversation, en dollars
FIN = "fin"                             # fini : « », ou ce qui n'a pas marché

_REPERE = re.compile(r"\[\[([^\]|]+)\|([^\]]+)\]\]")


# ---------------------------------------------------------------- messages
@dataclass(frozen=True)
class Repere:
    """Un mot du message qui désigne quelque chose de la page (« 13 » → entree_13)."""
    texte: str
    cible: str


def morceaux(texte):
    """« L'entrée [[13|entree_13]] s'allume » → ("L'entrée ", Repere("13", "entree_13"),
    " s'allume")."""
    out, debut = [], 0
    for m in _REPERE.finditer(texte):
        if m.start() > debut:
            out.append(texte[debut:m.start()])
        out.append(Repere(m.group(1), m.group(2)))
        debut = m.end()
    if debut < len(texte):
        out.append(texte[debut:])
    return tuple(out)


@dataclass(frozen=True)
class Message:
    qui: str                     # UTILISATEUR ou ASSISTANT
    morceaux: tuple              # str et Repere

    @classmethod
    def de(cls, qui, texte):
        return cls(qui, morceaux(texte))

    def texte(self):
        """Le texte seul, repères compris (« L'entrée 13 s'allume »)."""
        return "".join(m.texte if isinstance(m, Repere) else m for m in self.morceaux)

    def reperes(self):
        return [m for m in self.morceaux if isinstance(m, Repere)]


# ---------------------------------------------------------------- propositions
class PropositionPerimee(Exception):
    """Le fichier a changé depuis la proposition : elle n'est pas appliquée."""


@dataclass
class Proposition:
    """Un changement de `fichier` : son texte `avant` (None : il n'existe pas) devient
    `apres`. `affiche` : le nom montré (« bae146-jf/manettes.yaml »). `ecrire(texte)` :
    comment l'écrire (par défaut, d'un coup) ; `suite(etat)` : appelée quand l'utilisateur a
    décidé."""
    fichier: str
    avant: object
    apres: str
    affiche: str = ""
    etat: str = PROPOSEE
    ecrire: object = None
    suite: object = None

    def lignes(self, contexte=2):
        return diff.lignes(self.avant, self.apres, contexte)

    def nom(self):
        return self.affiche or os.path.basename(self.fichier)

    def _actuel(self):
        if not os.path.exists(self.fichier):
            return None
        with open(self.fichier, encoding="utf-8") as f:
            return f.read()

    def appliquer(self):
        """Écrit le fichier (en une fois : fichier temporaire puis remplacement). Refuse si
        le fichier n'est plus celui sur lequel la proposition a été faite."""
        if self.etat != PROPOSEE:
            raise ValueError(f"proposition déjà {self.etat}")
        if self._actuel() != self.avant:
            self._decidee(PERIMEE)
            raise PropositionPerimee(tr("{fichier} a changé depuis la proposition : rien n'est"
                                        " écrit.").format(fichier=self.nom()))
        (self.ecrire or self._ecrire)(self.apres)
        self.etat = APPLIQUEE
        self._decidee(APPLIQUEE)

    def _ecrire(self, texte):
        os.makedirs(os.path.dirname(os.path.abspath(self.fichier)), exist_ok=True)
        with open(self.fichier + ".tmp", "w", encoding="utf-8") as f:
            f.write(texte)
        os.replace(self.fichier + ".tmp", self.fichier)

    def _decidee(self, etat):
        if self.suite is not None:
            self.suite(etat)

    def refuser(self):
        if self.etat == PROPOSEE:
            self.etat = REFUSEE
            self._decidee(REFUSEE)


# ---------------------------------------------------------------- suggestions
@dataclass(frozen=True)
class Choix:
    nom: str                     # ce qui est choisi (nom de fonction, de commande…)
    detail: str = ""             # « Pepit · vérifié »


@dataclass
class Suggestion:
    """Des choix proposés ; la fenêtre qui l'a demandée sait quoi en faire (« Choisir »)."""
    choix: list = field(default_factory=list)
    ignoree: bool = False


# ---------------------------------------------------------------- fournisseurs
@dataclass
class Contexte:
    """Ce que le panneau dit au fournisseur de l'endroit où l'on est."""
    page: str = ""               # simulateur, cartes, peripheriques, assignation
    profil: str = ""             # dossier du profil chargé
    selection: str = ""          # instrument ou carte affichés


class Fournisseur:
    """Ce qui répond dans le panneau. Aucun : le panneau dit comment en avoir un."""

    nom = ""
    DIFFERE = False              # vrai : demander / arreter / remarquer, au lieu de repondre

    def accueil(self, contexte):
        """Les premiers éléments du fil (messages, propositions)."""
        return []

    def repondre(self, question, contexte):
        """La réponse à une question : [Message | Proposition | Suggestion]."""
        return []

    def suggerer(self, commande, elements):
        """Assistant d'assignation, étape 2 : `commande` est la commande reconnue
        (« poussoir sur l'entrée 6 »), `elements` ce qui lui convient (logic/catalogue).
        Réponse : [Message | Suggestion], vide si rien à suggérer."""
        return []


class Factice(Fournisseur):
    """Exemples écrits d'avance (ceux des maquettes), tour à tour. Les propositions portent
    sur des copies dans `dossier` (jetable) : rien du profil n'est jamais écrit."""

    nom = N_("exemples")

    MANETTES = ("gauche:\n  axe: 0\n  off_au_dela: 0.8\ndroite:\n  axe: 1\n"
                "  off_au_dela: 0.8\n")

    def __init__(self, dossier=None):
        if dossier is None:                     # le sien : effacé avec lui
            dossier = tempfile.mkdtemp(prefix="pepit-assistant-")
            weakref.finalize(self, shutil.rmtree, dossier, True)
        self.dossier = dossier
        self.tour = 0

    def _copie(self, nom, texte):
        chemin = os.path.join(self.dossier, nom)
        if not os.path.exists(chemin):
            with open(chemin, "w", encoding="utf-8") as f:
                f.write(texte)
        with open(chemin, encoding="utf-8") as f:
            return chemin, f.read()

    def accueil(self, contexte):
        return [Message.de(ASSISTANT, tr("Exemples seulement : l'assistant n'est pas encore"
                                         " branché. Les propositions portent sur des copies,"
                                         " le profil n'est jamais modifié."))]

    def repondre(self, question, contexte):
        self.tour += 1
        if contexte.page == "cartes":
            chemin, avant = self._copie("commandes.yaml", "- entree: 13\n  fonction: ~\n")
            apres = avant.replace("fonction: ~", "fonction: landinglightleft")
            return [Message.de(ASSISTANT, tr(
                        "L'entrée [[13|entree_13]] n'est assignée à aucune fonction dans le"
                        " profil. Je propose de l'associer à un voyant du dictionnaire :")),
                    Proposition(chemin, avant, apres, "commandes.yaml")]
        if contexte.page == "simulateur":
            chemin, avant = self._copie("manettes.yaml", self.MANETTES)
            apres = avant.replace("off_au_dela: 0.8", "off_au_dela: 0.85", 1)
            return [Message.de(ASSISTANT, tr(
                        "Sur [[gauche|manettes.gauche]], le OFF commence à 0.8, juste après le"
                        " ralenti (0.7). Je propose de le repousser :")),
                    Proposition(chemin, avant, apres, "manettes.yaml")]
        return [Message.de(ASSISTANT, tr("Exemple de réponse, sans proposition : rien à"
                                         " changer ici."))]

    def suggerer(self, commande, elements):
        """La première fonction du dictionnaire qui convient (un exemple : pas de choix
        réfléchi)."""
        from .catalogue import PEPIT
        choix = [Choix(e.name, tr("Pepit · vérifié")) for e in elements
                 if e.origine == PEPIT][:1]
        if not choix:
            return []
        return [Message.de(ASSISTANT, tr("D'après la commande actionnée ({commande}), je"
                                         " suggère :").format(commande=commande)),
                Suggestion(choix)]


def depuis_l_environnement(env=None):
    """Le fournisseur demandé par PEPIT_ASSISTANT (« factice »), ou None."""
    env = os.environ if env is None else env
    return Factice() if env.get(VARIABLE, "").strip().lower() == "factice" else None
