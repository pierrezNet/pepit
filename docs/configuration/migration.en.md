# Format changes { #changements-de-format }

When the way profiles are written changes, this page says what changes, what Pepit does on its own and what is left for you to do. The format of a file is written at the top: `format: 1`.

## Format 1: names in French { #format-1-les-noms-en-francais }

**What changes.** Profiles mixed two languages: `command_on` next to `fonction`, `type: encoder` next to `type: boitier`. All the names are now in French, those of the [function dictionary](dictionnaire.md). The names in the dictionary itself do not change. The [lexicon](lexique.md) gives every name in English.

Before:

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

Now:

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

**What Pepit does.** The first time it starts, it converts all your profiles and your `materiel.yaml`. Your comments and layout stay. Each converted file is read again and compared with the original: if it does not say exactly the same thing, the file is left alone.

**The originals** are kept in `config/sauvegardes/avant-format-1/`, laid out as in `config/`. To go back to an older version of Pepit, copy them back into place.

**A profile from someone else**, written for an older version: put its folder in `config/avions/` and open it, Pepit converts it. Or, without opening Pepit:

```sh
pepit convertir                           # all your profiles
pepit convertir config/avions/my-aircraft # just one
```

**What is left to do.** Nothing for the files. Only names quoted in your comments are not changed (a line set aside with `#`, for example): if you bring it back, Pepit tells you the new name.

**Typos are now reported.** An unknown key is refused, with its line and the closest name.

### Sections, cards, instruments { #sections-cartes-instruments }

| Before | Format 1 |
|---|---|
| `cards` | `cartes` |
| `product` | `produit` |
| `usb_port` | `port_usb` |
| `card` | `carte` |
| `controls` | `commandes` |
| `label` | `libelle` |
| `sim:` `host` | `adresse` |
| `sim:` `web_port` | `port_web` |

### Types { #types }

| Before | Format 1 |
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
| `ufmc_screen` | `ecran_cdu` with `source: ufmc` |

### Parameters { #parametres }

| Before | Format 1 |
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

In the `sources` of a `panneau_radio`:

| Before | Format 1 |
|---|---|
| `inputs` | `entrees` |
| `standby` | `attente` |
| `flip` | `echange` |
| `scale` | `echelle` |
| `coarse` | `grossier` |
| `fine` | `fin` |
| `decimals` | `decimales` |

In the `modes` of a `boitier`:

| Before | Format 1 |
|---|---|
| `turn` | `tourner` |
| `push` | `pousser` |
| `accel` | `acceleration` |
