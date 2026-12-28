# Cadrans et planches de bord

Pepit dessine lui-même des instruments sur n'importe quel écran du cockpit : un écran derrière une façade découpée, une tablette, un vieux moniteur posé en portrait. X-Plane n'affiche aucune vue supplémentaire et ne perd donc pas d'images par seconde. Il envoie seulement des valeurs, et Pepit fait bouger les aiguilles.

Avec les cartes d'entrées et de sorties, les jauges physiques EFDE, les afficheurs et les écrans, c'est **le même outil qui conduit tout le cockpit**, décrit dans les mêmes fichiers YAML.

![La planche du commandant du BAe 146, dessinée par Pepit : vibrations des moteurs, anémomètre, horizon, radioaltimètre, RMI, HSI et pression des freins](../assets/images/cadrans/planche-bae146.png)

## Trois étages

Chaque étage a son fichier, et on peut le changer sans toucher aux deux autres :

| Étage | Il dit | Où |
|---|---|---|
| [Dictionnaire des fonctions](dictionnaire.md) | où lire une valeur dans le simulateur (`vitesse.indiquee` → un dataref) | `config/dictionnaire/`, section `fonctions:` de l'avion |
| **Catalogue des cadrans** | à quoi ressemble un instrument et ce qu'il lit | `config/cadrans/`, section `cadrans:` de l'avion |
| **Planche** | où se pose chaque cadran sur l'écran | le profil de l'avion (type `planche`) |

Un cadran est décrit **une fois**, indépendamment de toute planche. On le pose ensuite sur autant de planches qu'on veut, dans n'importe quel cockpit. Le même cadran peut lire des fonctions différentes d'une planche à l'autre : le 146 a deux cadrans de frein identiques, branchés chacun sur ses roues.

## Le catalogue

```sh
python -m pepit cadrans                       # les cadrans fournis
python -m pepit cadrans config/avions/bae146-jf    # plus ceux de l'avion, entrées résolues
python -m pepit cadrans --images dossier/     # une image PNG de chaque cadran (valeurs de la mire)
```

| Cadran | | Dessin |
|---|---|---|
| `bae146.anemometre` | ![anémomètre](../assets/images/cadrans/bae146-anemometre.png){ width="160" } | `svg` : dessiné dans Inkscape, aiguille rayée de la vitesse maximale, index de consigne et trois index réglables |
| `bae146.horizon` | ![horizon](../assets/images/cadrans/bae146-horizon.png){ width="200" } | `svg` : dessiné dans Inkscape, boule vue par la fenêtre, directeur de vol, glide, localizer, bille, drapeaux |
| `bae146.hsi` | ![HSI](../assets/images/cadrans/bae146-hsi.png){ width="200" } | `svg` : dessiné dans Inkscape, rose, route, écart, TO/FROM, index de cap, aiguille RNAV, glide, MILES, GND SPEED, drapeaux, annonces |
| `bae146.rmi` | ![RMI](../assets/images/cadrans/bae146-rmi.png){ width="160" } | `svg` : dessiné dans Inkscape, deux aiguilles, compteurs DME-1 et DME-2 à tambours, sources VOR ou ADF, drapeaux, obturateurs |
| `bae146.radioaltimetre` | ![radioaltimètre](../assets/images/cadrans/bae146-radioaltimetre.png){ width="120" } | `radioaltimetre` : hauteur, DH, voyant DH |
| `bae146.frein` | ![frein](../assets/images/cadrans/bae146-frein.png){ width="110" } | `svg` : dessiné dans Inkscape, deux aiguilles sur leur axe, éclairé la nuit |
| `bae146.vibrations` | ![vibrations](../assets/images/cadrans/bae146-vibrations.png){ width="200" } | `colonnes` : décrit entièrement en YAML |
| `bae146.voyants` | ![voyants](../assets/images/cadrans/bae146-voyants.png){ width="240" } | `voyants` : 2 rangées de 10 voyants carrés, entiers ou partagés en deux, comme le panneau d'annonces |
| `exemple.horizon` | ![horizon dessiné par Pepit](../assets/images/cadrans/exemple-horizon.png){ width="200" } | `horizon` : assiette, inclinaison, directeur de vol, glide, localizer, bille |
| `exemple.hsi` | ![HSI dessiné par Pepit](../assets/images/cadrans/exemple-hsi.png){ width="200" } | `hsi` : rose, route, écart, TO/FROM, index de cap, MILES, GND SPEED |
| `exemple.rmi` | ![RMI dessiné par Pepit](../assets/images/cadrans/exemple-rmi.png){ width="160" } | `rmi` : deux aiguilles, compteurs DME-1 et DME-2 |
| `exemple.anemometre` | ![anémomètre dessiné par Pepit](../assets/images/cadrans/exemple-anemometre.png){ width="160" } | `anemometre` : deux échelles, anneau Mach qui suit l'altitude, index de consigne |
| `exemple.frein` | ![frein en YAML](../assets/images/cadrans/exemple-frein.png){ width="110" } | `cadran` : le même frein, décrit entièrement en YAML |

Les premiers cadrans s'inspirent du BAe 146 : ils ont été relevés sur l'add-on Just Flight / Thranda, puis redessinés en vectoriel, sans reprendre ses images. Leurs modèles de dessin servent pour n'importe quel avion.

## Décrire un cadran

```yaml
cadrans:
  bae146.radioaltimetre:
    description: radioaltimètre à chiffres (éteint au-dessus de 2500 ft), DH et son voyant
    avion: BAe 146-200
    dessin: radioaltimetre        # le modèle de dessin
    maximum: 2500                 # un réglage du modèle
    pas: 100
    entrees:                      # ce que lit le cadran
      hauteur: radioaltimetre.hauteur
      dh: radioaltimetre.dh
      allume: null
```

| Champ | Rôle |
|---|---|
| `dessin` | le modèle de dessin (tableau suivant) |
| `taille` | `[largeur, hauteur]` en mm. Obligatoire pour `cadran` et `colonnes`. Pour les autres, agrandit ou réduit le dessin, proportions gardées. |
| `entrees` | chaque valeur que lit le cadran : une fonction du [dictionnaire](dictionnaire.md), un dataref (avec un `/`), ou `null` (non branchée, l'aiguille reste au repos). Toutes les entrées du modèle doivent y figurer. |
| `essai` | valeurs de la mire (case « Mire » de la page Simulateur) |
| réglages | propres au modèle (`maximum`, `echelles`, `libelles`…) |
| `description`, `avion`, `auteur`, `verifie` | documentation : ce que c'est, l'avion dont il s'inspire, qui l'a dessiné, où il a été vérifié |

Le nom suit la forme `<famille>.<instrument>` : `bae146.hsi`, `c172.anemometre`…

### Les modèles de dessin

| Modèle | Entrées | Réglages |
|---|---|---|
| `horizon` | `assiette`, `inclinaison`, `derapage`, `fd_assiette`, `fd_inclinaison`, `fd_mode`, `glide`, `glide_affiche`, `localizer`, `localizer_affiche` | — |
| `anemometre` | `vitesse`, `consigne`, `altitude` | `echelle` (vitesse → angle), `butee`, `exterieure`, `interieure` (graduations, chiffres), `mach` |
| `hsi` | `cap`, `route`, `consigne`, `ecart`, `ecart_affiche`, `vers`, `glide`, `glide_affiche`, `miles`, `miles_recu`, `vitesse_sol` | — |
| `rmi` | `cap`, `aiguille1`, `aiguille2`, `dme1`, `dme1_recu`, `dme2`, `dme2_recu` | `libelles` |
| `radioaltimetre` | `hauteur`, `dh`, `allume` (fenêtre éteinte à 0) | `maximum`, `pas` (hauteur tronquée : 100 pour les centaines) |
| `cadran` | une par aiguille | `echelles`, `aiguilles`, `textes` |
| `colonnes` | une par colonne | `echelle`, `colonnes`, `titre` |
| `voyants` | une par voyant (ou moitié de voyant) | `colonnes`, `pas`, `voyants` |
| `svg` | une par mouvement | `svg`, `mouvements`, `eclaires`, `ombre`, `fenetres`, `dessus` |

Les quatre derniers ne demandent **pas une ligne de code** : tout l'instrument est dans le YAML ou dans le dessin.

### Un cadran rond, en YAML

```yaml
  exemple.frein:
    dessin: cadran
    taille: [52, 52]
    echelles:
      gauche:
        angles: [[0, 215], [4000, 325]]       # valeur → angle (°, sens horaire depuis midi)
        graduations: [250, 1000]              # petites, grandes
        chiffres: {1000: "1", 2000: "2", 3000: "3", 4000: "4"}
      droite:
        angles: [[0, 145], [4000, 35]]
        graduations: [250, 1000]
        chiffres: {1000: "1", 2000: "2", 3000: "3", 4000: "4"}
    aiguilles: {gauche: gauche, droite: droite}     # entrée → échelle
    textes:
      - {texte: BRAKE, position: [0, -0.35], taille: 2.8}   # position : -1 à 1 (rayon)
    entrees: {gauche: null, droite: null}
```

Une échelle peut avoir plus de deux points (`[[60, 5], [80, 33], [100, 61]…]`) pour suivre un cadran non linéaire, comme l'anémomètre du 146. Une aiguille peut prendre une couleur : `{echelle: gauche, couleur: rouge}` (blanc, jaune, orange, rouge, vert).

### Des voyants d'annonce

Un bloc de voyants se décrit comme le [panneau d'annonces](types.md), et se dessine pareil. Chaque voyant s'allume selon son entrée (0 éteint, 1 plein feu) ; il peut être partagé en deux moitiés, chacune avec sa légende et son entrée, comme ATT / HDG sur le 146 :

```yaml
  bae146.voyants:
    dessin: voyants
    colonnes: 5
    pas: [12.5, 12.5]             # mm d'un voyant au suivant : des voyants carrés
    entourage: 0.7                # facultatif : cadre métallique autour de chaque voyant (mm)
    voyants:                      # rangée par rangée, de gauche à droite
      - haut: {texte: ATT, couleur: ambre, barres: 2, entree: att}
        bas: {texte: HDG, couleur: ambre, barres: 2, entree: hdg}
      - {texte: AIR BRK, couleur: blanc, entree: aerofreins}
      - ~                         # case sans voyant
    entrees: {att: null, hdg: null, aerofreins: null}
```

Couleurs, `barres` et `fleche` : comme le panneau d'annonces ; `|` passe à la ligne. La nuit, le boîtier et les faces s'assombrissent, mais un voyant allumé garde son éclat.

### Un cadran dessiné dans Inkscape (SVG)

C'est la voie pour un cadran fidèle : on le dessine dans un logiciel de dessin, on nomme les pièces qui bougent, et Pepit les anime.

```yaml
  bae146.frein:
    dessin: svg
    svg: svg/bae146-frein.svg     # à côté du catalogue, ou dans le dossier de l'avion
    eclaires: [graduations, textes, aiguilles]   # facultatif : ce que la lampe éclaire
    mouvements:
      - element: aiguille_gauche
        entree: gauche
        rotation: [[0, 202.2], [1000, 237.2], [2000, 272.6], [3000, 308.2], [4000, 341.6]]
        pivot: [20.15, 23.2]      # chaque aiguille sur son axe
      - element: aiguille_droite
        entree: droite
        rotation: [[0, 157.8], [1000, 122.8], [2000, 87.4], [3000, 51.8], [4000, 18.4]]
        pivot: [31.85, 23.2]
    entrees: {gauche: null, droite: null}
```

Quatre sortes de mouvements :

| Mouvement | Effet |
|---|---|
| `rotation: [[valeur, angle], …]` + `pivot: [x, y]` | l'élément tourne autour du pivot (mm), sens horaire. Ajouter `cyclique: true` pour une valeur qui fait le tour (cap : 359 → 0). |
| `translation: [[valeur, [dx, dy]], …]` | l'élément glisse (mm) : index d'une échelle droite, sphère d'un horizon |
| `visible: [de, à]` | l'élément n'apparaît que si la valeur est dans l'intervalle : voyant, drapeau de panne |
| `visible: absent` | l'élément n'apparaît que sans valeur, X-Plane absent : drapeau ATT d'un horizon |
| `texte: "0.0"` | un texte du dessin affiche la valeur : un `0` par chiffre (`"0.0"` → 12.4, `"000"` → 007, `"0"` → 245). Sans valeur, il est vide. Fenêtres MILES et GND SPEED d'un HSI. Avec `chiffre: 2`, il n'affiche que le 2e chiffre : un texte par tambour d'un compteur (DME du RMI) |
| `texte: {0: VOR, 1: ADF}` | un texte du dessin affiche un mot selon la valeur : celui de la plus grande valeur atteinte |

Un élément peut avoir plusieurs mouvements, appliqués dans l'ordre. Pour un horizon, par exemple, la sphère glisse avec l'assiette puis tourne avec l'inclinaison. Deux rotations autour du même pivot s'ajoutent : sur un HSI, la flèche de route tourne de la route, puis de moins le cap avec la rose. Sans valeur, X-Plane absent, une rotation ou une translation prend son premier point, ou la valeur `repos:` si on la donne (`repos: 0` : l'horizon à plat). Un `visible: [de, à]` sans valeur cache l'élément, sauf s'il a un `repos:` : le drapeau NAV d'un HSI (`visible: [0, 0], repos: 0`) se montre sans signal comme sans X-Plane.

Le dessin se superpose dans l'ordre du document, comme dans Inkscape : la boule d'un horizon, dessinée sous le cadre, reste dessous même quand elle bouge. Deux réglages complètent :

| Réglage | Effet |
|---|---|
| `fenetres: {boule: [63.5, 63.5, 39.5]}` | l'élément ne se voit que dans ce cercle `[x, y, rayon]` ou ce rectangle `[x, y, largeur, hauteur]` (mm) : la boule ne déborde pas du cadran quand elle glisse |
| `dessus: verre` | remonte un élément par-dessus tout le reste, où qu'il soit dans le document |

L'horizon du 146, `bae146.horizon` dans `config/cadrans/bae146.yaml`, montre tout cela : boule, fenêtre, barres du directeur de vol, drapeaux. Le HSI, `bae146.hsi`, montre les rotations ajoutées, les textes et les annonces ; le RMI, `bae146.rmi`, les compteurs à tambours et les mots.

**Dans Inkscape :**

1. **Document en mm** (Fichier > Propriétés du document), à la taille réelle de l'instrument, avec l'échelle à 1 unité par mm. Les coordonnées qu'affiche Inkscape sont alors celles qu'attend le YAML, pivot compris.
2. **Nommer chaque pièce mobile** : Objet > Propriétés de l'objet, champ « ID ». Par exemple `aiguille_gauche`, `rose`, `drapeau_att`. Une pièce peut être un groupe.
3. **Dessiner les aiguilles pointées vers midi.** L'angle du YAML est alors l'angle lu sur le cadran.
4. **Éviter les filtres** (flou, ombre portée) : Qt ne les dessine pas. Les dégradés passent. Pour le texte, utiliser une police installée, ou le convertir en chemin (Chemin > Objet en chemin), sauf un texte qui affiche une valeur (`texte:`) : il reste un texte, centré (alignement au milieu) pour que les chiffres restent en place.
5. **Ranger par calques** (graduations, textes, aiguilles, cache) : `eclaires` cite alors les calques que la lampe éclaire la nuit. Dans une pièce qui bouge, regrouper ce qui doit luire : la boule d'un horizon met ses traits et ses chiffres dans un sous-groupe (`boule_graduations`), cité dans `eclaires`. Son ciel, nommé `boule_ciel` et cité aussi, s'éclaire, et son sol reste presque noir. La lueur prend la couleur du dessin : le blanc luit ambre, l'orange luit orange, le noir ne luit pas. Un calque masqué (les drapeaux, par exemple) peut le rester : Pepit montre ses éléments quand leur `visible:` le demande.

**Partir d'un cadran existant :**

```sh
python -m pepit cadrans --svg dossier/ --filtre rmi
```

La commande écrit le cadran tel que Pepit le dessine, à sa taille réelle en mm. Les cadrans du 146 dans `config/cadrans/svg/` (frein, anémomètre, horizon) montrent des cadrans complets : calques nommés, aiguilles à midi, axes notés dans la description de chaque pièce.

## Poser des cadrans sur une planche

```yaml
instruments:
  planche:
    libelle: Planche du commandant
    carte: ecran_planche               # une carte « produit: ECRAN » (WEB : une tablette ; PEPIT-ECRAN : un ESP32)
    commandes:
      planche:
        type: planche
        taille: [270, 322]            # mm (défaut : juste la place des cadrans)
        cadrans:
          horizon: {cadran: bae146.horizon, position: [86.5, 56]}     # coin haut gauche, mm
          rmi:
            cadran: exemple.rmi
            position: [1, 197]
            libelles: [VOR, ADF]          # un réglage du modèle, changé pour cette planche
            entrees: {aiguille2: adf1.gisement}
          frein_haut:
            cadran: bae146.frein
            position: [216.5, 192]
            entrees: {gauche: freins.pression.gauche.1, droite: freins.pression.gauche.2}
          frein_bas:
            cadran: bae146.frein
            position: [216.5, 246]
            entrees: {gauche: freins.pression.droite.1, droite: freins.pression.droite.2}
            essai: {gauche: 0, droite: 0}   # mire : ce cadran-ci à 0, le catalogue intact
```

Les valeurs de la mire (`essai:`) viennent du catalogue. La planche peut en changer pour un cadran posé, sans toucher aux autres : deux cadrans de freins identiques, dont un seul est en pression.

Pepit vérifie la planche au chargement :
- un cadran qui déborde de la planche ou en chevauche un autre est refusé, avec le nom des deux ;
- un nom de cadran mal tapé reçoit une suggestion (« vouliez-vous bae146.rmi ? ») ;
- une entrée inconnue est signalée, avec la liste des entrées du modèle.

### L'éclairage

Comme le compas du 146 : de jour, les cadrans gardent leurs couleurs ; la nuit, on les devine à peine, et la lampe des instruments donne une lueur ambre-blanc aux éléments éclairés des cadrans SVG (`eclaires`), selon le bouton de rétroéclairage. Avec elle, les projecteurs du poste éclairent faiblement toute la planche : le fond, les boîtiers et leurs fixations restent visibles, teintés d'ambre. Ils atteignent moins ce qu'un cadran SVG met à l'ombre, au fond de l'instrument : `ombre: [boule]` les arrête tout à fait, `ombre: {boule: 0.2}` n'en retient que 20 %. L'horizon du 146 garde ainsi sa terre sombre, son ciel étant aussi éclairé par la lampe (`eclaires`). Sans courant sur la barre électrique, pas de lueur. Lumière et lueur passent en fondu.

```yaml
      planche:
        type: planche
        eclairage:
          jour: exterieur.lumiere           # lumière du jour (plein jour au-delà de 0,5)
          lampe: eclairage.planche          # bouton de rétroéclairage, 0 à 1
          alimentation: electricite.barre   # facultatif : pas de lueur sous `seuil` volts
          seuil: 18
```

Sans section `eclairage`, la planche reste de jour. Chaque calque d'un cadran SVG s'assombrit puis s'éclaire avant que le suivant ne le recouvre : le cadre d'un horizon cache aussi la lueur de ce qui est dessous. Les cadrans dessinés par Pepit (radioaltimètre, vibrations…) s'assombrissent la nuit et reçoivent les projecteurs, sans lueur propre : elle viendra avec leur version SVG.

Dans l'onglet de la planche, page Simulateur, le cadre **Éclairage** règle la lumière de l'écran :

| Lumière | Effet |
|---|---|
| Selon X-Plane | la lumière du jour et le bouton de rétroéclairage de l'avion (section `eclairage` ci-dessus) |
| Jour | toujours de jour |
| Nuit | toujours de nuit, même sans X-Plane : pour régler l'écran dans le cockpit, lumières éteintes |

Le curseur **Intensité** règle la lueur de la lampe. De nuit forcée, c'est la lampe elle-même. Selon X-Plane, il tempère le bouton de l'avion : un écran de PC éclaire plus qu'un vrai cadran. Le réglage est gardé dans `config/ecrans.yaml`.

Sortie vidéo, rotation (écran posé en portrait) et cadrage se règlent dans le même onglet. La case « Mire » donne des valeurs d'essai pour caler l'image dans la découpe de la façade. Le résumé de l'onglet compte les valeurs reçues (« 8 cadrans, 36/36 valeurs reçues ») : un dataref absent de l'avion se voit tout de suite.

## Enrichir le catalogue

Le catalogue est fait pour grandir. Un cadran décrit pour un avion sert à tous ceux qui ont le même. Pour en proposer un :

- un fichier `config/cadrans/<famille>.yaml`, et les SVG dans `config/cadrans/svg/` ;
- les champs `avion` (l'avion dont il s'inspire) et `auteur` remplis, et une `description` qui dit ce que montre l'instrument ;
- un dessin qui soit le vôtre : relevé sur l'avion réel ou sur une photo, mais **sans reprendre les images d'un add-on** ;
- `python -m pepit cadrans --images` pour vérifier le rendu.

Partagez-le sur le [forum](https://avrobb.org/forum/15-pepit) ou proposez-le sur [GitHub](https://github.com/pierrezNet/pepit).
