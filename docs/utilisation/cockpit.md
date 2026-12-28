# La page Simulateur

```sh
pepit-simulateur                                # le dernier profil utilisé
pepit-simulateur config/avions/b738-laminar     # Boeing 737-800 de Laminar
pepit-simulateur config/avions/bae146-jf        # BAe 146 de Just Flight
pepit-simulateur config/avions/rj85-simule      # Avro RJ85, logique simulée, sans X-Plane
```

La page Simulateur, c'est le cockpit : elle ouvre les cartes déclarées par le profil d'avion, exécute la logique de chaque instrument, met à jour les afficheurs, voyants et aiguilles, et dialogue avec X-Plane. Elle tourne même cachée (voir [L'application](application.md)).

## La page

- **En haut**, la barre de la fenêtre (voir [L'application](application.md#la-fenetre)) :
    - le **profil** d'avion. Un clic ouvre la liste des dossiers de `config/avions/` (avec les avions que chacun déclare), rangée en trois rubriques : **Avions (X-Plane)**, **Avions simulés (sans X-Plane)** (un profil sans section `sim`, comme le RJ85 simulé, dont la logique tourne dans Pepit seul) et **Exemples** (`exemple-…`). Dessous, **« Suivre l'avion d'X-Plane »** et **« Nouveau profil… »** (ci-dessous) ;
    - l'état d'**X-Plane** (avec l'avion chargé) et le nombre de **cartes** connectées ; le détail carte par carte s'affiche au survol ;
    - **« Relire le profil »** et **« Lancer X-Plane »**.
- **La barre de la page** : **« Réaligner le cockpit »** (ci-dessous) et **« Réglages X-Plane ▾ »**, pour choisir son exécutable ou [l'adresse d'X-Plane](#x-plane-sur-une-autre-machine).
- **À gauche, la liste des instruments**, rangés en trois groupes : Écrans, Commandes, Jauges et afficheurs. Le groupe se déduit des commandes de l'instrument, rien à déclarer. Chaque ligne porte :
    - une **pastille**, d'après la carte de l'instrument : verte si elle est connectée, orange si elle est en attente (carte wifi ou tablette pas encore venue), rouge si elle est introuvable ou en erreur ;
    - le **nom** de l'instrument (son `libelle`, sans la précision entre parenthèses) ;
    - en dessous, ce qui ne va pas (« non trouvée », « en attente ») puis le **matériel** (« tablette wifi », « OpenCockpits MCP »…).

    Le **clic droit** sur un instrument ouvre son fichier dans [la page Profil](profil.md), ou le dossier du profil.
- **À droite, l'instrument choisi** : son nom, l'état de sa carte en mots, et **« Détails techniques »** (carte, produit, état) à déplier. Une carte en erreur s'explique dans un encadré rouge (« Port 8093 déjà utilisé », et la raison). Dessous, une ligne par élément : son nom, ce qu'il fait, et à droite sa valeur telle que la logique la voit (afficheurs, voyants, manettes, jauges). Les **écrans** (CDU, radar, panneau d'annonces, planche) ont deux colonnes : l'aperçu à gauche, les réglages à droite. Les boutons qui remplacent le matériel absent sont rangés dans « Commandes virtuelles ».
- **En bas**, le journal de la logique, dans le pied de la fenêtre, replié : son titre compte les nouveaux messages, un clic le déplie.

L'instrument choisi, la largeur de la liste et le journal déplié ou non sont retenus d'une séance à l'autre.

Le matériel fait foi : à la connexion d'X-Plane, Pepit lui envoie la position de chaque interrupteur, sélecteur, manette et levier du cockpit. **« Réaligner le cockpit »** refait cet envoi à la demande, par exemple quand X-Plane recharge l'avion et remet ses commandes à sa façon.

Un fichier du profil modifié, dans [la page Profil](profil.md) ou un autre éditeur, est relu tout seul : le profil se recharge, et le journal le dit. **« Relire le profil »** force la relecture (après avoir corrigé une erreur, par exemple). Pour développer Pepit lui-même, lancez-le en mode développement :

```sh
pepit-simulateur --dev config/avions/bae146-jf
```

Il se relance alors tout seul à chaque modification d'un fichier Python, et revient sur la page qui était affichée. Un YAML modifié recharge seulement le profil, sans relancer Pepit : la page affichée et l'assistant « Assigner » restent ouverts. Les fichiers que Pepit écrit lui-même (assignations, réglages d'écran) ne provoquent pas de rechargement en plus.

!!! note "Afficheurs du MCP"
    Les afficheurs du MCP OpenCockpits ne restent allumés que tant qu'un programme lit la carte : c'est le cas tant que Pepit tourne, même page fermée.

## Les mires d'essai

Chaque écran et chaque jauge a une case d'essai dans sa vue. Cochée, elle envoie au matériel une image ou des valeurs connues, **même sans X-Plane** : de quoi vérifier un câblage, caler un écran dans sa découpe ou contrôler une aiguille, avant de voler. Décochée, l'instrument reprend les valeurs d'X-Plane.

| Instrument | La case | Ce qui part au matériel |
|---|---|---|
| Radar météo | « Mire de TEST (bandes vert, jaune, rouge, magenta) » | la mire du mode TEST, comme le vrai radar |
| Page du GNS 430 | « Page d'essai (valeurs fixes) » | des fréquences et distances fixes |
| Jauges FDBUS | « Balayer les repères d'étalonnage » | l'aiguille passe d'un repère à l'autre, aller et retour |
| CDU, UFMC | « Page d'essai BAe 146 » | une page à la manière du FMC du 146 : lignes face aux touches, couleurs, deux tailles de caractères, vidéo inverse |
| Panneau d'annonces | « Allumer tous les voyants (réglage) » | les 76 voyants allumés |
| Planche de bord | « Mire : valeurs d'essai (cadrage de l'écran) » | des valeurs fixes sur chaque cadran |
| DME | « Afficher 188.8 et 8888 (presque tous les segments) » | presque tous les segments allumés |
| Cartes IOCP (`iocp_sortie`) | « Envoyer les valeurs d'essai du profil » | les valeurs de `essai:` ([types](../configuration/types.md#cartes-iocp-iocp_sortie-iocp_page-iocp_entree)) |
| Livret IOCP (`iocp_page`) | « Envoyer la première page du livret » | la première page |
| Écran LCD d'un Nano | « Remplir les valeurs de 8 (mire de l'écran) » | des 8 à la place de chaque valeur |

<figure markdown>
![La vue du radar météo, case « Mire de TEST » cochée : l'aperçu montre les bandes vert, jaune, rouge et magenta](../assets/images/simulateur-radar-essai.png)
<figcaption>La mire TEST du radar météo, rejouée dans l'aperçu telle que la carte la dessine.</figcaption>
</figure>

L'aperçu de la vue montre ce qui part : l'écran du radar est rejoué trame par trame, comme le programme de la carte le dessine ; la jauge a son cadran dessiné, aiguille comprise (voir `course` et `rotation` dans les [types](../configuration/types.md#jauges-fdbus-jauge)). Une carte absente ne reçoit rien.

Tout nouvel écran ou nouvelle jauge de Pepit vient avec sa mire : c'est une règle du projet, vérifiée par ses tests.

## Lancer X-Plane

« Lancer X-Plane » (en haut de la fenêtre, et dans le menu de l'icône Pepit) démarre X-Plane depuis son dossier. Pepit le trouve dans `~/X-Plane 12/` ; sinon, choisissez l'exécutable avec « Réglages X-Plane » → « Exécutable d'X-Plane… ». Le bouton se grise dès que X-Plane tourne, avant même la fin de son chargement. Quitter Pepit n'arrête pas X-Plane.

## Le profil selon l'avion chargé

Un profil déclare son avion dans `sim.yaml` par son code OACI :

```yaml
sim:
  type: xplane
  avion: [B461, B462, B463]   # ou une seule valeur : avion: B738
```

Avec **« Suivre l'avion d'X-Plane »** coché (menu du profil, en haut de la fenêtre), quand X-Plane charge un avion, Pepit prend le profil qui le déclare. Il ne réagit qu'au **changement** d'avion : un profil choisi à la main reste en place tant que l'avion ne change pas. Un avion qu'aucun profil ne déclare est signalé dans le journal, et le profil reste le même.

Quand l'avion chargé n'est pas celui du profil, la pastille d'X-Plane passe à l'orange en haut de la fenêtre : « B462, pas l'avion du profil ». C'est la première chose à regarder si le cockpit ne répond pas.

**Créer le profil d'un avion.** Quand l'avion chargé dans X-Plane n'a pas de profil, « Nouveau profil… » devient **« Créer le profil du C172… »** dans le menu du profil. Il crée le dossier `config/avions/c172` (le nom se change), avec un `sim.yaml` qui déclare l'avion, et le charge. Il est vide au départ : les cartes sont celles du `config/materiel.yaml` commun, et l'[assistant de la page Cartes](banc.md#assigner-une-commande-sans-yaml) y ajoute chaque commande assignée. L'assistant écrit toujours dans le profil chargé, et il le dit à son étape 1, avec un avertissement quand ce n'est pas celui de l'avion chargé dans X-Plane.

## X-Plane 12

Une fois X-Plane lancé et l'avion chargé, la page affiche « X-Plane : connecté » dès que le simulateur répond, et se reconnecte seule s'il redémarre. Rien n'est à installer dans X-Plane.

- **UDP (port 49000)**, ouvert par défaut : lecture des valeurs, écriture, commandes. X-Plane ne sert que 500 abonnements par client et perd une partie d'une grosse rafale de demandes : Pepit répartit ses abonnements sur plusieurs ports locaux et relance ceux qui restent sans réponse.
- **API web locale (port 8086)**, X-Plane 12.1.1 et suivants, active par défaut : lecture des textes publiés par un plugin (l'écran du FMC du BAe 146), dont l'UDP ne renvoie que le premier caractère.

À la connexion, la position des interrupteurs physiques (F/D, transpondeur…) est envoyée à l'avion : c'est le matériel qui fait foi.

### X-Plane démarre « sans réseau »

Si X-Plane affiche au démarrage « Échec de l'initialisation de la connectivité réseau UDP », un autre programme occupait l'un de ses ports (49000 à 49010) : X-Plane coupe alors tout son réseau, et Pepit ne peut plus rien lui envoyer. Linux distribue ces ports au hasard à n'importe quel programme (le service `wsdd` de GNOME, par exemple). Pepit, lui, ne les garde jamais. Pour que Linux ne les donne plus à personne :

```
echo "net.ipv4.ip_local_reserved_ports = 49000-49010" | sudo tee /etc/sysctl.d/60-xplane.conf
sudo sysctl --system
```

Puis relancez X-Plane : il ne réessaie pas tout seul. `ss -uanp | grep 49010` montre quel programme tient un port.

## X-Plane sur une autre machine

Pepit et X-Plane peuvent tourner sur deux machines reliées par le réseau : X-Plane sur le PC de jeu (Windows ou Linux), Pepit et les cartes sur un autre PC Linux ou une Raspberry Pi. Rien n'est à installer sur le PC de jeu.

**Par défaut, Pepit trouve X-Plane tout seul.** Chaque X-Plane lancé s'annonce sur le réseau environ une fois par seconde (sa « balise »). Pepit l'entend, qu'il tourne sur la même machine ou sur une autre, et s'y relie. La page affiche alors « X-Plane : connecté sur PC-JEU (192.168.1.20) », et le bouton « Lancer X-Plane » devient « X-Plane sur PC-JEU (192.168.1.20) », grisé : lancez-le là-bas.

**Pour choisir vous-même** : bouton **« Réglages X-Plane »** → **« Adresse d'X-Plane (autre machine du réseau)… »** :

- **Automatique** (conseillé) : la balise, ici ou ailleurs ; sans balise, Pepit attend X-Plane sur cette machine ;
- **Cette machine** : toujours celle-ci, même si un autre X-Plane s'annonce sur le réseau ;
- **Une autre machine** : une adresse (`192.168.1.20`, ou `192.168.1.20:49001` si le port d'X-Plane a été changé). Les X-Plane entendus sont listés dessous : un double-clic remplit l'adresse.

Le réglage appartient à la machine, pas au profil : il vaut pour tous les avions. Un `adresse:` écrit dans le `sim.yaml` d'un profil l'emporte sur la balise, sauf `127.0.0.1` (la valeur des exemples).

!!! warning "L'assistant d'assignation, à distance"
    L'API web d'X-Plane (port 8086) n'accepte que les connexions de sa propre machine (vérifié avec X-Plane 12.4.4 ; Laminar prévoit de l'ouvrir au réseau). À distance, l'assistant de la page Cartes ne propose donc que les fonctions du dictionnaire, sans la liste des commandes et datarefs de l'avion, et les textes des plugins (l'écran du FMC du BAe 146) ne sont pas lus. Tout le reste passe par l'UDP et fonctionne : interrupteurs, encodeurs, voyants, afficheurs, jauges.

**Si Pepit ne trouve pas X-Plane sur le réseau :**

- les deux machines doivent être sur le même réseau local (la balise ne traverse pas les routeurs) ; branchez-les de préférence **en Ethernet** ;
- sous Windows, le pare-feu doit laisser passer X-Plane : Windows le demande au premier lancement, répondez « Autoriser » pour les réseaux privés ;
- dans les réglages réseau d'X-Plane, le trafic entrant ne doit pas être désactivé ;
- en dernier recours, entrez l'adresse du PC de jeu à la main (sous Windows : `ipconfig` dans une invite de commandes, ligne « Adresse IPv4 »).

## L'écran physique du CDU

Un CDU OpenCockpits peut avoir son propre écran derrière la façade (par exemple un écran 1024 × 768 sur une seconde carte graphique). Dans la vue du CDU, « Écran physique du CDU » :

- choisit la **sortie vidéo** de cet écran (`xrandr --listmonitors` donne leurs noms) ;
- ouvre une fenêtre sans bordure ni curseur, posée sur toute cette sortie, qui reprend l'écran du CDU lu dans X-Plane ;
- règle les **marges** pour caler l'image dans la découpe de la façade, avec une **« Mire de réglage (cadre et grille) »** pour s'aider. La « Page d'essai BAe 146 » (ci-dessus) remplit l'écran sans X-Plane.

<figure markdown>
![La vue du CDU, « Page d'essai BAe 146 » cochée : lignes face aux touches, couleurs, petits caractères et vidéo inverse ; à droite, la sortie vidéo, les marges et les mires](../assets/images/simulateur-cdu-essai.png)
<figcaption>La page d'essai du CDU, à la manière du FMC du 146, et les réglages de l'écran physique.</figcaption>
</figure>

Le réglage est gardé dans `config/ecrans.yaml`, et la fenêtre se rouvre seule aux lancements suivants.

!!! tip "Pas de vrai plein écran"
    Sur une seconde carte graphique, une fenêtre en vrai plein écran restait figée sur sa première image sous GNOME. Pepit pose donc une fenêtre sans bordure sur toute la sortie, ce qui donne le même résultat à l'œil.
