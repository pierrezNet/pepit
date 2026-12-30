# L'assistant

Le volet de droite répond à vos questions et propose des changements du profil. Vous dites ce que vous voulez avec vos mots, il cherche le bouton, la bonne commande d'X-Plane et les lignes à écrire, puis vous montre le changement. Rien n'est écrit sans « Appliquer ».

Il est facultatif : Pepit reste gratuit et complet sans lui. Pour retirer le volet, menu ⋯ → décochez « Assistant ».

## Le mettre en route

L'assistant se sert de **Claude**, le modèle d'Anthropic, avec **votre propre clé d'API**. Vous payez votre usage directement à Anthropic ; Pepit ne prend rien et ne voit pas votre compte.

1. Créez un compte sur [platform.claude.com](https://platform.claude.com/settings/keys), ajoutez-y un crédit et créez une clé. À la question « Où votre code s'exécute-t-il ? », choisissez **« Ailleurs »** : les autres choix ne donnent pas de clé. Copiez-la tout de suite. Un abonnement à Claude (l'application) ne suffit pas : l'API est facturée à part.
2. Dans Pepit, ouvrez le volet, puis **« Régler l'assistant… »**.
3. Collez la clé, choisissez le modèle, **« Vérifier et enregistrer »**. La vérification est gratuite.

!!! tip "Vous avez un abonnement à une IA ?"
    Vous pouvez aussi [la brancher sur Pepit](ia.md), sans clé d'API : elle se sert des mêmes outils, depuis sa propre fenêtre.

## S'en servir

- « Je veux que ce bouton allume les phares d'atterrissage. » Il vous dit d'actionner le bouton et reconnaît la carte et l'entrée.
- « À quoi servent les entrées 12 et 13 de ma carte io32 ? »
- « Mon profil ne se charge plus, qu'est-ce qui ne va pas ? »

Quand il propose un changement, les lignes ajoutées sont en vert, les lignes retirées en rouge :

- **« Appliquer »** écrit le fichier. L'original est gardé dans `config/sauvegardes/avant-ia/`, et le cockpit suit aussitôt ;
- **« Refuser »** ne change rien ;
- ou **écrivez ce qui ne va pas** (« non, sur l'entrée 5 ») : il corrige sa proposition.

Un texte avec une faute ne vous est jamais proposé. Mais une IA peut se tromper de commande dans un fichier sans faute : relisez, puis essayez dans l'avion.

Si X-Plane tourne sur la même machine, avion chargé, il cherche aussi dans les commandes et les datarefs de l'avion. Sinon, il n'a que le [dictionnaire des fonctions](../configuration/dictionnaire.md).

L'assistant n'envoie aucune commande à X-Plane, ne lit pas les valeurs de l'avion et n'allume aucun voyant.

## Ce que ça coûte

Sous le champ de question, le volet affiche une **estimation** de la dépense de la conversation, d'après les prix publics d'Anthropic. Le montant exact est sur votre compte ; une réponse arrêtée en route n'y est pas comptée, mais Anthropic la facture.

- Toute la conversation est renvoyée à chaque question : **« Nouvelle conversation »** repart de zéro, et coûte moins cher quand vous changez de sujet.
- **Claude Sonnet 5.6** coûte moitié moins par jeton que Claude Opus 5.6. Le choix est dans « Réglages ».
- Après 30 étapes pour une même question, l'assistant s'arrête de lui-même.
- Vous pouvez fixer une limite de dépense sur votre compte Anthropic.

## Ce qui sort de votre machine

Rien, tant que vous ne posez pas de question. Quand vous en posez une, Pepit envoie à Anthropic votre message, la page affichée, et ce que l'assistant consulte pour répondre : les fichiers du profil, `materiel.yaml`, le nom et le port de vos cartes, les chemins de vos dossiers (votre nom d'utilisateur peut y figurer), la documentation. Anthropic conserve ces échanges selon ses propres conditions, 30 jours avec Claude Opus 5.6.

**La clé** est dans un fichier à part, `~/.config/pepit/cle-claude`, que seul votre compte peut lire. Elle n'est ni dans le journal, ni dans le rapport de diagnostic. « Réglages » → « Retirer la clé » l'efface de votre machine ; pour l'annuler tout à fait, supprimez-la aussi sur votre compte Anthropic.
