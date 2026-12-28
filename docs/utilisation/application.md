# L'application Pepit

Pepit est **une seule application**, qui tourne en fond, avec quatre pages dans une seule fenêtre. Dans le menu d'Ubuntu, une seule icône, **« Pepit »** : elle ouvre la dernière page affichée, et un **clic droit** sur l'icône propose Simulateur, Cartes et Périphériques.

En ligne de commande, chaque lanceur ouvre une page :

```sh
pepit-simulateur      # le cockpit, relié à X-Plane
pepit-cartes          # le banc de test des cartes
pepit-peripheriques   # les périphériques USB, leur accès et leur historique
pepit-app             # la dernière page affichée (c'est l'icône du menu)
```

Les quatre pages se partagent **une seule fenêtre**. Si Pepit tourne déjà, le lanceur n'ouvre pas un second programme : il affiche sa page dans la fenêtre de Pepit, puis s'arrête.

| Page | Ce qu'elle montre | Détails |
|---|---|---|
| **Simulateur** | le cockpit : la logique de chaque instrument, la liaison avec X-Plane, le bouton « Lancer X-Plane » | [La page Simulateur](cockpit.md) |
| **Cartes** | chaque carte telle qu'elle est : entrées, axes, sorties, jauges | [La page Cartes](banc.md) |
| **Périphériques** | tout ce qui est branché en USB, l'accès de Pepit, l'historique, le bouton « Autoriser » | [La page Périphériques](peripheriques.md) |
| **Profil** | les fichiers du profil, à écrire dans Pepit : fautes soulignées, noms proposés | [La page Profil](profil.md) |

## La fenêtre

```
┌───────┬──────────────────────────────────────────────────────────────┐
│ rail  │ barre du haut : profil · X-Plane · Cartes   Relire  Lancer  ⋯ │
│       ├──────────────────────────────────────────────────┬───────────┤
│ Simu  │ barre de la page                                 │           │
│ Cartes│ la page                                          │ assistant │
│ Périph│                                                  │           │
│ Profil│                                                  │           │
│       ├──────────────────────────────────────────────────┴───────────┤
│       │ ▸ Journal (3)                      ● connecté ● piloté …      │
└───────┴──────────────────────────────────────────────────────────────┘
```

<figure markdown>
![La fenêtre de Pepit : le rail à gauche, la barre du haut avec le profil bae146-jf, la page Simulateur avec la planche du commandant, l'onglet de l'assistant à droite, le journal et la légende en bas](../assets/images/fenetre.png)
<figcaption>La page Simulateur du BAe 146, sans le matériel branché : les cartes absentes sont en rouge, la planche (un écran du PC) en vert.</figcaption>
</figure>

- **À gauche, le rail** : Simulateur, Cartes, Périphériques, Profil. Un clic change de page ; au clavier, **Ctrl+1** à **Ctrl+4**. Pepit rouvre la dernière page affichée.
- **La barre du haut**, la même sur les quatre pages :
    - le **profil** chargé, avec les avions qu'il déclare (« Profil bae146-jf (B461, B462, B463) ») : un clic ouvre la liste des profils, « Suivre l'avion d'X-Plane » et « Nouveau profil… » (voir [la page Simulateur](cockpit.md#le-profil-selon-lavion-charge)) ;
    - l'état d'**X-Plane** (en attente, connecté) et des **Cartes** (connectées sur déclarées, « 9 / 11 ») ; le détail s'affiche au survol ;
    - **« Relire le profil »**, **« Lancer X-Plane »** ;
    - le menu **⋯** : mises à jour, thème, langue, assistant, rapport de diagnostic, « Quitter Pepit ».
- **La barre de la page**, juste dessous, porte ce qui est propre à la page (« Réaligner le cockpit », « Assigner une commande… », « Colonnes »…).
- **Le pied** : à gauche, **« Journal »**, le journal de Pepit, replié ; son titre compte les nouveaux messages, un clic le déplie. À droite, la légende des pastilles, la même partout :

| Pastille | Sens |
|---|---|
| verte | connecté, accessible |
| bleue | piloté par le cockpit (Pepit écrit à ses sorties) |
| bleu clair | lu par le cockpit (rien ne lui est écrit : manettes des gaz) |
| orange | en attente (carte wifi pas encore venue), accès partiel |
| rouge | erreur, introuvable, accès refusé |
| grise | débranché |

- **À droite, l'assistant**, replié en un onglet vertical. Il arrive dans une prochaine version : il répondra aux questions sur le cockpit et proposera des corrections du profil, jamais écrites sans « Appliquer ». En attendant, vous pouvez [brancher votre propre IA](ia.md) sur Pepit. Pour retirer le volet tout à fait : menu ⋯ → décochez **« Assistant »** ; la fenêtre reste complète sans lui.

Un bandeau en haut de la fenêtre annonce une nouvelle version (bleu) ou une erreur (rouge, avec « Détails… » et, pour un profil en erreur, « Ouvrir » le fichier en cause), quelle que soit la page.

L'écran de référence est 1280 × 800 : à cette taille, rien n'est coupé, en français comme en anglais, assistant ouvert ou replié. Sur un écran étroit, la page Cartes passe ses deux colonnes l'une sous l'autre.

## Fermer, ce n'est pas quitter

Pepit pose aussi une icône dans la barre du haut de l'écran. La croix de la fenêtre la cache seulement : le cockpit continue de tourner, relié aux cartes et à X-Plane. Un clic sur l'icône rouvre la fenêtre ; son menu liste les quatre pages, lance X-Plane, et reprend le menu ⋯. **« Quitter Pepit »** (menu ⋯ ou menu de l'icône) arrête tout.

Sans barre d'icônes (certains bureaux), fermer la fenêtre arrête Pepit.

## Clair ou sombre

Menu ⋯ → **« Thème »** :

- **Comme le système** (par défaut) : Pepit prend les couleurs du bureau, fond sombre si le bureau est en mode sombre, clair sinon ;
- **Clair** ou **Sombre** : le même aspect sur toutes les machines, quel que soit le bureau.

Le changement s'applique tout de suite, sans relancer Pepit.

## Français ou anglais

Menu ⋯ → **« Langue »** :

- **Comme le système** (par défaut) : Pepit est en français si le bureau est en français, en anglais pour toute autre langue ;
- **Français** ou **English** : la langue choisie, quel que soit le bureau.

Pepit propose de redémarrer pour appliquer le changement. La ligne de commande (`bin/pepit`) suit le même réglage.

Ce qui reste en français dans toutes les langues :

- **les profils** : noms des fichiers et des clés YAML (`fonction:`, `entrees:`…), et le dictionnaire des fonctions. C'est le format des fichiers, le même pour tout le monde ; les libellés que vous écrivez dans vos profils s'affichent tels quels ;
- **le journal technique** (`pepit.log`) et le rapport de diagnostic, lus par le mainteneur.

## Les cartes partagées

Chaque carte n'est ouverte qu'une fois, pour toutes les pages : on peut regarder le banc de test pendant que le cockpit tourne, sans que l'un dérange l'autre. Dans la page Cartes, une carte pilotée par le cockpit porte une pastille bleue et un bandeau le rappelle ; une carte qu'il ne fait que lire (manettes des gaz), une pastille bleu clair.

## Démarrer sans fenêtre

```sh
pepit-simulateur --fond
```

Pepit démarre alors avec la seule icône de la barre du haut de l'écran : le cockpit tourne, les pages s'ouvrent à la demande. Pour qu'il démarre avec la session, créez le fichier `~/.config/autostart/pepit.desktop` (en remplaçant `vous` par votre nom d'utilisateur ; depuis un clone git, mettez le chemin de `bin/pepit-simulateur`) :

```ini
[Desktop Entry]
Type=Application
Name=Pepit
Exec=/home/vous/.local/bin/pepit-simulateur --fond
X-GNOME-Autostart-enabled=true
```

## Mode développement

```sh
pepit-simulateur --dev config/avions/bae146-jf
```

Pepit se relance tout seul à chaque modification d'un fichier Python du projet ; enregistrez d'abord ce que vous écrivez dans la page Profil. S'il plante, il est relancé à la correction suivante.

Ce mode ne sert qu'à modifier Pepit lui-même. Un fichier YAML du profil est relu dès qu'il change, avec ou sans `--dev`, et sans relancer Pepit.

!!! note "Anciens lanceurs"
    `pepit-banc` et `pepit-cockpit` existent encore : ils ouvrent la page Cartes et la page Simulateur.
