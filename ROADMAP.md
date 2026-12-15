# Feuille de route de Pepit

Ce qui viendra dans les prochaines versions, dans l'ordre prévu. Ce sont des intentions,
pas des promesses : l'ordre peut changer selon vos retours sur le
[forum](https://avrobb.org/forum/15-pepit). Ce qui est déjà publié est dans
[CHANGELOG.md](CHANGELOG.md).

Version actuelle : **0.6.7**.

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
- **Un essai réel à deux machines**, et la latence mesurée affichée dans Pepit.
- **Une page de la documentation** : la machine conseillée, l'écran (dans le cockpit, ou à
  distance), le branchement des cartes.
- **L'installation testée sur Raspberry Pi OS** (64 bits), quand un utilisateur du forum
  aura une Pi pour l'essayer.

## 0.7 : un code plus propre

Invisible à l'écran, mais c'est ce qui permet d'avancer vite sans casser : la logique sort
des fenêtres pour être testée à part.

- L'assistant d'assignation (détection des clics, « Essayer », conflits d'entrées), le DME,
  la manette des gaz, le choix automatique du profil : sortis de l'interface et testés.
- Les plus gros fichiers découpés ; plus de petites pauses qui figent l'interface pendant
  l'envoi de trames.

## 0.8 : Pepit en anglais

- **L'interface traduisible**, avec une première traduction anglaise ; la langue suit celle
  du système.
- Les messages d'erreur des profils traduits aussi.
- **Les profils YAML et le dictionnaire des fonctions restent en français** : c'est le
  format des fichiers, le même pour tout le monde, pas une question de langue d'affichage.

## 0.9 : l'ergonomie, la préparation de la 1.0

- **Une présentation commune** : mêmes couleurs, mêmes fenêtres, mêmes boutons sur toutes
  les pages. *(premier pas en 0.6.1 : le thème clair ou sombre au choix, identique sur
  toutes les machines)*
- **Des tests de l'interface**, page par page.
- **Le format des profils relu une dernière fois** avant d'être figé.

## 1.0 : le format des profils garanti

Une fois la 1.0 publiée, une mise à jour ne vous obligera plus à réécrire vos profils
(comme l'a fait la 0.4).

## Plus tard, selon la demande

- **Pepit lui-même sous Windows**, cartes branchées sur le PC Windows. C'est un gros chantier
  (accès USB, série, installation, mises à jour). La machine Linux de la 0.6 (mini-PC ou
  Raspberry Pi) répond au même besoin plus simplement ; dites-nous sur le forum si elle ne
  vous convient pas.
- **L'assistant d'assignation complet à travers le réseau** : un petit relais, à lancer
  sur la machine d'X-Plane (Windows ou Linux), qui ouvre l'API web d'X-Plane aux autres
  machines du réseau, et seulement à celle de Pepit. L'assistant y retrouverait tout le
  catalogue (commandes et datarefs d'X-Plane et de l'avion), comme sur une seule machine.
  Autre piste, à comparer : un plugin X-Plane, qui ferait le même travail sans programme à
  part.
- **La documentation en anglais.**
- **Les cartes réseau** (IOCP) dans la page Cartes, avec leur banc de test.
- **Un banc de test pour tout joystick** (boutons et axes). *(fait, 0.6.2 : tout joystick
  USB devient une carte, ses boutons s'assignent)*
- **Faire apparaître Pepit depuis le cockpit** : un bouton physique, puis une fenêtre dans
  X-Plane.
- **Les photos et schémas** de la documentation.
