# Brancher une IA

Si vous avez déjà une IA capable de se servir d'outils (Claude, par exemple), elle peut utiliser ceux de Pepit : reconnaître le bouton que vous actionnez, chercher la bonne commande d'X-Plane, écrire les lignes du profil et les vérifier. Vous décrivez ce que vous voulez, elle propose, vous acceptez ou non.

C'est gratuit du côté de Pepit, et facultatif : sans IA, rien ne change.

!!! tip "Pas de clé d'API à créer ici"
    Votre IA se sert de son propre compte, celui auquel elle est déjà connectée. La clé d'API (et le choix « Ailleurs » sur le site d'Anthropic) ne concerne que [l'assistant](assistant.md) dans la fenêtre de Pepit. Ce sont deux façons de faire, au choix.

!!! note "Deux MCP"
    Le branchement passe par **MCP** (*Model Context Protocol*), un protocole commun à plusieurs IA. Rien à voir avec le MCP du cockpit, le panneau du pilote automatique.

## Le branchement

L'IA lance elle-même la commande `pepit mcp`. Donnez-lui son chemin complet, en remplaçant `vous` par votre nom d'utilisateur (depuis un clone git : le chemin de `bin/pepit`).

**Claude Code**, dans un terminal :

```sh
claude mcp add --scope user pepit -- /home/vous/.local/bin/pepit mcp
claude mcp list        # pepit doit être « Connected »
```

**Claude Desktop** : Settings → Developer → « Edit Config », puis relancez l'application :

```json
{
  "mcpServers": {
    "pepit": {
      "command": "/home/vous/.local/bin/pepit",
      "args": ["mcp"]
    }
  }
}
```

**Une autre IA** : cherchez dans ses réglages comment ajouter un serveur MCP local (« stdio »), avec la même commande et le même argument.

L'IA doit tourner sur la machine où Pepit est installé, celle des cartes.

## S'en servir

Laissez Pepit ouvert, avec le profil à compléter, puis demandez avec vos mots :

- « Je veux que ce bouton allume les phares d'atterrissage. » L'IA vous dit d'actionner le bouton, reconnaît la carte et l'entrée, cherche la commande et propose les lignes.
- « À quoi servent les entrées 12 et 13 de ma carte io32 ? »
- « Mon profil ne se charge plus, qu'est-ce qui ne va pas ? »

Si X-Plane tourne sur la même machine, avion chargé, l'IA cherche aussi dans ses commandes et ses datarefs, ceux de l'avion compris. Sinon, elle n'a que le [dictionnaire des fonctions](../configuration/dictionnaire.md).

Relisez ce qu'elle propose : une IA peut se tromper de commande, même quand le fichier est sans faute. Le plus sûr est d'essayer ensuite dans l'avion.

## Ce qu'elle peut faire

| Outil | Rôle |
|---|---|
| `etat` | le profil chargé, l'avion dans X-Plane, la liste des profils |
| `cartes` | les cartes branchées, et les entrées déjà utilisées |
| `ecouter` | reconnaître la commande que vous actionnez (20 secondes) |
| `chercher` | trouver une fonction, une commande ou un dataref |
| `documentation` | lire cette documentation |
| `lire` | lire les fichiers d'un profil |
| `verifier` | dire les fautes d'un texte, sans rien écrire |
| `ecrire` | écrire un fichier du profil |

**`ecrire`** est le seul outil qui change quelque chose, et seulement un fichier de profil ou `materiel.yaml` :

- un texte avec une faute est refusé, comme un fichier modifié depuis que l'IA l'a lu ;
- l'original est gardé dans `config/sauvegardes/avant-ia/` ;
- Pepit relit le profil aussitôt.

Pepit demande à l'IA d'attendre votre accord avant d'écrire, mais c'est votre logiciel d'IA qui l'applique : gardez sa demande de confirmation pour cet outil. Pour l'interdire tout à fait, ajoutez `--lecture` : `pepit mcp --lecture`. L'IA propose alors les lignes, et vous les copiez dans [la page Profil](profil.md).

Aucun outil n'envoie de commande à X-Plane, ne lit les valeurs de l'avion, ni n'allume un voyant.

## Ce qui sort de votre machine

Pepit n'envoie rien : il répond au logiciel d'IA installé chez vous, sans ouvrir de port. Mais ce logiciel transmet en général ce qu'il lit au service de l'IA : vos fichiers de profil, le nom de vos cartes, les chemins de vos dossiers. Si vous ne le voulez pas, n'en branchez pas, ou choisissez une IA qui tourne sur votre machine.

## Si ça ne marche pas

- **Le serveur ne démarre pas** : lancez `pepit mcp` dans un terminal. Il doit attendre sans erreur (Ctrl+C pour quitter). Sinon, vérifiez le chemin.
- **« Pepit est ouvert mais ne répond pas »** : quittez Pepit (menu ⋯) et relancez-le, il date d'avant la mise à jour.
- **Rien n'est reconnu quand vous actionnez une commande** : la carte doit apparaître dans [la page Cartes](banc.md). Les cartes wifi et IOCP ne s'écoutent pas ainsi : leurs numéros d'entrées sont ceux de leur programme.
