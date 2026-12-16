# L'application Pepit

Pepit est **une seule application**, qui tourne en fond, avec trois pages. Dans le menu d'Ubuntu, une seule icône, **« Pepit »** : elle ouvre la dernière page affichée, et un **clic droit** sur l'icône propose les trois pages.

En ligne de commande, chaque lanceur ouvre une page :

```sh
pepit-simulateur      # le cockpit, relié à X-Plane
pepit-cartes          # le banc de test des cartes
pepit-peripheriques   # les périphériques USB, leur accès et leur historique
pepit-app             # la dernière page affichée (c'est l'icône du menu)
```

Les trois pages se partagent **une seule fenêtre**. Si Pepit tourne déjà, le lanceur n'ouvre pas un second programme : il affiche sa page dans la fenêtre de Pepit, puis s'arrête.

| Page | Ce qu'elle montre | Détails |
|---|---|---|
| **Simulateur** | le cockpit : la logique de chaque instrument, la liaison avec X-Plane, le bouton « Lancer X-Plane » | [La page Simulateur](cockpit.md) |
| **Cartes** | chaque carte telle qu'elle est : entrées, axes, sorties, jauges | [La page Cartes](banc.md) |
| **Périphériques** | tout ce qui est branché en USB, l'accès de Pepit, l'historique, le bouton « Autoriser » | [La page Périphériques](peripheriques.md) |

## Changer de page

Pepit pose une icône dans la barre du haut de l'écran. Son menu liste les trois pages ; une **coche** marque celle qui est affichée, et un clic en change. Au clavier, dans la fenêtre : **Ctrl+1** (Simulateur), **Ctrl+2** (Cartes), **Ctrl+3** (Périphériques). Un clic sur l'icône rouvre la fenêtre sur la dernière page.

## Fermer, ce n'est pas quitter

La croix de la fenêtre la cache seulement : le cockpit continue de tourner, relié aux cartes et à X-Plane. Le menu de l'icône la rouvre, lance X-Plane, et « Quitter Pepit » arrête tout.

Sans barre d'icônes (certains bureaux), la fenêtre a son propre menu « Pages », et la fermer arrête Pepit.

## Clair ou sombre

Menu de l'icône Pepit → **« Thème »** :

- **Comme le système** (par défaut) : Pepit prend les couleurs du bureau, fond sombre si le bureau est en mode sombre, blanc sinon ;
- **Clair** ou **Sombre** : le même aspect sur toutes les machines, quel que soit le bureau.

Le changement s'applique tout de suite, sans relancer Pepit. Sans icône dans la barre du haut, le choix est dans le menu « Pages » de la fenêtre.

## Français ou anglais

Menu de l'icône Pepit → **« Langue »** :

- **Comme le système** (par défaut) : Pepit est en français si le bureau est en français, en anglais pour toute autre langue ;
- **Français** ou **English** : la langue choisie, quel que soit le bureau.

Pepit propose de redémarrer pour appliquer le changement. Sans icône dans la barre du haut, le choix est dans le menu « Pages » de la fenêtre. La ligne de commande (`bin/pepit`) suit le même réglage.

Ce qui reste en français dans toutes les langues :

- **les profils** : noms des fichiers et des clés YAML (`fonction:`, `entrees:`…), et le dictionnaire des fonctions. C'est le format des fichiers, le même pour tout le monde ; les libellés que vous écrivez dans vos profils s'affichent tels quels ;
- **le journal technique** (`pepit.log`) et le rapport de diagnostic, lus par le mainteneur ;
- **ce site**, pour l'instant.

## Les cartes partagées

Chaque carte n'est ouverte qu'une fois, pour toutes les pages : on peut regarder le banc de test pendant que le cockpit tourne, sans que l'un dérange l'autre. Dans la page Cartes, une carte pilotée par le cockpit porte une pastille bleue et un bandeau le rappelle ; une carte qu'il ne fait que lire (manettes des gaz), une pastille bleu clair.

## Démarrer sans fenêtre

```sh
pepit-simulateur --fond
```

Pepit démarre alors avec la seule icône de la barre du haut : le cockpit tourne, les pages s'ouvrent à la demande. Pour qu'il démarre avec la session, créez le fichier `~/.config/autostart/pepit.desktop` (en remplaçant `vous` par votre nom d'utilisateur ; depuis un clone git, mettez le chemin de `bin/pepit-simulateur`) :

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

Pepit se relance tout seul à chaque modification d'un fichier Python ou YAML du projet. S'il plante, il est relancé à la correction suivante.

!!! note "Anciens lanceurs"
    `pepit-banc` et `pepit-cockpit` existent encore : ils ouvrent la page Cartes et la page Simulateur.
