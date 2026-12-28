# Organisation de la configuration

Toute la configuration est dans le dossier `config/`, en YAML :

```
config/
├── materiel.yaml           # les cartes physiques, décrites une seule fois
├── fdbus.yaml              # jauges FDBUS : nom, unité, étalonnage (écrit par le banc de test)
├── ecrans.yaml             # écrans physiques (écran du CDU) : sortie vidéo, marges (écrit par le cockpit)
├── dictionnaire/
│   └── xplane.yaml         # fonctions → datarefs et commandes standard d'X-Plane
└── avions/
    ├── bae146-jf/          # un dossier par avion
    ├── b738-laminar/
    └── rj85-simule/
```

## Le matériel : `materiel.yaml`

Chaque carte y est déclarée une fois, sous un nom de votre choix, repris ensuite par les profils d'avion :

```yaml
format: 1

cartes:
  io32:
    produit: USB32I04AD       # EFDE IO32 (transpondeur)
  mcp:
    produit: IOCard-MCP       # OpenCockpits MCP
  tq:
    produit: TCA Q-Eng 1&2    # Thrustmaster (manettes des gaz)
  arduino_carburant:
    produit: IOCP             # carte wifi écrite pour SIOC
    port: 8092
```

- `produit` est le nom USB affiché par `pepit list` (ou `IOCP` pour une [carte wifi](../materiel/cartes-wifi.md)).
- `port_usb` (par exemple `"1-14"`) distingue deux cartes identiques : branchez-les toujours sur les mêmes prises.
- `programme` (carte wifi qui dessine elle-même, par exemple `carburant_bae146`) : Pepit montre son écran dans la page Simulateur ([détails](../materiel/cartes-wifi.md#voir-lecran-de-la-carte-dans-pepit)).

## Un avion est un dossier

Chaque fichier YAML du dossier apporte un ou plusieurs **instruments** (une ligne de la liste de la page Simulateur), avec la carte qu'ils utilisent et leurs **commandes** :

```yaml
format: 1

instruments:
  transpondeur:
    libelle: Transpondeur
    carte: io32
    commandes:
      code:
        type: roue_codeuse
        entrees: [[0, 1, 2], [3, 4, 5], [6, 7, 8], [9, 10, 11]]
        fonction: transpondeur.code
      mode:
        type: selecteur
        positions:
          "ON": 12
          STBY: 13
        defaut: "OFF"
        fonction: transpondeur.mode
```

`format: 1`, en tête de chaque fichier d'un profil et de `materiel.yaml`, dit de quelle façon il est écrit. Si cette façon change, Pepit [convertit le fichier](migration.md) et garde l'original.

Dans le même dossier, on trouve aussi :

- **`sim:`**, la liaison au simulateur, dans un des fichiers (en général `sim.yaml`). Sa clé `avion:` donne le ou les codes OACI de l'avion (`avion: B738`, ou `avion: [B461, B462]`) : quand X-Plane charge cet avion, la page Simulateur prend ce profil ;
- **`fonctions:`**, les fonctions propres à l'avion, qui complètent le [dictionnaire](dictionnaire.md) (en général `fonctions.yaml`) ;
- **`partage:`**, facultative : `auteur`, `licence`, `origine` (ce dont le profil est tiré) et `version`, pour un profil que vous donnez à d'autres. Pepit la lit mais ne s'en sert pas encore.

Dans chaque groupe de la liste, les instruments suivent l'ordre alphabétique des fichiers. Seules les cartes utilisées par l'avion sont ouvertes. Pour un nouvel avion, copiez un dossier existant et adaptez-le.

Les numéros d'entrées et de sorties sont ceux affichés par le [banc de test](../utilisation/banc.md).

!!! warning "Les pièges du YAML"
    - **`ON`, `OFF`, `YES`, `NO` sans guillemets deviennent des booléens.** Écrivez `"ON"` et `"OFF"` entre guillemets.
    - **Pas de tabulation** dans l'indentation, seulement des espaces. Pepit refuse le fichier en donnant la ligne.
    - **Une description qui contient « : »** doit être entre guillemets.

Ces fichiers s'écrivent dans [la page Profil](../utilisation/profil.md) de Pepit, ou dans l'éditeur de votre choix. Une erreur de configuration est signalée en rouge dans la page Simulateur, avec le fichier, l'instrument et la commande en cause. Une clé mal orthographiée est refusée, avec le nom le plus proche : « entre » inconnu ; vouliez-vous dire « entree » ?
