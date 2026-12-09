# Feuille de route de Pepit

Ce qui viendra dans les prochaines versions, dans l'ordre prévu. Ce sont des intentions,
pas des promesses : l'ordre peut changer selon vos retours sur le
[forum](https://avrobb.org/forum/15-pepit). Ce qui est déjà publié est dans
[CHANGELOG.md](CHANGELOG.md).

Version actuelle : **0.5.0**.

## 0.5 : la fiabilité (faite, 0.5.0)

Les fondations, pour que plus rien ne se perde quand quelque chose se passe mal.

- **Un journal de Pepit**, dans un fichier, joint au rapport de diagnostic : quand vous
  signalez un problème, on voit ce qui s'est passé.
- **Plus aucune erreur silencieuse** : une erreur imprévue s'affiche et s'écrit au journal,
  au lieu de laisser une fenêtre figée sur « chargement… ».
- **Une seule façon d'afficher une erreur**, la même sur toutes les pages.
- **Les boutons de Qt en français** : « Oui », « Non », « Annuler » au lieu de « Yes », « No »,
  « Cancel ».

## 0.6 : Pepit sur une Raspberry Pi, X-Plane sur un autre PC

La réponse à « et sous Windows ? » : X-Plane reste sur le PC de jeu (Windows ou Linux), et
Pepit tourne sur un petit ordinateur dans le cockpit, une Raspberry Pi (environ 150 € avec
alimentation, carte mémoire et boîtier). Les cartes du cockpit se branchent sur la Pi, qui
parle à X-Plane par le réseau. C'est la façon de faire de SIOC avec IOCP.

- **X-Plane trouvé tout seul sur le réseau** (il y annonce sa présence), ou son adresse
  réglée dans la page Simulateur.
- **L'assistant d'assignation à distance**, ou, si X-Plane ne le permet pas, ce qu'il peut
  faire sans son API web.
- **L'installation testée sur Raspberry Pi OS** (64 bits), et une page de la documentation :
  le matériel conseillé, l'écran (dans le cockpit, ou à distance), le branchement des cartes.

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
  les pages.
- **Des tests de l'interface**, page par page.
- **Le format des profils relu une dernière fois** avant d'être figé.

## 1.0 : le format des profils garanti

Une fois la 1.0 publiée, une mise à jour ne vous obligera plus à réécrire vos profils
(comme l'a fait la 0.4).

## Plus tard, selon la demande

- **Pepit lui-même sous Windows**, cartes branchées sur le PC Windows. C'est un gros chantier
  (accès USB, série, installation, mises à jour). La Raspberry Pi de la 0.6 répond au même
  besoin plus simplement ; dites-nous sur le forum si elle ne vous convient pas.
- **La documentation en anglais.**
- **Les cartes réseau** (IOCP) dans la page Cartes, avec leur banc de test.
- **Un banc de test pour tout joystick** (boutons et axes).
- **Faire apparaître Pepit depuis le cockpit** : un bouton physique, puis une fenêtre dans
  X-Plane.
- **Les photos et schémas** de la documentation.
