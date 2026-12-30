# Nouveautés de Pepit

Chaque version publiée a sa section : c'est le texte que Pepit affiche avant de proposer
la mise à jour (et celui de la publication sur GitHub).

## 1.2.0

**Un assistant IA dans la fenêtre, si vous le voulez**

- **Dites ce que vous voulez avec vos mots**, dans le volet de droite : « ce bouton doit
  allumer les phares », « à quoi sert l'entrée 12 ? », « pourquoi mon profil ne se charge
  plus ? ». L'assistant reconnaît le bouton que vous actionnez, cherche la commande et écrit
  les lignes du profil.
- **Rien n'est écrit sans votre accord** : le changement s'affiche ligne à ligne, avec
  « Appliquer » et « Refuser ». Vous pouvez aussi répondre « non, sur l'entrée 5 ». Un texte
  avec une faute n'est jamais proposé, et l'original de chaque fichier est gardé.
- **Il fonctionne avec votre propre clé d'API** d'Anthropic (Claude), que vous payez
  directement à l'usage. Le volet affiche une estimation de la dépense. Un abonnement à Claude
  ne donne pas de clé, mais permet toujours de brancher votre IA sur Pepit, comme en 1.1.
- **Rien ne sort de votre PC sans une question de votre part.** La page « L'assistant » de la
  documentation dit ce qui est envoyé, et où est gardée la clé.
- **Il n'agit pas sur X-Plane** : il n'envoie aucune commande et ne lit pas l'avion.
- **Il est facultatif** : Pepit reste gratuit et complet sans lui, et le volet se retire par
  le menu ⋯.
- Page Simulateur : un interrupteur s'annonçait « switch », il s'appelle maintenant
  « interrupteur », comme dans les profils.

## 1.1.0

**Écrire ses profils dans Pepit, seul ou avec une IA**

- **Une quatrième page, « Profil »** (Ctrl+4) : les fichiers de votre profil s'écrivent dans
  Pepit, sans autre éditeur. À l'enregistrement, le cockpit suit aussitôt.
- **Les fautes sont soulignées pendant que vous écrivez**, toutes à la fois, avec leur ligne
  et le nom le plus proche. Le profil entier est vérifié : carte inconnue, entrée déjà
  prise par une autre commande.
- **Pepit propose les noms** (Ctrl+Espace) : réglages, types, vos cartes, fonctions du
  dictionnaire, et les commandes et datarefs d'X-Plane s'il tourne.
- **« Voir les changements »** montre ce qui sera ajouté et retiré avant d'enregistrer.
- **Un profil en erreur s'ouvre à la bonne ligne** : bouton « Ouvrir » du bandeau rouge.
- **Votre éditeur habituel marche toujours** : un fichier modifié ailleurs est relu, et rien
  n'est écrasé si vous étiez en train de le modifier dans Pepit.
- **Un avion qui n'est pas celui du profil se voit tout de suite** : la pastille d'X-Plane
  passe à l'orange, « B462, pas l'avion du profil ».
- **Si vous avez déjà une IA** (Claude, par exemple), elle peut se servir de Pepit : elle
  reconnaît le bouton que vous actionnez, cherche la commande, écrit les lignes du profil et
  les vérifie. Elle ne peut rien envoyer à X-Plane, un texte avec une faute est refusé, et
  l'original de chaque fichier est gardé. C'est gratuit et facultatif ; le branchement
  (`pepit mcp`) est décrit dans la page « Brancher une IA » de la documentation, avec ce que
  votre IA transmet à son service.

## 1.0.0

**Le format des profils est garanti**

- **Une mise à jour ne vous obligera plus à réécrire vos profils.** Si leur format change un
  jour, Pepit les convertit lui-même.
- **Les noms des profils sont tous en français**, ceux du dictionnaire des fonctions :
  `carte`, `commandes`, `type: encodeur`, `commande_on`… Ils mélangeaient jusqu'ici le
  français et l'anglais. Le dictionnaire, lui, ne change pas.
- **Vos profils sont convertis au premier lancement**, commentaires et mise en page compris.
  Les originaux sont gardés dans `config/sauvegardes/avant-format-1/`. Pour revenir à une
  version précédente de Pepit, recopiez-les à leur place.
- **Les fautes de frappe sont signalées** : une clé inconnue est refusée, avec sa ligne et le
  nom le plus proche (« entre » inconnu ; vouliez-vous dire « entree » ?). Pepit l'ignorait
  ou répondait par un message obscur.
- **Un profil reçu de quelqu'un d'autre**, écrit pour une ancienne version, se convertit
  quand on l'ouvre, ou avec `pepit convertir`.
- **Une section `partage:`, facultative** : auteur, licence, origine et version d'un profil
  que vous donnez à d'autres.
- **La documentation** a une page « Changements de format », avec l'ancien et le nouveau nom
  de chaque réglage, et un lexique français-anglais.

## 0.9.4

**Un petit écran wifi, sans rien programmer**

- **Pepit affiche ses cadrans sur un petit écran relié à un ESP32.** Il dessine
  l'instrument et envoie l'image ; la carte ne fait que l'afficher. Changer de cadran, c'est
  changer une ligne du profil, sans toucher à la carte. Premier écran pris en charge : le
  rond DFRobot 2,2" (DFR0529, 128 × 128).
- **La carte se programme depuis Pepit** : on la branche en USB, clic droit dans la page
  Périphériques, « Programmer en carte Pepit… », puis on donne le nom et le mot de passe du
  wifi. Rien à installer ni à compiler, et aucune adresse IP à saisir : la carte trouve
  Pepit sur le réseau.
- **La page Simulateur montre les pixels envoyés à la carte**, avec la mire d'essai, la
  rotation et les marges. Pour commencer : le profil `exemple-ecran-esp32` et la page
  « Cartes Arduino et ESP » de la documentation.
- **Tablette** : si Pepit redémarre, elle reçoit l'image tout de suite, sans qu'il faille
  recharger la page.

## 0.9.3

**La documentation en anglais**

- **Toute la documentation existe en anglais** : https://pierreznet.github.io/pepit/en/.
  Un sélecteur de langue, en haut du site, passe d'une langue à l'autre sur la même page.
  Les profils YAML et les noms du dictionnaire restent en français dans les deux langues :
  c'est le format des fichiers.
- **Les petits écrans s'affichent à leur taille** dans la page Simulateur : l'aperçu d'un
  écran ne dépasse plus sa définition, agrandie d'un facteur entier pour les tout petits
  (un OLED de 128 × 64 points s'affiche en 384 × 192, points nets).

## 0.9.2

**L'écran des cartes wifi dans Pepit**

- **La page Simulateur montre l'écran des cartes wifi** qui dessinent elles-mêmes
  (afficheur carburant, carte des vitesses, compas), tel que la carte le dessine avec les
  valeurs envoyées, au lieu d'une liste de nombres. La mire d'essai s'y voit aussi, sans
  la carte ni X-Plane.
- La carte dit quel programme elle fait tourner par `programme:` dans `materiel.yaml`
  (par exemple `programme: compas_bae146`). Les cartes du 146 et le compas du C172
  l'ont déjà.
- **Le DME s'affiche comme les autres écrans** : l'écran à gauche, les réglages à
  droite. C'est maintenant la règle pour toute vue d'écran.

## 0.9.1

**L'assistant d'assignation et les interrupteurs du 146**

- **Les interrupteurs de Thranda ont leur paire ON / OFF** : `SwitchUp49` pour ON,
  `SwitchDn49` pour OFF, quelle que soit celle cliquée dans le cockpit 3D. Plusieurs
  peuvent donc s'enchaîner sur un seul interrupteur du cockpit (CONT IGN A et B, par
  exemple) avec « Ajouter une autre commande ».
- **Les commandes que l'avion déclenche lui-même ne passent plus pour des clics** : le 146
  active `pitch_sync` et `wing_leveler` à chaque image, et elles s'affichaient en tête de
  « Ce qui a bougé » (« 3030 fois »). Elles sont écartées.
- Corrigé : un état sans rapport avec la commande (`master_caution`) était proposé pour
  une bascule.
- Corrigé : une apostrophe s'affichait `&#x27;` dans les messages de l'assistant.
- La documentation a de nouvelles captures d'écran : la fenêtre, les mires du radar et
  du CDU, les pages Cartes et Périphériques, l'assistant d'assignation.

## 0.9.0

**Une nouvelle présentation**

- **Une seule fenêtre pour les trois pages.**
  - À gauche, un rail : Simulateur, Cartes, Périphériques (toujours Ctrl+1, 2, 3).
  - En haut, une barre commune à toutes les pages : le profil chargé, l'état d'X-Plane et
    des cartes, « Relire le profil », « Lancer X-Plane », et un menu **⋯** (mises à jour,
    thème, langue, rapport de diagnostic, quitter).
  - En bas, le journal replié et la légende des pastilles, la même partout.
- **Le profil se choisit d'un clic** sur son nom, en haut. Le même menu porte « Suivre
  l'avion d'X-Plane » (l'ancienne case « Changer de profil avec l'avion d'X-Plane ») et
  « Nouveau profil… ».
- **Mêmes couleurs, mêmes boutons partout**, en sombre comme en clair. Une erreur de
  carte s'explique dans un encadré rouge, sous le nom de l'instrument.
- **Rien n'est coupé sur un écran de 1280 × 800**, en français comme en anglais. Quand la
  place manque, la page Cartes passe ses deux colonnes l'une sous l'autre.
- **Page Simulateur : chaque écran et chaque jauge a sa mire d'essai**, envoyée au matériel
  même sans X-Plane :
  - la mire TEST du radar météo ;
  - une page à la manière du FMC du 146 sur le CDU ;
  - les repères d'étalonnage balayés par l'aiguille d'une jauge ;
  - des valeurs fixes sur la planche et les cartes IOCP (nouvelle clé `essai:`) ;
  - etc.
- **La page Simulateur montre ce qui part au matériel** : l'écran du radar tel que la carte
  le dessine, le cadran de chaque jauge avec son aiguille. Deux réglages facultatifs
  accordent le dessin au vrai cadran : `course` et `rotation`. L'IVSI du 146 est tourné
  d'un quart de tour.
- **Page Périphériques** :
  - onglets USB et Wi-Fi avec leur nombre ;
  - « Simulation seule » et « Débranchés » ;
  - un menu « Colonnes » pour montrer ou cacher des colonnes, retenu pour chaque onglet.
- **Assistant d'assignation** :
  - trois étapes nommées en haut : Actionner, Choisir, Vérifier ;
  - l'origine de chaque résultat dite en clair (« X-Plane · commande ») ;
  - avant d'enregistrer, **« Ce qui sera écrit »** montre le changement d'`assignations.yaml`
    ligne à ligne, en vert ce qui s'ajoute, en rouge ce qui est remplacé.
- **La place de l'assistant IA** : un panneau à droite, replié. Il arrive dans une
  prochaine version (voir la feuille de route). Menu ⋯ → « Assistant » le retire.
- Vos profils ne changent pas.

## 0.8.1

**Une seule icône**

- Le menu d'Ubuntu n'a plus qu'une icône, **« Pepit »**, au lieu de trois : elle ouvre la
  dernière page affichée (ou ramène la fenêtre au premier plan si Pepit tourne déjà). Un
  **clic droit** sur l'icône propose Simulateur, Cartes et Périphériques. Les anciennes
  entrées disparaissent à la mise à jour.
- Les commandes `pepit-simulateur`, `pepit-cartes`, `pepit-peripheriques` ne changent pas ;
  `pepit-app` ouvre la dernière page.

## 0.8.0

**Pepit parle anglais**

- **Toute l'interface existe en anglais** : les trois pages, l'assistant d'assignation, les
  messages d'erreur des profils, les états des cartes, la ligne de commande.
- **Menu de l'icône → « Langue »** : comme le système (par défaut : français si le bureau
  est en français, anglais sinon), Français ou English. Le changement s'applique au
  redémarrage, que Pepit propose.
- **Les profils ne changent pas** : fichiers et clés YAML, dictionnaire des fonctions
  restent en français dans toutes les langues ; vos libellés s'affichent tels que vous les
  avez écrits. Le journal technique reste lui aussi en français.
- Les compteurs s'accordent : « 1 moteur », « 2 moteurs » au lieu de « 2 moteur(s) ».
- Corrigé : une carte perdue renvoyait à un bouton « Rechercher » qui n'existe pas ;
  c'est « Actualiser ».
- Pour qui veut traduire Pepit dans une autre langue : page « Contribuer » de la doc.

## 0.7.1

**Le cockpit physique fait foi, volets compris**

- **Levier à crans** (`lever_axis`) : un axe d'une manette pose un levier de l'avion sur
  un cran. Sur le 146, le levier des volets de la TCA Q-Eng (axe 2) pilote ses cinq crans,
  0°, 18°, 24°, 30° et 33°. Au démarrage, X-Plane prend la position du levier physique sans
  qu'on ait à y toucher. Si l'avion se recharge sur un autre cran, Pepit le corrige, et le
  panneau montre un écart qui persiste. À faire une fois : désaffecter l'axe des volets
  dans les réglages joystick d'X-Plane.
- **« Réaligner le cockpit »** (page Simulateur) : renvoie à X-Plane la position de tout
  le matériel (interrupteurs, sélecteurs, manettes, leviers), comme à la connexion.
- Corrigé : l'horizon du 146 se retournait d'un demi-tour quand l'avion penchait à gauche
  (inclinaison négative). L'aiguille de roulis aussi.
- Planche du 146, comparée au cockpit de Thranda en vol :
  - la croix du directeur de vol n'apparaît que lorsqu'il y a un mode à suivre ;
  - la fenêtre GND SPEED du HSI montre la vitesse calculée par le DME, et s'éteint sans DME ;
  - le voyant YD orange du FMA (amortisseur de lacet hors service) rejoint le bloc de voyants ;
  - les index de l'anémomètre sont ceux de Thranda : la consigne est le triangle jaune,
    les trois pinules du bord (blanche, orange, jaune) sont à leur place, chacune avec son
    point de départ relevé dans le cockpit 3D ;
  - la ligne verticale en trop de l'horizon est retirée ;
  - le radioaltimètre n'affiche que les centaines de pieds, et peut s'éteindre (entrée
    `allume`, à brancher).

## 0.7.0

**Un code plus propre : la logique sort des fenêtres**

Peu de changements à l'écran : cette version prépare la suite. Ce que les fenêtres
calculaient elles-mêmes est sorti et testé à part, et les plus gros fichiers sont découpés.

- **L'interface ne se fige plus** pendant l'envoi d'une série de trames à une carte (page
  Cartes, jauges FDBUS) : les trames partent espacées sans bloquer la fenêtre. Une
  écriture ratée (carte débranchée) est signalée une seule fois.
- **L'assistant d'assignation** : le repérage de ce qui bouge dans le cockpit 3D, les
  conflits d'entrées et « Essayer » sont sortis de la fenêtre et testés. Le compteur
  « cliquée N fois » repart de zéro à chaque nouvelle commande.
- **Le DME, la manette des gaz, les broches du Nano, les sorties de la Master Card** :
  calculés hors de l'interface.
- **Un seul journal** pour toutes les pages, au lieu de cinq copies.
- Corrigé : l'encadré « Nouvelle carte : et maintenant ? » s'affichait sur une carte que
  le profil chargé utilise déjà (le MCP du 146, par exemple).
- Corrigé : le rapport de diagnostic pouvait échouer quand l'avion chargé était illisible.
- Corrigé : un plantage possible à la fermeture du canal qui transmet la page demandée à
  Pepit déjà ouvert.
- **Feuille de route** : le petit relais à lancer sur le PC de jeu (Windows ou Linux), qui
  donne à Pepit sur une autre machine tout le catalogue de l'assistant et l'écran du FMC,
  passe dans la 0.6. Après la 1.0 : un assistant IA, en option, qui écrit les profils à
  votre demande.

## 0.6.8

**X-Plane ne démarre plus sans réseau à cause de Pepit, des sélecteurs plus lisibles**

- Corrigé : Pepit pouvait recevoir de Linux, par hasard, l'un des ports d'X-Plane (49000
  à 49010). Lancé ensuite, X-Plane coupait tout son réseau (« Échec de l'initialisation
  de la connectivité réseau UDP ») et plus aucune commande n'arrivait : boutons, MCP,
  manettes. Pepit ne garde plus jamais ces ports.
- La documentation explique comment les réserver pour qu'aucun autre programme ne les
  prenne (page Simulateur, « X-Plane démarre sans réseau »).
- Un sélecteur s'affiche dans l'ordre de son bouton (celui des valeurs écrites dans
  X-Plane : 1, 2, OFF, 3, 4 pour le démarreur du 146), et sa description dit quelle
  entrée donne chaque position.

## 0.6.7

**Le RMI du 146 dessiné dans Inkscape, et un bloc de voyants sur la planche**

- **RMI du BAe 146 redessiné dans Inkscape** : rose, aiguille simple et aiguille double,
  compteurs DME-1 et DME-2 à tambours, obturateur sans DME, drapeaux sans X-Plane, source
  VOR ou ADF de chaque aiguille. La version dessinée par Pepit reste au catalogue
  (`exemple.rmi`).
- **Des voyants d'annonce sur la planche** (nouveau modèle `voyants`), dessinés comme le
  panneau d'annonces. Un voyant peut être entier ou partagé en deux moitiés, chacune avec
  sa légende et son entrée, et a son cadre métallique s'il le faut. La nuit, un voyant
  allumé garde son éclat.
- **Profil du 146** : un bloc de 2 rangées de 10 voyants en haut de la planche. On y
  trouve ATT/HDG, CAT 2/3, YD, AP engagé et l'alarme AP, les spoilers et les aérofreins,
  GSL/LOC DEV, ainsi que les voyants du FMA que le MCP ne montre pas : GA, PITCH, ROLL,
  SYNC, défauts de trim, RNAV, NAV 1/2 couplée, captures armées et radiobalises. Ils
  sont branchés sur les voyants de Thranda, relevés dans le cockpit 3D (à confirmer en
  vol).
- **Cadran SVG** : un texte peut n'afficher qu'un chiffre d'une valeur, comme le tambour
  d'un compteur (`chiffre:`), ou un mot selon la valeur (`texte: {0: VOR, 1: ADF}`) ; la
  part d'ombre des projecteurs se règle (`ombre: {boule: 0.5}`).
- **Planche** : chaque cadran posé peut avoir ses propres valeurs de mire (`essai:`),
  par exemple un seul circuit de freins en pression.

## 0.6.6

**Les instruments du 146 dessinés dans Inkscape, et la planche éclairée la nuit**

- **Pression des freins, anémomètre, horizon et HSI du BAe 146 redessinés dans Inkscape**
  (SVG), plus fidèles. L'anémomètre a son aiguille rayée de vitesse maximale, son index
  de consigne et ses trois index réglables, branchés sur ceux de l'avion. L'horizon a sa
  boule vue par la fenêtre, le directeur de vol, le glide, le localizer et les drapeaux.
  Le HSI a sa rose, sa flèche de route, sa barre d'écart, le TO/FROM, l'aiguille RNAV et
  les fenêtres MILES et GND SPEED. Les versions dessinées par Pepit restent au catalogue
  (`exemple.*`).
- **La nuit sur la planche** : de jour, les cadrans gardent leurs couleurs. La nuit, la
  lampe des instruments fait luire les graduations et les aiguilles, selon le bouton de
  rétroéclairage de l'avion, et s'éteint sans courant. Les projecteurs du poste éclairent
  aussi faiblement le tableau : boîtiers et fixations restent visibles. Le passage du jour
  à la nuit se fait en fondu.
- **Réglage de la lumière de l'écran** dans l'onglet de la planche : selon X-Plane, jour
  ou nuit forcés, et l'intensité de la lampe. Le réglage est gardé.
- **Plus de possibilités pour un cadran SVG** :
  - un texte du dessin peut afficher une valeur (`texte: "0.0"`) ;
  - un élément qui bouge peut être vu par une fenêtre (`fenetres`) ;
  - un drapeau peut n'apparaître que sans X-Plane (`visible: absent`) ;
  - un élément peut avoir une position de repos (`repos`) ;
  - la lampe peut éclairer une partie d'une pièce mobile, comme les graduations de la
    boule sans le ciel ni la terre ;
  - les projecteurs peuvent laisser le fond d'un instrument dans l'ombre (`ombre`) ;
  - les calques se superposent dans l'ordre du document, comme dans Inkscape.
- Corrigé : la page Simulateur débordait de la fenêtre avec une planche de nombreux
  cadrans ; les images des cadrans manquaient dans la documentation en ligne.

## 0.6.5

**Des instruments dessinés sur les écrans du cockpit : cadrans et planches de bord**

- **Pepit dessine des instruments** sur un écran du cockpit, une tablette ou un moniteur
  derrière une façade découpée, sans vue d'X-Plane : X-Plane n'envoie que des valeurs et
  ne perd aucune image par seconde. Les aiguilles glissent entre deux valeurs, environ 30
  images par seconde.
- **Un catalogue de cadrans**, comme le dictionnaire des fonctions : chaque instrument se
  décrit une fois (ce qu'il lit, ses échelles), puis se pose sur une planche (type
  `planche`, position en mm). Premiers cadrans, inspirés du BAe 146 : anémomètre avec
  anneau Mach, horizon avec directeur de vol, HSI, RMI avec compteurs DME,
  radioaltimètre, pression des freins, vibrations des moteurs.
- **Un cadran sans écrire de code** : un cadran rond ou des échelles verticales se
  décrivent entièrement en YAML, ou se dessinent dans Inkscape (SVG) : on nomme les pièces
  qui bougent, le YAML dit comment elles tournent, glissent ou s'allument.
- **Profil du BAe 146** : la planche du commandant (ASI, ADI, RAD ALT, RMI, HSI, freins,
  vibrations), dans l'onglet « Planche du commandant » de la page Simulateur ; la case
  « Mire » donne des valeurs d'essai pour caler l'image dans la découpe.
- **Ligne de commande** : `pepit cadrans` liste le catalogue ; `--images` en fait une image
  par cadran, `--svg` un point de départ pour Inkscape.
- **Dictionnaire** : les instruments du commandant (horizon, HSI, gisements et DME des
  NAV et ADF, radioaltimètre, vitesse sol…), et sur le 146 la pression des freins et la
  vibration des moteurs.
- Documentation : nouvelle page « Cadrans et planches de bord », pour décrire un cadran,
  le dessiner dans Inkscape et enrichir le catalogue.

## 0.6.2

**Les boutons de n'importe quel joystick USB assignables**

- **Tout joystick USB devient une carte** : les boutons d'une paire de MFD Thrustmaster,
  d'un boîtier de boutons ou de tout autre joystick s'assignent dans la page Cartes, comme
  ceux d'une carte de cockpit (nouveau produit `JOYSTICK`, reconnu par sa puce USB). Utile
  surtout quand X-Plane tourne sur une autre machine : il ne voit pas la manette, Pepit la
  relie.
- Page Périphériques : un joystick y est noté « X-Plane, ou Pepit : page Cartes ».

## 0.6.1

**Clair ou sombre au choix, et revenir sur un « Non » aux mises à jour**

- **Thème au choix** : menu de l'icône Pepit → « Thème » : comme le système, clair ou
  sombre. Appliqué tout de suite, sans relancer. Clair et sombre ont le même aspect sur
  toutes les machines, quel que soit le bureau ; « comme le système » reprend ses couleurs
  (fond blanc si le bureau est en mode clair).
- **Les mises à jour, même après un « Non »** : la case « Chercher les nouvelles versions
  au lancement » (menu de l'icône) change la réponse donnée au premier lancement. Cochée,
  Pepit vérifie aussitôt.
- **Page Périphériques** : la commande d'installation de l'assistant « Autoriser » donne
  le bon chemin pour une version installée
  (`sudo ~/.local/share/pepit/courante/bin/pepit-installer`).

## 0.6.0

**X-Plane sur une autre machine, et le GNS 430 sur l'écran du radar**

- **Pepit trouve X-Plane tout seul sur le réseau** : X-Plane annonce sa présence chaque
  seconde, et Pepit s'y relie, qu'il tourne sur la même machine ou sur un autre PC
  (Windows ou Linux). Premier pas vers Pepit sur un mini-PC ou une Raspberry Pi dans le
  cockpit, X-Plane sur le PC de jeu.
- **Bouton « Réglages X-Plane »** (page Simulateur, à la place de « … ») : l'exécutable
  d'X-Plane, et son adresse (automatique, cette machine, ou une autre machine du réseau).
  Changer d'adresse ne coupe pas les cartes.
- **X-Plane sur une autre machine** : la page dit où il est, « Lancer X-Plane » se grise,
  et l'assistant d'assignation explique qu'il ne propose alors que les fonctions du
  dictionnaire (l'API web d'X-Plane n'accepte que les connexions de sa propre machine).
- **Le GNS 430 sur l'écran du radar** (nouveau type `gns430`) : Pepit redessine sa page NAV
  (COM, VLOC, CDI, DIS, DTK, BRG, GS, TRK, ETE) sur l'écran 480 × 320 du radar, avec
  l'autre radio et le transpondeur dessous. Le même écran sert au radar du BAe 146 et au
  430 du C172, selon le profil chargé. Il faut téléverser le nouveau programme de l'écran
  (`arduino/radar_bae146`), qui dessine aussi le radar plus vite.
- **Profil C172** : le compas magnétique wifi et la page du 430.

## 0.5.0

**La fiabilité : plus rien ne se perd**

- **Un bandeau rouge pour toutes les erreurs**, en haut de la fenêtre, quelle que soit la
  page : carte qui ne répond plus, écriture impossible, profil invalide, erreur imprévue.
  « Détails… » les montre toutes ; une erreur de profil s'efface une fois le profil corrigé.
- **Une erreur de profil dit dans quel fichier, à quelle ligne**, et le bandeau propose de
  l'ouvrir (« Ouvrir manettes.yaml ») : la commande en cause, une erreur YAML, une carte.
- **Le journal de Pepit** : `~/.local/state/pepit/pepit.log`, avec la pile de chaque erreur
  imprévue ; le rapport de diagnostic en joint la fin.
- **Plus d'erreurs silencieuses** : une erreur imprévue dans une fenêtre ou dans un fil de
  fond (lecture d'une carte, liste d'X-Plane de l'assistant) s'affiche au lieu de laisser
  une carte muette ou un « chargement… » sans fin.
- **La page Cartes montre le profil chargé**, celui où l'assistant écrit les assignations
  (« Profil : c172 (C172) — changer »), et s'il est invalide.
- **Assistant d'assignation : les valeurs qui bougent sont écoutées toutes seules.** Plus de
  bouton « Repérer les valeurs » : on tape un ou deux mots du bouton (« fuel pump ») et on
  l'actionne dans le cockpit 3D ; ce qui bouge s'affiche en tête.
- **Assistant : X-Plane absent à l'ouverture** (avion en chargement), il le dit clairement et
  réessaie toutes les 5 s, au lieu de ne proposer que les fonctions de Pepit jusqu'à la
  fermeture de la fenêtre.
- **Les boutons de Qt en français** : « Oui », « Non », « Annuler ».

## 0.4.1

**La version à l'écran, les mises à jour visibles**

- **La version du programme de la carte s'affiche à l'écran au démarrage** : « Pepit Nano v4 »
  ou « Pepit D1 mini v4 », puis « en attente... ». On voit tout de suite s'il faut la
  reprogrammer (idée d'un utilisateur du forum). Programme des cartes : version 4.
- **Une nouvelle version se voit dans la fenêtre** : un bandeau bleu en haut, sur les trois
  pages, avec « Voir les nouveautés et mettre à jour » ; plus besoin d'ouvrir le menu de
  l'icône.
- **« Quoi de neuf » après une mise à jour** : au premier lancement de la nouvelle version,
  Pepit montre ce qui a changé depuis la version d'avant.
- L'accélération des molettes est vérifiée de bout en bout par un test : un encodeur KY-040
  tourné vite sur `pa.cap.molette` envoie la commande 3 fois par cran, puis 10 fois.

## 0.4.0

**Un seul vocabulaire : le dictionnaire des fonctions**

- Les molettes, radios et boutons du boîtier sont dans le dictionnaire d'X-Plane :
  `radio.com1.mhz`, `radio.com1.echange`, `pa.cap.molette`, `calage.molette`… Utilisables
  partout : dans un boîtier, et dans la forme détaillée (`fonction: pa.cap.molette` sur un
  encodeur). Nouveaux champs du dictionnaire : `commande_plus` / `commande_moins` (une
  molette), `acceleration`, et `echelle` appliquée d'office par un écran (kHz → MHz).
- Le boîtier n'est plus qu'un raccourci : il prend les noms du dictionnaire, et son écran
  ses `valeurs`. **Les noms courts de la 0.3 (`com1_mhz`, `ap_heading`…) ne sont plus
  acceptés** : `radio.com1.mhz`, `pa.cap.molette`… à la place (tableau de correspondance
  dans la page « Types de commandes »). Un test vérifie que le boîtier donne exactement
  le cockpit écrit en forme détaillée.
- Un boîtier à un seul mode prend les lignes d'écran de ce mode.
- `pepit fonctions --verifier` : les noms du dictionnaire (et d'un profil) comparés à
  ceux d'X-Plane lancé.

## 0.3.1

**Toutes les cartes du cockpit dans la page Cartes**

- Les cartes que le cockpit relie lui-même ont leur rubrique, « Reliées par le cockpit » :
  le radar en série, les afficheurs Arduino et ESP en IOCP (wifi ou câble), la tablette.
  Pour chacune : son état, sa liaison, ce qu'elle a dit d'elle, les trames et variables
  échangées, et « Tout lui renvoyer (essai) ».

**Plus fluide**

- Plus de sablier de GNOME pendant plusieurs secondes en ouvrant une page de Pepit déjà
  lancé depuis le menu ou le dock.
- L'image de la tablette se calcule hors du fil de l'interface : l'interface ne se fige
  plus quand les voyants clignotent.
- Les profils se lisent plus vite.
- Une sentinelle note les blocages de l'interface (où, et combien de temps) dans
  `~/.local/state/pepit/lenteurs.log`, ainsi qu'un démarrage lent étape par étape ; le
  rapport de diagnostic reprend les derniers.

## 0.3.0

**Un boîtier à plusieurs modes**

- Nouveau type `modes` : un même boîtier sert à plusieurs choses, comme une Octavi. Un
  appui sur un bouton passe du mode radio au mode pilote automatique ; les encodeurs font
  autre chose dans chaque mode (`mode: pilote`), sans saut au changement ; l'écran montre
  ce qu'ils règlent ; une LED par mode le confirme. Profil d'exemple :
  `exemple-nano-modes` (radio, pilote, NAV1 sur trois encodeurs).
- Le boîtier se décrit mode par mode, encodeur par encodeur (`type: boitier`) :
  `enc2: {turn: com1_mhz, push: {mode: pilote}}`, avec un vocabulaire prêt à l'emploi
  (fréquences, pilote automatique, calage). Tutoriel : « boîtier à modes ». Deux profils
  d'exemple : `exemple-nano-modes`, et `exemple-boitier-ifr` (COM1, COM2, ILS, pilote
  automatique, à la manière d'une Octavi IFR-1).
- Tourner vite accélère les encodeurs à commandes (×3, puis ×10) : cap, altitude, vitesse
  du pilote automatique, course, calage ; pas les fréquences (`accel:` pour changer).
- L'assistant demande le mode : mettez le boîtier dans le mode voulu, puis assignez.
- Programme générique des cartes, version 3 : des sorties pour les LED. Pepit propose la
  mise à jour dans la page Cartes (« Programmer cette carte… »).

**Plus facile à prendre en main**

- Une carte vue pour la première fois s'ouvre avec « Nouvelle carte : et maintenant ? ».
- Clic droit sur une carte (page Cartes) : assigner, voir les assignations, programmer,
  renommer. Sur un instrument (page Simulateur) : ouvrir son fichier. Sur un périphérique :
  autoriser l'accès.
- « Programmer la carte » dit d'abord ce que contient la carte : le programme générique
  (et sa version), un autre programme (« PEPIT RADAR… » : il faut cocher « Je veux
  effacer ce programme » pour continuer), rien, ou une carte utilisée par le cockpit. Le
  modèle n'est plus choisi par défaut quand Pepit ne le connaît pas ; un Arduino Mega est
  refusé (pas de programme générique pour lui).
- Page Périphériques : une carte que Pepit reconnaît porte ce nom plutôt que celui de sa
  puce USB (« USB2.0-Serial ») : la carte du profil qui l'utilise (« radar »), ou ce que la
  carte a dit d'elle (« Wemos D1 mini (Pepit) »). La colonne « Pepit » précise le profil.
- Arduino Nano R4 reconnue (à programmer avec l'IDE Arduino pour l'instant).
- L'icône de Pepit dans le dock d'Ubuntu, au lieu d'une roue dentée.
- Un périphérique sans numéro de série (puce CH340) porte le nom de sa prise USB : la page
  Périphériques le dit, pour qu'une autre carte branchée sur la même prise ne surprenne pas.

## 0.2.0

**Assigner sans chercher les noms**

- Dans l'assistant « Assigner une commande… », cliquez simplement le bouton voulu à la
  souris dans le cockpit 3D d'X-Plane : sa commande apparaît en tête et se trouve choisie
  (X-Plane 12.1.4 ou plus récent ; Pepit ne fait qu'écouter, il ne déclenche rien).
- Plusieurs commandes sur une même entrée : « Ajouter une autre commande », par exemple
  les deux phares ou les deux essuie-glaces sur un seul interrupteur. En YAML :
  `command_on: [a, b]`.
- Interrupteur ou poussoir : si la détection se trompe, « C'est : un interrupteur / un
  poussoir » la corrige. La paire …_on / …_off est proposée pour les bascules d'X-Plane
  (…_tog, monitor_audio_nav1…).
- L'assistant dit dans quel profil il écrit, et ce que fait déjà une entrée assignée.
- « Voir les assignations… » (page Cartes) : ce que fait chaque entrée d'une carte, d'où
  ça vient ; supprimer une assignation, ouvrir son fichier.

**Profils d'avion**

- « Créer le profil du C172… » quand l'avion chargé dans X-Plane n'a pas encore de
  profil. Nouveau profil d'essai : Cessna 172 (radio COM1 sur Arduino, gaz et mélange sur
  le Thrustmaster TCA).
- La liste des profils est rangée en rubriques (avions d'X-Plane, avions simulés,
  exemples) et se met à jour toute seule.
- Un fichier du profil modifié dans un éditeur est relu tout seul.
- Dictionnaire d'X-Plane : le mélange (`moteur1.melange`…), pour une manette de mélange.

**Cartes Arduino**

- `product: PEPIT-GENERIQUE` pour les cartes au programme générique (Nano, D1 mini) ;
  l'ancien nom `PEPIT-NANO` reste accepté.
- Une carte qui démarrait encore au branchement est réinterrogée ; « Actualiser » la
  réinterroge à la demande.
- Console série dans la page Cartes : ce que la carte envoie, et une ligne à lui envoyer.

**Aide et fiabilité**

- Rapport de diagnostic pour le forum (menu de l'icône Pepit) : tout ce qu'il faut pour
  aider à distance, rien de personnel.
- Libellés et infobulles plus clairs dans les trois pages.
- Messages d'erreur plus précis (carte non déclarée : le fichier et les cartes connues).
- Une vue qui ne peut pas s'afficher est signalée sans empêcher le reste du profil de se
  charger.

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
