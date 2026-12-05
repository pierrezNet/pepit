# Nouveautés de Pepit

Chaque version publiée a sa section : c'est le texte que Pepit affiche avant de proposer
la mise à jour (et celui de la publication sur GitHub).

## Prochaine version

(À renommer « ## X.Y.Z » au moment de publier.)

- Libellés plus clairs : « Changer de profil avec l'avion d'X-Plane », « Relire le
  profil », « Voir les assignations… », « Supprimer l'assignation », « Actualiser ».
- Un fichier du profil modifié dans un éditeur est relu tout seul (plus seulement en mode
  développement).
- Liste des profils en trois rubriques : avions d'X-Plane, avions simulés (sans X-Plane),
  exemples.
- Liste des assignations plus lisible : sorte en clair (poussoir, interrupteur, manette…),
  une commande par ligne, axe des manettes ; double-clic pour ouvrir le fichier.

- Rapport de diagnostic pour le forum (menu de l'icône) : version, système, outils, profil,
  X-Plane, cartes et périphériques, fin du journal ; rien de personnel.
- Console série des cartes au programme générique (page Cartes) : lignes reçues et
  envoyées, envoi d'une ligne (« ? »).
- Assistant : la commande cliquée à la souris dans le cockpit 3D d'X-Plane apparaît en
  tête et est choisie, sans rien taper (X-Plane 12.1.4 et suivants, lecture seule).
- Plusieurs commandes X-Plane pour une même position (YAML) : `command_on: [a, b]`,
  `inputs: {4: [a, b]}` ; par exemple les deux phares ou les deux essuie-glaces du RJ sur
  un seul interrupteur. Dans l'assistant : « Ajouter une autre commande » à l'étape 2.
- Page Simulateur : un instrument dont la vue ne peut pas s'afficher est signalé (en
  rouge, et au journal) au lieu d'interrompre le chargement du profil ; deux instruments
  au même nom court (« Assignations ») gardent leur nom entier dans la liste.
- Assistant, étape 1 : « C'est : un interrupteur / un poussoir » corrige la détection
  (un interrupteur basculé puis remis vite passait pour un poussoir). Une commande qui
  bascule sans suffixe (monitor_audio_nav1) se voit proposer sa paire …_on / …_off.
- Dictionnaire d'X-Plane : `moteur1.melange` à `moteur4.melange` (richesse du mélange,
  0 coupé, 1 plein riche), pour une manette de mélange (`throttle_axis`).
- Assistant : les bascules « …_tog » d'X-Plane (phares du C172) sont reconnues comme les
  « …_toggle » : la paire …_on / …_off est proposée.
- Page Simulateur : « Créer le profil du C172… » quand l'avion chargé n'a pas de profil ;
  les profils d'exemple sont rangés à part ; la liste est relue à chaque ouverture (dossier
  créé, renommé ou supprimé à la main). L'assistant dit dans quel profil il écrit, et
  ce que fait une entrée déjà assignée.
- « Assignations… » (page Cartes) : ce que fait chaque entrée de la carte dans le profil,
  d'où ça vient ; retirer ce que l'assistant a écrit.
- Arduino tout juste branché (D1 mini qui démarre) : question posée deux fois, carte muette
  ressondée une fois ; « Rechercher les cartes » ressonde celles qui n'ont pas répondu.
- Carte non déclarée : le message dit le fichier fautif et les cartes déclarées.
- `product: PEPIT-GENERIQUE` : le nom des cartes au programme générique (Nano, D1 mini) ;
  l'ancien nom `PEPIT-NANO` reste accepté dans les profils.

## 0.1.0

Première version publiée.

- Installation sans git : `bash installer-pepit.sh` (voir la page Installation de la doc).
  Pepit vérifie, si vous l'acceptez, qu'une nouvelle version est publiée et sait
  l'installer lui-même ; vos réglages (dossier `~/Pepit`) ne sont jamais touchés.
- « Programmer cette carte » : le programme générique se téléverse depuis Pepit (page
  Cartes ou Périphériques), sans PlatformIO. Arduino Nano (avrdude) et Wemos D1 mini.
- Programme générique (version 2) : Wemos D1 mini, écrans sans module I2C (LCD 16 × 2 en
  direct, écran graphique 12864 ST7920 en série), réglés dans la page Cartes.
- Pages Simulateur, Cartes et Périphériques ; assistant d'assignation ; cartes
  OpenCockpits, EFDE, manettes, IOCP (wifi et USB), Arduino au programme générique.
