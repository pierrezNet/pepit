# Tutoriel : un boîtier à modes (radio, pilote)

Trois encodeurs à poussoir et un écran, et un seul boîtier pour plusieurs usages, à la manière d'une Octavi : en mode **radio**, les encodeurs règlent la fréquence COM1 ; un appui, et le boîtier passe en mode **pilote**, où les mêmes encodeurs règlent la vitesse, le cap et l'altitude du pilote automatique. L'écran montre toujours ce que règlent les encodeurs, et une LED par mode le confirme.

Ce tutoriel part d'une carte au programme générique Pepit qui fonctionne déjà : faites d'abord le [tutoriel de la radio sur Arduino Nano](tutoriel-nano.md), jusqu'à voir les cases des broches s'allumer dans la page Cartes.

## 1. Partir de l'exemple

```sh
cd ~/Pepit
cp -r config/avions/exemple-nano-modes config/avions/mon-boitier
pepit-simulateur config/avions/mon-boitier
```

Tout se décrit dans un seul fichier, `config/avions/mon-boitier/boitier.yaml`. Pepit le relit tout seul à chaque enregistrement : on peut le modifier pendant que Pepit tourne.

## 2. Déclarer les encodeurs

Chaque encodeur est nommé, avec ses deux contacts puis son poussoir (numéros des broches de la carte : D2 = 2, A0 = 14 sur un Nano) :

```yaml
encodeurs:
  enc1: [2, 3, 4]
  enc2: [5, 6, 7]
  enc3: [8, 9, 10]
```

Si votre câblage est autre, c'est le seul endroit à changer. La page Cartes montre quelles broches s'allument quand on tourne un encodeur ou qu'on appuie dessus.

## 3. Dire ce que fait chaque encodeur, mode par mode

```yaml
modes:
  radio:
    enc2: {tourner: radio.com1.mhz, pousser: {mode: pilote}}
    enc3: {tourner: radio.com1.khz, pousser: radio.com1.echange}
  pilote:
    enc1: {tourner: pa.vitesse.molette}
    enc2: {tourner: pa.cap.molette}
    enc3: {tourner: pa.altitude.molette, pousser: {mode: radio}}
```

Pour chaque mode, chaque encodeur qui sert dit ce qu'il fait quand on le **tourne** (`tourner`) et quand on **appuie** dessus (`pousser`). Un encodeur absent d'un mode ne fait rien dans ce mode (enc1 en mode radio).

Les noms (`radio.com1.mhz`, `pa.cap.molette`…) sont ceux du [dictionnaire des fonctions](../configuration/dictionnaire.md), le même vocabulaire que partout ailleurs dans Pepit : molettes des fréquences COM1, COM2, NAV1, de la course NAV1, de la vitesse, du cap, de l'altitude et de la vitesse verticale du pilote automatique, du calage ; [la liste](../configuration/types.md#boitier-a-modes-boitier). `pepit fonctions --filtre molette` les affiche aussi. Pour autre chose, écrivez les commandes d'X-Plane elles-mêmes :

```yaml
    enc1: {tourner: [sim/radios/obs2_up, sim/radios/obs2_down],
           pousser: sim/autopilot/heading_sync}
```

`tourner` prend deux commandes (sens horaire, puis sens inverse) ; `pousser` une commande, ou une liste de commandes envoyées dans l'ordre.

**Tourner vite accélère** le cap, l'altitude, la vitesse, la course et le calage : quand les crans s'enchaînent, chacun envoie la commande 3 fois, puis 10 fois (de 3 000 à 10 000 ft en quelques tours). Les fréquences, elles, avancent toujours d'un pas par cran. Pour changer cela sur un encodeur : `enc2: {tourner: ap_heading, acceleration: false}`.

## 4. Passer d'un mode à l'autre

C'est le cœur du boîtier :

- **`pousser: {mode: pilote}`** : un appui sur ce poussoir fait passer au mode `pilote`. Dans l'exemple, le poussoir d'enc2 passe de radio à pilote, celui d'enc3 revient de pilote à radio.
- **`pousser: suivant`** : passe au mode suivant, dans l'ordre de la liste, et revient au premier après le dernier. Avec `pousser: suivant` sur le même poussoir dans chaque mode, un seul bouton fait tourner les modes.
- **Le premier mode de la liste est celui du démarrage.**
- Un poussoir qui change de mode ne fait rien d'autre dans ce mode. Le même poussoir peut avoir un autre rôle dans un autre mode : celui d'enc3 échange les fréquences en mode radio, et ramène en radio depuis le mode pilote.
- **Au changement de mode**, les encodeurs du mode quitté se taisent, ceux du nouveau mode prennent le relais. Un encodeur tourné pendant qu'il ne servait pas ne fait pas de saut à son retour.
- **Pour essayer sans le boîtier**, la page Simulateur montre le mode en cours, avec un bouton par mode (dans « Commandes virtuelles »).

Ajouter un troisième mode, c'est ajouter un bloc sous `modes:` et un `pousser: {mode: …}` pour y aller (et un pour en revenir) ; l'exemple a un mode `nav1`.

**Un autre exemple, plus complet** : le profil `exemple-boitier-ifr`, à la manière d'une Octavi IFR-1. Quatre modes (COM1, COM2, ILS, pilote automatique), le poussoir de l'encodeur 1 qui les fait défiler (`pousser: suivant`), l'encodeur 1 qui règle aussi la course de l'ILS ou la vitesse du pilote automatique, deux boutons HDG et APR qui ne servent qu'en mode pilote, et une LED par mode. Il est dans la liste des profils de la page Simulateur, sous « Exemples ».

## 5. L'écran suit le mode

```yaml
ecran:
  radio: ["COM1  Act  Stby", "{act:7.3f}↔{stby:7.3f}"]
  pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]
valeurs:
  act: radio.com1.active
  stby: radio.com1.attente
  vit: pa.vitesse
  cap: pa.cap
  alt: pa.altitude
```

Pour chaque mode, les lignes à afficher. Chaque nom entre accolades est relié, sous `valeurs`, à une valeur d'X-Plane du dictionnaire (fréquence active, cap affiché…). Son format suit : `{act:7.3f}` affiche la fréquence sur 7 caractères avec 3 décimales, `{cap:03.0f}` le cap sur trois chiffres (045). Les fréquences sont converties en MHz d'office. Tant qu'X-Plane n'a pas répondu, des tirets s'affichent.

## 6. Une LED par mode

```yaml
leds: {radio: A1, pilote: A2}
```

La LED du mode en cours s'allume, les autres s'éteignent. Il faut la version 3 (ou plus récente) du programme générique : la page Cartes propose la mise à jour (« Programmer cette carte… »).

## 7. Assigner autre chose avec l'assistant

L'assistant « Assigner une commande… » de la page Cartes sait aussi ajouter une commande à un seul mode : mettez le boîtier dans le mode voulu (un appui), puis assignez ; l'étape 2 demande « Dans le mode : » en proposant celui où est le boîtier. Il refuse une entrée déjà prise dans ce mode-là. « Voir les assignations… » liste tout, mode par mode.

## Si ça ne marche pas

- **« boitier.modes.radio.enc9 : encodeur inconnu »** : le nom ne correspond à aucun encodeur déclaré sous `encodeurs`.
- **« fonction « pa.cap.molete » absente du dictionnaire (vouliez-vous pa.cap.molette ?) »** : une faute de frappe, ou une fonction qui n'existe pas ; écrivez alors les deux commandes d'X-Plane.
- **« entrée 7 déjà utilisée … en mode radio »** : deux rôles pour le même poussoir dans le même mode.
- **Un encodeur compte double, ou il faut deux crans pour un pas** : `transitions: 2` (ou 1) sous le boîtier ; 4 convient aux modules KY-040.

Le détail de chaque possibilité : [le boîtier à modes](../configuration/types.md#boitier-a-modes-boitier), et [les modes](../configuration/types.md#modes-dune-carte-modes) pour aller plus loin (une commande qui sert dans deux modes, un interrupteur propre à un mode).
