# La page Profil

La page Profil est l'éditeur de texte de Pepit : on y écrit les fichiers YAML du profil chargé, sans ouvrir un autre programme. Elle souligne les fautes, propose les noms et montre les changements avant de les enregistrer. Elle s'ouvre depuis le rail à gauche, ou par **Ctrl+4**.

Pour assigner un bouton sans écrire de YAML, [l'assistant de la page Cartes](banc.md) reste le plus simple ; cette page sert à tout le reste, et à retoucher ce qu'il a écrit.

<figure markdown>
![La page Profil : à gauche les fichiers du profil bae146-jf, à droite le fichier du transpondeur avec un mot mal écrit souligné en rouge, et sous le texte la faute expliquée](../assets/images/profil.png)
<figcaption>« fonctoin » au lieu de « fonction » : la faute est à la ligne 18, avec le nom le plus proche.</figcaption>
</figure>

## Les fichiers

La liste de gauche montre les fichiers du profil chargé, et sous « Tous les profils » le `materiel.yaml` commun. Un point après le nom (`radio.yaml •`) indique un fichier modifié, pas encore enregistré. Pour travailler sur un autre profil, choisissez-le dans la barre du haut ; ce qui n'est pas enregistré vous attend, tant que Pepit reste ouvert.

**« Nouveau fichier… »** ajoute un fichier au profil, déjà commencé (`format: 1`, `instruments:`). Il n'est créé sur le disque qu'à l'enregistrement. Ce que contient chaque fichier : [Organisation](../configuration/index.md).

Deux autres chemins mènent à un fichier :

- le bandeau rouge d'un profil en erreur a un bouton **« Ouvrir … »** : il va au fichier, sur la faute ;
- dans la page Simulateur, un clic droit sur un instrument, puis **« Ouvrir son fichier »**.

## Écrire

**Ctrl+Espace** propose ce qui peut s'écrire à l'endroit du curseur : les réglages de la commande, les types, vos cartes, les cadrans, les fonctions du [dictionnaire](../configuration/dictionnaire.md). Si X-Plane tourne sur la même machine, ses commandes et ses datarefs sont proposés aussi, ceux de l'avion chargé compris : tapez un ou deux mots de leur nom.

| Raccourci | Effet |
|---|---|
| Ctrl+Espace | proposer ce qu'on peut écrire ici |
| Ctrl+S | enregistrer |
| Ctrl+Z, Ctrl+Maj+Z | annuler, refaire |
| Tab, Maj+Tab | décaler les lignes choisies |
| Ctrl+/ | mettre en commentaire, ou en sortir |

## Les fautes

Pepit vérifie le texte pendant que vous écrivez. Une faute est soulignée en rouge et expliquée sous le texte, avec sa ligne ; un clic y mène. Le profil entier est vérifié avec elle : une carte qui n'existe pas, une entrée déjà prise par une autre commande.

Tous les mots ne sont pas vérifiés, car certains sont à vous :

| Fixés par Pepit | Libres |
|---|---|
| les réglages (`instruments`, `commandes`, `carte`, `type`, `entree`…) et les types (`poussoir`, `encodeur`…) | le nom d'un instrument ou d'une commande, le texte d'un `libelle` |

Le nom d'une carte est à vous aussi, mais il doit être le même dans `materiel.yaml` et dans le profil.

Un **avertissement**, en orange, n'empêche rien. Il apparaît quand vous renommez un panneau d'annonces ou une planche dont l'écran est réglé : la sortie vidéo et le cadrage sont rangés sous le nom de la commande, ils ne suivent pas le nouveau. Reprenez l'ancien nom pour les retrouver, ou refaites le réglage dans la page Simulateur.

## Enregistrer

- **« Voir les changements »** montre ce qui sera ajouté et retiré, avant d'écrire.
- **« Abandonner les changements »** revient à la dernière version enregistrée.
- **« Enregistrer »** (Ctrl+S) écrit le fichier. Pepit relit le profil aussitôt : le changement agit sur le cockpit sans relancer Pepit.

S'il reste une faute, Pepit demande confirmation avant d'enregistrer : le profil ne se chargerait plus tant qu'elle n'est pas corrigée. En quittant Pepit, il demande aussi que faire des fichiers non enregistrés.

## Avec un autre éditeur

Vous pouvez continuer à écrire vos profils dans l'éditeur de votre choix : Pepit relit le profil dès qu'un de ses fichiers change, et la page affiche la nouvelle version. Si vous étiez en train de modifier ce même fichier dans Pepit, rien n'est écrasé : la page propose **« Reprendre la version du disque »** ou **« Garder la mienne »**.
