# La page Périphériques

```sh
pepit-peripheriques
```

La page Périphériques montre tout ce qui est branché en USB ou connecté en wifi : où, depuis quand, et si Pepit peut s'en servir. Elle sert à comprendre pourquoi une carte n'apparaît pas, et à lui ouvrir l'accès d'un clic.

La barre de la page porte :

- deux onglets côte à côte, **USB (n)** et **Wi-Fi (n)**, et un résumé (« 3 branchés · surveillance en direct ») ;
- **« Simulation seule »** : seulement le matériel de simulation (cartes de cockpit, joysticks, manettes) ; le reste (clavier, souris, webcam…) est caché ;
- **« Débranchés »** : montre aussi les périphériques déjà vus, débranchés, grisés ;
- **« Colonnes : 8 / 11 »** : un menu à cases pour montrer ou cacher des colonnes. Aucune donnée ne disparaît : une colonne cachée reste à un clic. Le choix est retenu, pour chaque onglet ;
- **« Actualiser »** : la liste se met à jour toute seule à chaque branchement ; le bouton la refait à la demande.

<figure markdown>
![La page Périphériques : onglets USB et Wi-Fi, « Simulation seule », « Débranchés », « Colonnes », et la liste des périphériques](../assets/images/peripheriques.png)
<figcaption>L'onglet USB : un concentrateur et un adaptateur série, avec leur accès et leur historique.</figcaption>
</figure>

## L'onglet USB

Une ligne par périphérique déjà vu, les branchés en tête (matériel de simulation d'abord) :

| Colonne | Contenu |
|---|---|
| pastille | **vert** accessible, **orange** accès partiel, **rouge** accès refusé, **gris** branché sans nœud utile (concentrateur, webcam), ou débranché (la ligne est alors grisée) |
| Périphérique | fabricant et produit, tels que le périphérique les annonce |
| Accès | « ouvert », « autorisé » (par le bouton ci-dessous), ou le bouton **Autoriser** |
| Pour Pepit | ce que Pepit en fait : « OpenCockpits MCP », « joystick (X-Plane, ou Pepit : page Cartes) », « concentrateur USB »… |
| VID:PID, Port | identifiants USB et prise (`1-4.4` : prise 4 du concentrateur branché en 4) |
| Vitesse, Courant | vitesse USB et courant demandé : un périphérique gourmand derrière un concentrateur non alimenté peut mal fonctionner (cachées au départ) |
| Branché, Première fois, Dernière fois | l'historique (« Première fois » cachée au départ) |

Les fichiers de `/dev` du périphérique (`hidraw3 ✓`, `event23 ✓`, `ttyUSB0 ✗`) s'affichent au survol de la colonne Accès.

L'accès ne porte que sur les nœuds dont Pepit se sert : une manette Thrustmaster se lit par son nœud joystick (`event`), même si son nœud `hidraw` est fermé. Tout joystick, manette des gaz ou palonnier compte comme matériel de simulation, quel que soit son fabricant.

Un clic droit sur un périphérique débranché propose **« Oublier ce périphérique »** : il disparaît de l'historique, et reviendra s'il est rebranché.

Le **journal** de Pepit, dans le pied de la fenêtre, note chaque branchement, débranchement et changement d'accès.

## L'onglet Wi-Fi

Une ligne par [carte wifi](../materiel/cartes-wifi.md) déjà connectée au cockpit :

| Colonne | Contenu |
|---|---|
| pastille | **vert** connectée et déclarée par le profil chargé, **orange** connectée mais le profil ne la déclare pas, **gris** déconnectée |
| Carte, Sert | la ou les cartes du profil qu'elle sert (`ecran_vitesses`), reconnues aux variables qu'elle demande |
| Variables IOCP | les variables demandées par la carte à sa connexion (« 210 à 223 ») |
| Adresse IP | donnée par la box : elle peut changer d'un jour à l'autre |
| Adresse MAC, Fabricant | l'identité stable de la carte, lue dans la table réseau du PC ; `40:f5:20…` désigne Espressif (ESP8266, ESP32) (« Fabricant » cachée au départ) |
| Connectée, Première fois, Dernière fois | l'historique (« Première fois » cachée au départ) |

Une carte IOCP n'annonce ni nom ni numéro de série : Pepit la reconnaît à son adresse MAC. Les cartes wifi se connectent au serveur IOCP que la page Simulateur ouvre pour les cartes déclarées par le profil : si le profil chargé n'en déclare aucune, aucun serveur n'est ouvert et l'onglet le signale.

## Nommer un périphérique

**Sans rien faire**, une carte que Pepit reconnaît porte déjà un nom parlant plutôt que celui de sa puce USB (« USB2.0-Serial ») : la carte du profil qui l'utilise (« radar »), ou ce que la carte a dit d'elle au sondage (« Wemos D1 mini (Pepit) »). Ce nom est retrouvé à chaque fois : il suit la carte, quelle que soit sa prise.

**Pour choisir un nom vous-même** : double-clic sur le nom, ou clic droit puis « Renommer… » : le nom choisi (par exemple « Écran des vitesses (LilyGo) » à la place de « Silicon Labs CP2104 USB to UART Bridge Controller ») s'affiche en gras, ici et dans la [page Cartes](banc.md). Le nom annoncé par le périphérique reste visible au survol ; « Reprendre le nom annoncé » efface le nom choisi.

Les noms choisis sont gardés dans `~/.config/pepit/noms.yaml`, par identité du périphérique : numéro de série, ou prise pour une carte qui n'en a pas (USB), adresse MAC (wifi). Sans numéro de série (puce CH340, la plupart des clones d'Arduino), le nom est donc celui de la prise : la page l'affiche « D1 mini (nom de la prise 1-14) », et une autre carte du même modèle branchée là le portera aussi. Une même carte branchée en USB et connectée en wifi (une LilyGo, par exemple) a deux identités : nommez-la dans les deux onglets.

## En fond

Pepit suit les branchements en direct, page ouverte ou non (par les événements du noyau, sans droit particulier). Quand une carte de cockpit est branchée :

- la page Cartes se met à jour ;
- si Pepit n'y a pas accès, une bulle de la barre du haut le signale.

L'historique est gardé dans `~/.local/state/pepit/peripheriques.yaml` : première et dernière fois, ports (ou adresses IP) successifs, nombre de branchements. Une carte sans numéro de série (le cas des cartes OpenCockpits et EFDE) y est reconnue par sa prise : branchée ailleurs, elle compte comme une autre carte.

## Autoriser un périphérique

Sous Linux, beaucoup de périphériques ne sont accessibles qu'à `root`. Le bouton **Autoriser** ouvre l'accès à un modèle de périphérique (son VID:PID) pour l'utilisateur assis devant le PC, sans mot de passe et sans rebrancher.

Il demande une **installation unique** (voir [Installation](../demarrage/installation.md#lacces-aux-cartes)) : tant qu'elle n'est pas faite, un bandeau jaune le rappelle et les boutons sont grisés.

- Le bouton n'apparaît que sur les lignes dont un nœud utile est fermé, et n'ouvre que ces nœuds-là.
- Pour un périphérique qui n'est pas du matériel de simulation, Pepit demande confirmation : un clavier autorisé serait lisible par tout programme de votre session.
- Le résultat s'inscrit dans le journal, et la pastille passe au vert.

Les modèles autorisés sont rangés dans `/etc/udev/rules.d/70-pepit-autorises.rules`, une ligne par modèle et par type de nœud. Pour en retirer un :

```sh
pkexec /usr/local/libexec/pepit-autoriser retirer VID PID     # ex. retirer 10c4 ea60
```

Le retrait vaut au prochain branchement du périphérique.
