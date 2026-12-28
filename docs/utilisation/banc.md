# La page Cartes

```sh
pepit-cartes
```

La page Cartes, le banc de test, montre les cartes **telles qu'elles sont**, sans logique ni simulateur. C'est l'outil pour vérifier un câblage, trouver le numéro d'une entrée ou d'une sortie, et diagnostiquer une pièce.

La barre de la page porte **« Suivre la carte actionnée »**, **« Voir les assignations… »**, **« Assigner une commande… »** et **« Actualiser »**.

<figure markdown>
![La page Cartes : la Master Card OpenCockpits connectée, l'encadré « Nouvelle carte : et maintenant ? », les entrées par groupes, les entrées analogiques et les sorties](../assets/images/cartes.png)
<figcaption>La page Cartes avec une Master Card OpenCockpits : les entrées à gauche, le reste à droite.</figcaption>
</figure>

## La liste des cartes

Le **clic droit** sur une carte de la liste propose ce qu'on peut en faire : assigner une commande, voir ses assignations, la programmer (carte Arduino au programme générique), la renommer.

**Une carte vue pour la première fois** s'ouvre avec un encadré « Nouvelle carte : et maintenant ? » : l'essayer, la relier à X-Plane avec l'assistant, relire ses assignations. « Compris » le ferme pour de bon.

À gauche, une ligne par carte détectée, avec son port USB et une pastille :

- **verte** : connectée ;
- **bleue** : pilotée par le cockpit (page Simulateur), qui écrit à ses sorties ou afficheurs ;
- **bleu clair** : lue par le cockpit, pour une carte à laquelle rien n'est jamais écrit (manettes des gaz) ;
- **rouge** : en erreur (accès refusé, carte perdue, bus FDBUS qui ne répond pas). Le détail s'affiche au survol.

Une carte nommée dans la [page Périphériques](peripheriques.md#nommer-un-peripherique) apparaît sous ce nom. La carte choisie s'affiche à droite. La liste défile quel que soit le nombre de cartes, et la carte choisie est retenue d'un lancement à l'autre. Avec « Suivre la carte actionnée », la carte dont on vient d'actionner une commande est choisie toute seule.

Une carte branchée ou débranchée apparaît ou disparaît d'elle-même. « Actualiser » refait la recherche à la demande, et réinterroge les Arduino qui n'avaient pas répondu (une carte qui démarrait encore au branchement).

## Les cartes reliées par le cockpit

Sous les cartes USB, la rubrique **« Reliées par le cockpit »** montre les autres cartes du profil chargé : celles que le cockpit (page Simulateur) relie lui-même, par un port série (le radar météo), en IOCP par le wifi ou par le câble (les afficheurs Arduino et ESP), une tablette (le panneau d'annonces) ou un écran du PC. La page ne peut pas les tester entrée par entrée comme une carte USB ; sa vue montre :

- son **état** (reliée, en attente, non trouvée) et la pastille correspondante ;
- sa **liaison** et ce que le cockpit en sait : le port, la présentation de la carte (« PEPIT RADAR 1.0 »), les trames envoyées et perdues, les variables IOCP qu'elle demande, l'adresse de la tablette ;
- les **instruments** du profil qui l'utilisent ;
- **« Tout lui renvoyer (essai) »** : l'image du radar, les valeurs d'un afficheur, renvoyées d'un coup, pour vérifier qu'elle suit.

La liste change avec le profil chargé.

## La vue d'une carte

- **Les entrées** : une grille de toutes les entrées. Une case s'allume quand l'entrée s'écarte de son état de repos (mémorisé au démarrage, quelle que soit la polarité de la carte), et le numéro de la dernière entrée actionnée s'affiche en grand.
- **Les axes** analogiques, en direct.
- **Les sorties**. Leur écriture est verrouillée tant que la case « Autoriser l'écriture » n'est pas cochée.

Les entrées sont à gauche, le reste à droite ; quand la place manque (assistant ouvert, petit écran), les deux colonnes passent l'une sous l'autre. **« Détails techniques »**, sous le nom de la carte, donne son chemin, son port et son VID:PID.

Selon la carte, la vue propose en plus :

| Carte | Ce que propose la vue |
|---|---|
| MCP | un champ par afficheur, un bouton par voyant |
| CDU | toutes les touches, un bouton par voyant |
| Radio Airbus | un champ par afficheur (« 118.700 »), un bouton par voyant |
| DME | la distance, le texte de droite, les voyants, le rétroéclairage, la mise en marche |
| FDBUS | une colonne par jauge, avec l'étalonnage (ci-dessous) |
| Manettes Thrustmaster | tous les boutons et interrupteurs (dans leur position dès l'ouverture), les axes de 0 à 1 |

!!! note "Carte pilotée par le cockpit"
    Le banc et le cockpit partagent la même carte. Quand le cockpit la pilote, un bandeau jaune le rappelle : ce que vous écrivez au banc est remplacé par les sorties du cockpit. Les entrées, elles, s'affichent normalement. Une carte que le cockpit ne fait que lire porte un bandeau bleu clair.

## Assigner une commande, sans YAML

« Assigner une commande… » (dans la barre de la page) relie une commande de la carte affichée à X-Plane. L'assignation s'écrit dans le profil chargé, celui de la barre du haut de la fenêtre ; l'assistant le rappelle à son étape 1, dans un encadré orange quand ce profil n'est pas celui de l'avion chargé dans X-Plane. Trois étapes, numérotées en haut de la fenêtre (**Actionner · Choisir · Vérifier**) ; « Précédent » et « Suivant » en bas à droite :

1. **Actionnez la commande.** Pepit reconnaît l'entrée et le type : un interrupteur reste basculé, un poussoir revient seul, un encodeur se tourne de quelques crans vers la droite, un sélecteur se parcourt position par position. Pour un interrupteur, dites dans quelle position il est maintenant (ON ou OFF) : c'est ce qui fixe le sens. Un interrupteur basculé puis remis vite ressemble à un appui de poussoir : si Pepit se trompe, corrigez avec « C'est : un interrupteur / un poussoir ». La différence compte : un poussoir envoie sa commande à chaque appui et rien au relâchement, un interrupteur envoie celle de chaque position. Pepit signale aussi une entrée déjà utilisée par le profil.
2. **Choisissez ce qu'elle fait.** Une recherche par mots-clés (« landing light », « transpondeur ») dans les fonctions du [dictionnaire](../configuration/dictionnaire.md) d'abord, puis dans les commandes et les datarefs de l'avion chargé, lus dans X-Plane. La valeur actuelle s'affiche pour un dataref. Selon le type : la commande de la position OFF (proposée d'office), les valeurs ON et OFF, le nom et la valeur de chaque position d'un sélecteur, le minimum, le maximum et le pas d'un encodeur. Un encodeur peut aussi envoyer une **commande par cran** : choisir une commande (`…_up`), et l'assistant trouve celle de l'autre sens (`…_down`, `RheostatUp09` → `RheostatDn09`). **« Changements par cran »** : 1 pour le MCP OpenCockpits, 4 pour un module KY-040 (proposé d'office sur un Nano Pepit).
3. **Vérifiez et enregistrez.** Sous le nom de la commande, **« Ce qui sera écrit »** montre le changement de `assignations.yaml` ligne à ligne, avant de l'écrire : en vert ce qui s'ajoute, en rouge l'ancienne affectation que la nouvelle remplace. « Essayer » l'envoie à X-Plane. **« Enregistrer »**, en bas à droite, l'écrit dans le dossier de l'avion (et la carte dans `config/materiel.yaml` si elle n'y est pas encore), puis recharge le profil : la commande fonctionne aussitôt. **« Assigner une autre commande »** revient alors à l'étape 1.

<figure markdown>
![Étape 1 : l'interrupteur basculé est reconnu (entrée 3), avec sa position](../assets/images/assistant-1-actionner.png)
<figcaption>Étape 1 : on bascule un interrupteur de la carte ; Pepit reconnaît l'entrée et le type, et demande sa position.</figcaption>
</figure>

<figure markdown>
![Étape 2 : la commande cliquée dans le cockpit 3D apparaît en tête](../assets/images/assistant-2-clic-cockpit.png)
<figcaption>Étape 2 : un clic sur FUEL PUMP dans le cockpit 3D du C172, et la commande apparaît en tête de « Ce qui a bougé », avec sa paire ON / OFF.</figcaption>
</figure>

<figure markdown>
![Étape 3 : « Ce qui sera écrit » montre l'ajout dans assignations.yaml, ligne à ligne](../assets/images/assistant-3-enregistrer.png)
<figcaption>Étape 3 : ce qui sera écrit est montré avant ; « Essayer » l'envoie à X-Plane, « Enregistrer » l'écrit et la commande marche aussitôt.</figcaption>
</figure>

**D'où vient chaque résultat.** Chaque ligne donne le nom (en police à chasse fixe), la description, et à droite son origine et sa sorte (« X-Plane · commande »). Trois cases filtrent la liste (le choix est retenu) :

| Étiquette | Origine |
|---|---|
| Pepit | une fonction du dictionnaire : branchement déjà vérifié |
| avion | une commande ou un dataref de l'avion chargé (`thranda/…`, `laminar/…`, `FJCC/…`) |
| X-Plane | une commande ou un dataref générique (`sim/…`) : souvent sans effet sur un avion qui a sa propre logique, comme le 146 |

Dans chaque sorte (fonction, commande, dataref), ceux de l'avion passent avant ceux d'X-Plane. Sous la liste, le nombre de résultats : au-delà de 60, précisez la recherche.

**Un nom complet collé** dans la recherche (`thranda/electrical/StarterSel`, ou `…/AnnLtA[5]`) le met en tête. S'il ne convient pas à la commande du cockpit (un dataref en lecture seule pour un sélecteur, par exemple), la ligne le dit.

Une entrée ne sert qu'à une commande :

- déjà affectée par l'assistant, elle est signalée à l'étape 1, avec ce qu'elle fait (« com1_standy_flip → sim/radios/com1_standy_flip ») et un bouton **« Supprimer cette affectation »** ; en continuant, la nouvelle affectation remplace l'ancienne ;
- utilisée dans un fichier du profil écrit à la main, l'assistant le dit et s'arrête : c'est ce fichier qu'il faut modifier.

**La commande cliquée dans le cockpit 3D.** À l'étape 2, il suffit de cliquer le bouton voulu **à la souris** dans le cockpit d'X-Plane : la commande qu'il déclenche apparaît en tête, dans l'encadré **« Ce qui a bougé »** (« ★ cliquée dans le cockpit · sim/autopilot/heading_up »), et elle est choisie. Rien à taper. Pepit s'abonne pour cela aux commandes d'X-Plane, en lecture seule : il apprend qu'une commande vient d'être déclenchée, sans jamais en déclencher lui-même. Il faut X-Plane 12.1.4 ou plus récent. Les déplacements de la vue (`sim/general/…`, `sim/view/…`) sont écartés. Les commandes que l'avion déclenche lui-même sont écartées aussi : celles qui s'activent dans la première seconde et demie, avant tout clic, et celles qui reviennent plus de 20 fois par seconde (le 146 active ainsi `sim/autopilot/pitch_sync` à chaque image). Si l'on clique plusieurs boutons, ils s'empilent, le dernier en tête, et un clic dans la liste en choisit un autre.

**Plusieurs commandes sur la même entrée.** Un seul interrupteur pour les deux phares, ou les deux essuie-glaces : choisissez la première commande (le phare gauche, par exemple en le cliquant dans le cockpit 3D), puis **« Ajouter une autre commande »** ; elle est gardée (avec sa paire ON / OFF, ou les deux sens d'un encodeur) et l'on choisit la suivante (le phare droit). Elles partent dans l'ordre. L'étape 3 montre la liste (`commande_on: [… landing_01_light_on, … landing_02_light_on]`), et « Essayer » les envoie toutes. « Retirer les commandes ajoutées » repart d'une seule. Ce n'est possible qu'avec des commandes envoyées telles quelles : pas avec une bascule suivie par un dataref d'état, une fonction du dictionnaire ou une valeur écrite.

**Carte à modes** (radio, pilote… : voir [les modes](../configuration/types.md#modes-dune-carte-modes)). L'étape 2 demande **« Dans le mode : »**, en proposant le mode où est le boîtier : mettez le boîtier dans le mode voulu, puis assignez. L'assignation ne sert alors que dans ce mode (`mode: pilote`), et ne remplace que celle du même mode. Une entrée prise dans un autre mode reste disponible ; l'assistant signale celle qui est déjà prise dans le mode choisi.

**Les valeurs qui bougent.** Certains boutons d'avion n'ont pas de commande, seulement un dataref (FUEL PUMP du C172, ENGINES START du 146) : un clic dans le cockpit 3D ne déclenche alors rien que Pepit puisse voir. Tapez un ou deux mots du bouton, en anglais (« fuel pump », « start »), puis actionnez-le **à la souris** dans le cockpit 3D d'X-Plane : Pepit écoute tout seul les datarefs de la recherche, et ceux qui bougent s'affichent dans l'encadré **« Ce qui a bougé »**, épinglé au-dessus des résultats, le plus récent en tête. Ils sont marqués « ★ a bougé (0 → 1) », ou « a bougé, revenu à 0 » pour un bouton à ressort ; un clic en choisit un. Pas de bouton à presser : l'écoute suit la recherche, et ce qui a déjà bougé reste affiché quand on la change. Pendant la première seconde et demie, ce qui bouge tout seul (température, carburant…) est écarté. Un dataref en lecture seule y apparaît aussi (il aide à comprendre ce que fait le bouton), avec la mention « lecture seule ». Seuls les datarefs de la recherche sont écoutés, 60 au plus (ceux de l'avion d'abord), jamais tout l'avion : lire en masse les valeurs d'un avion peut le faire planter. Au-delà de 60, la ligne d'état le dit : précisez la recherche. Un élément choisi reste choisi quand la liste se met à jour.

**Si X-Plane ne répond pas** à l'ouverture de l'assistant (X-Plane pas lancé, avion en cours de chargement), un encadré orange le dit : seules les fonctions de Pepit sont alors proposées, et les clics dans le cockpit 3D ne sont pas vus. L'assistant réessaie tout seul toutes les 5 secondes ; tout revient dès qu'X-Plane répond.

**Les valeurs reprises du cockpit 3D.** Pour un interrupteur ou un poussoir qui écrit un dataref, et pour chaque position d'un sélecteur, Pepit propose les valeurs vues pendant l'écoute plutôt que 0 et 1. Les datarefs des avions ne valent pas toujours 0 et 1 : `thranda/electrical/StarterSw` vaut 1 au repos et 2 actionné. Pour un sélecteur, les valeurs sont prises dans l'ordre où le cockpit 3D les a prises : tournez le sélecteur du cockpit 3D comme celui du cockpit, dans l'ordre. Le bouton **« Relever »** de chaque ligne vérifie une valeur : mettez la commande du cockpit 3D dans cette position, cliquez, et Pepit lit la valeur actuelle du dataref (une seule lecture).

Pour un interrupteur relié à une commande, Pepit propose la paire de commandes ON et OFF qu'X-Plane ou l'avion fournit (`…_on` / `…_off`, `…_set` / `…_release`…, ou `SwitchUp49` / `SwitchDn49` sur le 146 de Thranda). Une bascule (`…_toggle`) ne sert qu'à défaut de paire, et alors avec un dataref d'état : elle n'est envoyée que si l'avion n'est pas déjà dans la position de l'interrupteur. Sans cela, un aller-retour de l'interrupteur ne ferait basculer qu'une fois.

Pour un poussoir, **« Répéter tant que le bouton est enfoncé »** (cochée d'office pour un trim) renvoie la commande après 0,4 s d'appui, dix fois par seconde, puis de plus en plus vite : deux fois plus au bout d'une seconde, cinq fois au bout de 2,5 s (`repeter: 0.1` ; `acceleration: false` pour garder le même rythme). Le bouton « Essayer » se maintient alors appuyé, comme le vrai bouton.

Un poussoir peut aussi **écrire une valeur tant qu'on appuie** quand l'avion n'a pas de commande pour ce bouton, seulement un dataref. C'est le cas d'ENGINES START du 146 : `thranda/electrical/StartEngineSw` vaut 2 pendant l'appui et 1 une fois relâché. L'écoute remplit ces deux valeurs. « Essayer » se maintient appuyé.

Dans les résultats de la recherche, la description vient d'abord : « Rudder right » braque la gouverne, « Yaw trim right » est le trim.

À droite de la fenêtre, le panneau de l'assistant (replié par défaut) suivra la même règle que dans la fenêtre de Pepit : il arrive dans une prochaine version, et le menu ⋯ → « Assistant » le retire.

`assignations.yaml` reste un fichier ordinaire, qu'on peut ouvrir pour aller plus loin ; ses commentaires ne sont pas conservés quand l'assistant y ajoute une commande.

## Les assignations d'une carte

**« Voir les assignations… »** liste ce que fait chaque entrée de la carte affichée dans le profil chargé : les entrées (avec le nom de la broche sur un Arduino), la commande, son type, ce qu'elle fait dans X-Plane (commandes, datarefs, fonctions) et le fichier d'où elle vient. Cliquer une ligne encadre ses entrées en bleu sur la carte. Le tableau donne, pour chaque entrée, sa sorte en clair (poussoir, interrupteur, encodeur…), ce qu'elle fait dans X-Plane (une commande par ligne), son nom et son fichier. Pour **changer** une assignation, refaites-la avec « Assigner une commande… » (elle remplace l'ancienne), ou modifiez son fichier : **Ouvrir le fichier**, ou un double-clic sur la ligne. Les lignes de `assignations.yaml` viennent de l'assistant : **Supprimer l'assignation** l'enlève, l'entrée ne fait plus rien et redevient libre. Les autres sont écrites à la main, dans leur fichier.

<figure markdown>
![Les assignations de la carte : entrée, sorte, ce qu'elle fait dans X-Plane, nom, fichier](../assets/images/assistant-assignations.png)
<figcaption>« Voir les assignations… » : la commande assignée (entrée 3) à côté de deux commandes écrites à la main dans eclairage.yaml.</figcaption>
</figure>

## Les jauges du bus FDBUS

L'initialisation du bus se fait seule au branchement. La vue montre ensuite une colonne par jauge trouvée :

- la **valeur du cadran** dans son unité, un champ pour y placer l'aiguille et un bouton par repère ;
- l'**étalonnage**, repère par repère : on amène l'aiguille sur un repère du cadran au curseur, on saisit la valeur lue, on enregistre. Un repère qui casse le sens de la courbe apparaît en rouge ;
- le **nom et l'unité** de la jauge branchée sur la sortie : rien n'est figé dans le code, une autre jauge se règle de la même façon ;
- les paramètres du module, sa remise à zéro et le **changement d'adresse** (strap de configuration en place ; c'est la seule écriture en EEPROM que fait Pepit).

Le nom, l'unité et l'étalonnage sont gardés dans `config/fdbus.yaml`, jamais dans les modules.

Ouvrir la page pendant que le cockpit tourne ne relance pas l'initialisation du bus, et les aiguilles tenues par le cockpit ne sont pas ramenées au repos.

## Mode développement

```sh
pepit-cartes --dev
```

Pepit se relance de lui-même dès qu'un fichier Python du projet est enregistré.
