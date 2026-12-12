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
| `bae146.anemometre` | ![anémomètre](../assets/images/cadrans/bae146-anemometre.png){ width="160" } | `anemometre` : deux échelles, anneau Mach qui suit l'altitude, index de consigne |
| `bae146.horizon` | ![horizon](../assets/images/cadrans/bae146-horizon.png){ width="200" } | `horizon` : assiette, inclinaison, directeur de vol, glide, localizer, bille |
| `bae146.hsi` | ![HSI](../assets/images/cadrans/bae146-hsi.png){ width="200" } | `hsi` : rose, route, écart, TO/FROM, index de cap, MILES, GND SPEED |
| `bae146.rmi` | ![RMI](../assets/images/cadrans/bae146-rmi.png){ width="160" } | `rmi` : deux aiguilles, compteurs DME-1 et DME-2 |
| `bae146.radioaltimetre` | ![radioaltimètre](../assets/images/cadrans/bae146-radioaltimetre.png){ width="120" } | `radioaltimetre` : hauteur, DH, voyant DH |
| `bae146.frein` | ![frein](../assets/images/cadrans/bae146-frein.png){ width="110" } | `cadran` : décrit entièrement en YAML |
| `bae146.vibrations` | ![vibrations](../assets/images/cadrans/bae146-vibrations.png){ width="200" } | `colonnes` : décrit entièrement en YAML |
| `exemple.frein` | ![frein en SVG](../assets/images/cadrans/exemple-frein.png){ width="110" } | `svg` : dessiné dans Inkscape |

Les premiers cadrans s'inspirent du BAe 146 : ils ont été relevés sur l'add-on Just Flight / Thranda, puis redessinés en vectoriel, sans reprendre ses images. Leurs modèles de dessin servent pour n'importe quel avion.

## Décrire un cadran

```yaml
cadrans:
  bae146.radioaltimetre:
    description: radioaltimètre à chiffres (éteint au-dessus de 2500 ft), DH et son voyant
    avion: BAe 146-200
    dessin: radioaltimetre        # le modèle de dessin
    maximum: 2500                 # un réglage du modèle
    entrees:                      # ce que lit le cadran
      hauteur: radioaltimetre.hauteur
      dh: radioaltimetre.dh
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
| `radioaltimetre` | `hauteur`, `dh` | `maximum` |
| `cadran` | une par aiguille | `echelles`, `aiguilles`, `textes` |
| `colonnes` | une par colonne | `echelle`, `colonnes`, `titre` |
| `svg` | une par mouvement | `svg`, `mouvements`, `dessus` |

Les trois derniers ne demandent **pas une ligne de code** : tout l'instrument est dans le YAML ou dans le dessin.

### Un cadran rond, en YAML

```yaml
  bae146.frein:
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

### Un cadran dessiné dans Inkscape (SVG)

C'est la voie pour un cadran fidèle : on le dessine dans un logiciel de dessin, on nomme les pièces qui bougent, et Pepit les anime.

```yaml
  exemple.frein:
    dessin: svg
    svg: svg/frein.svg            # à côté du catalogue, ou dans le dossier de l'avion
    dessus: dessus                # facultatif : calque dessiné par-dessus ce qui bouge
    mouvements:
      - {element: aiguille_gauche, entree: gauche, rotation: [[0, 215], [4000, 325]], pivot: [26, 26]}
      - {element: aiguille_droite, entree: droite, rotation: [[0, 145], [4000, 35]], pivot: [26, 26]}
    entrees: {gauche: null, droite: null}
```

Trois sortes de mouvements :

| Mouvement | Effet |
|---|---|
| `rotation: [[valeur, angle], …]` + `pivot: [x, y]` | l'élément tourne autour du pivot (mm), sens horaire. Ajouter `cyclique: true` pour une valeur qui fait le tour (cap : 359 → 0). |
| `translation: [[valeur, [dx, dy]], …]` | l'élément glisse (mm) : index d'une échelle droite, sphère d'un horizon |
| `visible: [de, à]` | l'élément n'apparaît que si la valeur est dans l'intervalle : voyant, drapeau de panne |

Un élément peut avoir plusieurs mouvements, appliqués dans l'ordre. Pour un horizon, par exemple, la sphère glisse avec l'assiette puis tourne avec l'inclinaison. Tout ce qui ne bouge pas forme le fond.

**Dans Inkscape :**

1. **Document en mm** (Fichier > Propriétés du document), à la taille réelle de l'instrument, avec l'échelle à 1 unité par mm. Les coordonnées qu'affiche Inkscape sont alors celles qu'attend le YAML, pivot compris.
2. **Nommer chaque pièce mobile** : Objet > Propriétés de l'objet, champ « ID ». Par exemple `aiguille_gauche`, `rose`, `drapeau_att`. Une pièce peut être un groupe.
3. **Dessiner les aiguilles pointées vers midi.** L'angle du YAML est alors l'angle lu sur le cadran.
4. **Éviter les filtres** (flou, ombre portée) : Qt ne les dessine pas. Les dégradés passent. Pour le texte, utiliser une police installée, ou le convertir en chemin (Chemin > Objet en chemin).

**Partir d'un cadran existant :**

```sh
python -m pepit cadrans --svg dossier/ --filtre rmi
```

La commande écrit le cadran tel que Pepit le dessine, à sa taille réelle en mm. Le gabarit `config/cadrans/svg/frein.svg` montre un cadran complet, déjà découpé en pièces nommées.

## Poser des cadrans sur une planche

```yaml
instruments:
  planche:
    label: Planche du commandant
    card: ecran_planche               # une carte « product: ECRAN » (ou WEB : une tablette)
    controls:
      planche:
        type: planche
        taille: [270, 322]            # mm (défaut : juste la place des cadrans)
        cadrans:
          horizon: {cadran: bae146.horizon, position: [86.5, 56]}     # coin haut gauche, mm
          rmi:
            cadran: bae146.rmi
            position: [1, 197]
            libelles: [VOR, ADF]          # un réglage du modèle, changé pour cette planche
            entrees: {aiguille2: adf1.gisement}
          frein_haut:
            cadran: bae146.frein
            position: [216.5, 192]
            entrees: {gauche: freins.pression.gauche.1, droite: freins.pression.gauche.2}
```

Pepit vérifie la planche au chargement :
- un cadran qui déborde de la planche ou en chevauche un autre est refusé, avec le nom des deux ;
- un nom de cadran mal tapé reçoit une suggestion (« vouliez-vous bae146.rmi ? ») ;
- une entrée inconnue est signalée, avec la liste des entrées du modèle.

Sortie vidéo, rotation (écran posé en portrait) et cadrage se règlent dans l'onglet de la planche, page Simulateur. La case « Mire » donne des valeurs d'essai pour caler l'image dans la découpe de la façade. Le résumé de l'onglet compte les valeurs reçues (« 8 cadrans, 36/36 valeurs reçues ») : un dataref absent de l'avion se voit tout de suite.

## Enrichir le catalogue

Le catalogue est fait pour grandir. Un cadran décrit pour un avion sert à tous ceux qui ont le même. Pour en proposer un :

- un fichier `config/cadrans/<famille>.yaml`, et les SVG dans `config/cadrans/svg/` ;
- les champs `avion` (l'avion dont il s'inspire) et `auteur` remplis, et une `description` qui dit ce que montre l'instrument ;
- un dessin qui soit le vôtre : relevé sur l'avion réel ou sur une photo, mais **sans reprendre les images d'un add-on** ;
- `python -m pepit cadrans --images` pour vérifier le rendu.

Partagez-le sur le [forum](https://avrobb.org/forum/15-pepit) ou proposez-le sur [GitHub](https://github.com/pierrezNet/pepit).
