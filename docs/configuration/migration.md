# Changements de format

Quand la façon d'écrire les profils change, cette page dit ce qui change, ce que Pepit fait tout seul et ce qui reste à faire. Le format d'un fichier est écrit en tête : `format: 1`.

## Format 1 : les noms en français

**Ce qui change.** Les profils mélangeaient les deux langues : `command_on` à côté de `fonction`, `type: encoder` à côté de `type: boitier`. Tous les noms sont maintenant en français, ceux du [dictionnaire des fonctions](dictionnaire.md). Les noms du dictionnaire, eux, ne changent pas.

Avant :

```yaml
instruments:
  eclairage:
    card: io32
    controls:
      phares:
        type: switch
        input: 12
        command_on: sim/lights/landing_lights_on
        command_off: sim/lights/landing_lights_off
```

Maintenant :

```yaml
format: 1

instruments:
  eclairage:
    carte: io32
    commandes:
      phares:
        type: interrupteur
        entree: 12
        commande_on: sim/lights/landing_lights_on
        commande_off: sim/lights/landing_lights_off
```

**Ce que fait Pepit.** Au premier lancement, il convertit tous vos profils et votre `materiel.yaml`. Vos commentaires et votre mise en page restent. Chaque fichier converti est relu et comparé à l'original : s'il ne dit pas exactement la même chose, il n'est pas touché.

**Les originaux** sont gardés dans `config/sauvegardes/avant-format-1/`, rangés comme dans `config/`. Pour revenir à une version plus ancienne de Pepit, recopiez-les à leur place.

**Un profil reçu de quelqu'un d'autre**, écrit pour une ancienne version : posez son dossier dans `config/avions/` et ouvrez-le, Pepit le convertit. Ou, sans ouvrir Pepit :

```sh
pepit convertir                           # tous vos profils
pepit convertir config/avions/mon-avion   # un seul
```

**Ce qui reste à faire.** Rien pour les fichiers. Seuls les noms cités dans vos commentaires ne sont pas changés (une ligne mise de côté avec `#`, par exemple) : si vous la remettez en service, Pepit vous donne le nouveau nom.

**Les fautes de frappe sont maintenant signalées.** Une clé inconnue est refusée, avec sa ligne et le nom le plus proche.

### Sections, cartes, instruments

| Avant | Format 1 |
|---|---|
| `cards` | `cartes` |
| `product` | `produit` |
| `usb_port` | `port_usb` |
| `card` | `carte` |
| `controls` | `commandes` |
| `label` | `libelle` |
| `sim:` `host` | `adresse` |
| `sim:` `web_port` | `port_web` |

### Types

| Avant | Format 1 |
|---|---|
| `switch` | `interrupteur` |
| `selector` | `selecteur` |
| `encoder` | `encodeur` |
| `speed_encoder` | `encodeur_vitesse` |
| `commands` | `poussoir` |
| `keypad` | `clavier` |
| `octal_digits` | `roue_codeuse` |
| `sim_leds` | `voyant` |
| `gauge` | `jauge` |
| `lever_axis` | `levier` |
| `throttle_axis` | `manette_gaz` |
| `radio_panel` | `panneau_radio` |
| `annunciator_panel` | `panneau_annonces` |
| `cdu_screen` | `ecran_cdu` |
| `lcd_text` | `ecran_lcd` |
| `weather_radar` | `radar_meteo` |
| `dme_indicator` | `dme` |
| `rj_autopilot` | `pilote_auto_rj` |
| `iocp_outputs` | `iocp_sortie` |
| `iocp_inputs` | `iocp_entree` |
| `iocp_lookup` | `iocp_page` |
| `ufmc_screen` | `ecran_cdu` avec `source: ufmc` |

### Paramètres

| Avant | Format 1 |
|---|---|
| `command_on` | `commande_on` |
| `command_off` | `commande_off` |
| `command_up` | `commande_plus` |
| `command_down` | `commande_moins` |
| `toggle_command` | `bascule` |
| `accel` | `acceleration` |
| `state_dataref` | `etat` |
| `state_on` | `etat_on` |
| `dataref_values` | `valeurs` |
| `scale` | `echelle` |
| `input` | `entree` |
| `inputs` | `entrees` |
| `keys` | `touches` |
| `buttons` | `boutons` |
| `level` | `niveau` |
| `button_level` | `niveau` |
| `accelerer` | `acceleration` |
| `toggle_input` | `entree_bascule` |
| `toggle_level` | `niveau_bascule` |
| `invert` | `inverse` |
| `delay` | `delai` |
| `default` | `defaut` |
| `step` | `pas` |
| `wrap` | `boucle` |
| `initial` | `depart` |
| `initial_ias` | `ias_depart` |
| `initial_mach` | `mach_depart` |
| `altitude_from` | `altitude_de` |
| `axis` | `axe` |
| `gauge` | `jauge` |
| `rest` | `repos` |
| `display` | `afficheur` |
| `led` | `voyant` |
| `leading_zeros` | `zeros_devant` |
| `min_digits` | `chiffres_min` |
| `blank_when` | `eteint_si` |
| `blank_unless` | `allume_si` |
| `outer` | `molette_externe` |
| `inner` | `molette_interne` |
| `transfer` | `echange` |
| `power` | `alimentation` |
| `power_on` | `alimentation_on` |
| `fd_left` | `fd_gauche` |
| `fd_right` | `fd_droit` |
| `at_arm` | `at_arme` |
| `disengage` | `desengager` |
| `channel` | `canal` |
| `self_test` | `autotest` |
| `backlight` | `retroeclairage` |
| `side` | `cote` |

Dans les `sources` d'un `panneau_radio` :

| Avant | Format 1 |
|---|---|
| `inputs` | `entrees` |
| `standby` | `attente` |
| `flip` | `echange` |
| `scale` | `echelle` |
| `coarse` | `grossier` |
| `fine` | `fin` |
| `decimals` | `decimales` |

Dans les `modes` d'un `boitier` :

| Avant | Format 1 |
|---|---|
| `turn` | `tourner` |
| `push` | `pousser` |
| `accel` | `acceleration` |
