# Feuille de route de Pepit

Ce qui viendra dans les prochaines versions, dans l'ordre prévu. Ce sont des intentions,
pas des promesses : l'ordre peut changer selon vos retours sur le
[forum](https://avrobb.org/forum/15-pepit). Ce qui est déjà publié est dans
[CHANGELOG.md](CHANGELOG.md).

Version actuelle : **1.2.0**.

## 0.5 : la fiabilité (faite, 0.5.0)

Les fondations, pour que plus rien ne se perde quand quelque chose se passe mal.

- **Un journal de Pepit**, dans un fichier, joint au rapport de diagnostic : quand vous
  signalez un problème, on voit ce qui s'est passé.
- **Plus aucune erreur silencieuse** : une erreur imprévue s'affiche et s'écrit au journal,
  au lieu de laisser une fenêtre figée sur « chargement… ».
- **Une seule façon d'afficher une erreur**, la même sur toutes les pages.
- **Les boutons de Qt en français** : « Oui », « Non », « Annuler » au lieu de « Yes », « No »,
  « Cancel ».

## 0.6 : Pepit sur une autre machine (mini-PC ou Raspberry Pi), X-Plane sur le PC de jeu (commencée, 0.6.0)

La réponse à « et sous Windows ? » : X-Plane reste sur le PC de jeu (Windows ou Linux), et
Pepit tourne sur une petite machine Linux dans le cockpit. Les cartes du cockpit se
branchent dessus, et elle parle à X-Plane par le réseau. C'est la façon de faire de SIOC
avec IOCP.

Quelle machine ? **Un mini-PC de bureau reconditionné** (Lenovo ThinkCentre Tiny, Dell
OptiPlex Micro, HP EliteDesk Mini…) est la piste la plus simple : complet (mémoire, disque,
alimentation, nombreuses prises USB), souvent moins cher qu'une Raspberry Pi équipée depuis
la hausse du prix de la mémoire, et Pepit s'y installe déjà comme sur votre PC. Un vieux
portable fait aussi l'affaire. **La Raspberry Pi 5** reste possible, à condition de tester
l'installation. Dans tous les cas : des hubs USB alimentés pour les cartes, et la machine
reliée au PC de jeu en Ethernet de préférence.

- **X-Plane trouvé tout seul sur le réseau** : il y annonce sa présence, Pepit s'y relie.
  Ou son adresse réglée à la main dans la page Simulateur. *(fait, 0.6.0)*
- **L'assistant d'assignation à distance** : l'API web d'X-Plane n'accepte que les
  connexions de sa propre machine. À distance, l'assistant propose donc les fonctions du
  dictionnaire ; tout le reste (interrupteurs, encodeurs, voyants, afficheurs) passe par le
  réseau. *(fait, 0.6.0)*
- **Un petit relais sur le PC de jeu**, pour que rien ne manque à distance : un programme à
  lancer à côté d'X-Plane (un simple `.exe` sous Windows, sans installation ; un script
  sous Linux), qui ouvre l'API web d'X-Plane à la machine de Pepit, et à elle seule.
  L'assistant d'assignation y retrouve tout le catalogue (commandes et datarefs d'X-Plane
  et de l'avion), et les écrans publiés par un plugin (le FMC du BAe 146) s'affichent
  aussi, comme sur une seule machine. Autre piste, à comparer avant de choisir : un plugin
  X-Plane, qui ferait le même travail sans programme à lancer.
- **Un essai réel à deux machines**, et la latence mesurée affichée dans Pepit.
- **Une page de la documentation** : la machine conseillée, l'écran (dans le cockpit, ou à
  distance), le branchement des cartes.
- **L'installation testée sur Raspberry Pi OS** (64 bits), quand un utilisateur du forum
  aura une Pi pour l'essayer.

## 0.7 : un code plus propre (faite, 0.7.0)

Invisible à l'écran, mais c'est ce qui permet d'avancer vite sans casser : la logique sort
des fenêtres pour être testée à part.

- L'assistant d'assignation (détection des clics, « Essayer », conflits d'entrées), le DME,
  la manette des gaz, le choix automatique du profil : sortis de l'interface et testés.
- Les plus gros fichiers découpés ; plus de petites pauses qui figent l'interface pendant
  l'envoi de trames.

## 0.8 : Pepit en anglais (faite, 0.8.0)

- **L'interface traduisible**, avec une traduction anglaise complète ; la langue suit
  celle du système, ou se choisit dans le menu de l'icône (« Langue »).
- Les messages d'erreur des profils et la ligne de commande traduits aussi.
- **Les profils YAML et le dictionnaire des fonctions restent en français** : c'est le
  format des fichiers, le même pour tout le monde, pas une question de langue d'affichage.

## 0.9 : l'ergonomie, la préparation de la 1.0 (faite, 0.9.0 à 1.0.0)

- **Une présentation commune** : une seule fenêtre, mêmes couleurs, mêmes boutons sur
  toutes les pages, en sombre comme en clair ; rien de coupé sur un écran de 1280 × 800.
  *(fait, 0.9.0)*
- **Une mire d'essai pour chaque écran et chaque jauge**, envoyée même sans X-Plane.
  *(fait, 0.9.0)*
- **Des tests de l'interface**, page par page, et des captures d'écran refaites en une
  commande. *(fait, 0.9.0)*
- **Le format des profils relu une dernière fois** avant d'être figé : tous les noms en
  français, les fautes de frappe signalées, et `format: 1` en tête des fichiers. Pepit
  convertit tout seul les profils existants et garde les originaux. *(fait, 1.0.0)*

## 1.0 : le format des profils garanti (faite, 1.0.0)

- **Une mise à jour ne vous obligera plus à réécrire vos profils** (comme l'a fait la 0.4) :
  si leur format change un jour, Pepit les convertit.
- **Une section `partage:`, facultative, déjà lue** dans les profils : auteur,
  licence, origine, version. Elle servira au partage de la 1.3.

## 1.1 : un éditeur de profils dans Pepit (faite, 1.1.0)

- **Écrire son profil sans quitter Pepit** : couleurs, noms proposés pendant la frappe
  (types de commandes, réglages, fonctions du dictionnaire), erreurs soulignées à leur
  ligne, et les différences montrées avant d'enregistrer. *(fait, 1.1.0)*
- **Les outils de Pepit ouverts aux IA**, par un serveur MCP, le protocole qui permet à une
  IA (Claude, par exemple) de se servir d'un programme : reconnaître les cartes et leurs
  entrées, chercher dans le dictionnaire des fonctions et le catalogue d'X-Plane, vérifier
  et écrire un profil. Il tourne sur votre PC et il est gratuit : si vous avez déjà une IA,
  vous la branchez dessus. *(fait, 1.1.0)*

## 1.2 : un assistant IA, en option (faite, 1.2.0)

- **Dire ce que l'on veut, en français ou en anglais**, dans le panneau de droite : « le
  bouton 3 de la TCA allume les phares d'atterrissage ». L'assistant propose les lignes du
  profil, les explique, et ne les écrit qu'avec votre accord. *(fait, 1.2.0)*
- **Avec votre propre clé d'API** : vous payez votre usage directement au fournisseur de
  l'IA, sans rien devoir à Pepit. *(fait, 1.2.0)*
- **Pepit reste gratuit et complet sans lui.** Une formule en crédits, sans clé à créer ni
  abonnement, pourra s'y ajouter plus tard.
- **Le profil reste un fichier YAML ordinaire**, lisible et modifiable à la main, avec ou
  sans assistant.

## 1.3 : partager entre utilisateurs

- **Publier ce qui sert à d'autres** : les fonctions d'un avion, un cadran, une planche, un
  écran, une assignation. Tout est privé tant que vous ne dites pas le contraire, et Pepit
  montre ce qui sera publié.
- **Parcourir et ajouter à son profil** ce que d'autres ont publié. Le câblage change d'un
  cockpit à l'autre : pour une assignation, Pepit demande quel bouton utiliser chez vous.
- **Proposer une amélioration** à l'auteur, qui l'accepte ou non.

## Plus tard, selon la demande

- **Pepit lui-même sous Windows**, cartes branchées sur le PC Windows. C'est un gros chantier
  (accès USB, série, installation, mises à jour). La machine Linux de la 0.6 (mini-PC ou
  Raspberry Pi) répond au même besoin plus simplement ; dites-nous sur le forum si elle ne
  vous convient pas.
- **La documentation en anglais.** *(faite : https://pierreznet.github.io/pepit/en/)*
- **Les cartes réseau** (IOCP) dans la page Cartes, avec leur banc de test.
- **Un banc de test pour tout joystick** (boutons et axes). *(fait, 0.6.2 : tout joystick
  USB devient une carte, ses boutons s'assignent)*
- **Faire apparaître Pepit depuis le cockpit** : un bouton physique, puis une fenêtre dans
  X-Plane.
- **Un compas au catalogue des cadrans**, dessiné par Pepit : la même carte écran ESP32
  montre le compas avec un avion et un autre instrument avec le suivant, selon le profil,
  sans être reprogrammée.
- **D'autres petits écrans** pour la carte écran ESP32, à commencer par le rond GC9A01
  (240 × 240).
- **Les photos et schémas** de la documentation.
