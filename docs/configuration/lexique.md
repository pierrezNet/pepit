# Lexique français-anglais

Les noms écrits dans les profils sont en français, les mêmes pour tout le monde : un profil s'échange ainsi d'un pays à l'autre sans être traduit. Voici ce que chacun veut dire en anglais, pour aider quelqu'un qui ne lit pas le français. Leur rôle est décrit dans [Types de commandes](types.md).

## Sections et cartes

| Profil | Anglais | Où |
|---|---|---|
| `format` | format number of the file | tous les fichiers |
| `cartes` | cards | section |
| `instruments` | instruments | section |
| `sim` | link to the simulator | section |
| `fonctions` | functions | section |
| `cadrans` | dials | section, `planche` |
| `partage` | sharing | section |
| `auteur` | author | `partage` |
| `licence` | license | `partage` |
| `origine` | origin (what it is based on) | `partage` |
| `version` | version | `partage` |
| `produit` | product (USB name) | carte |
| `port_usb` | USB port | carte |
| `port` | network port | carte, `sim` |
| `usb` | USB chip (VID:PID) | carte |
| `vitesse` | speed (baud) | carte |
| `ecran` | screen | carte, `boitier` |
| `programme` | firmware the card runs | carte |
| `libelle` | label | instrument |
| `carte` | card | instrument |
| `commandes` | controls | instrument |
| `adresse` | address (host) | `sim` |
| `port_web` | web API port | `sim` |
| `avion` | aircraft (ICAO code) | `sim` |
| `type` | type | commande, `sim` |

## Types

| Profil | Anglais |
|---|---|
| `interrupteur` | switch |
| `selecteur` | selector |
| `encodeur` | rotary encoder |
| `encodeur_vitesse` | speed encoder (IAS / Mach) |
| `poussoir` | push button |
| `clavier` | keypad |
| `roue_codeuse` | thumbwheel (coded digits) |
| `voyant` | indicator light |
| `jauge` | gauge |
| `levier` | lever |
| `manette_gaz` | throttle lever |
| `panneau_radio` | radio panel |
| `panneau_annonces` | annunciator panel |
| `ecran_cdu` | CDU screen |
| `ecran_lcd` | LCD screen |
| `radar_meteo` | weather radar |
| `dme` | DME indicator |
| `gns430` | GNS 430 page |
| `pilote_auto_rj` | Avro RJ autopilot |
| `planche` | instrument panel (drawn dials) |
| `boitier` | mode box |
| `modes` | modes of a card |
| `iocp_sortie` | IOCP output |
| `iocp_entree` | IOCP input |
| `iocp_page` | IOCP booklet page |

## Paramètres

| Profil | Anglais | Où |
|---|---|---|
| `fonction` | function (from the dictionary) | toutes |
| `mode` | mode the control works in | toutes |
| `delai` | delay (debounce) | toutes |
| `afficheur` | display | toutes |
| `voyant` | indicator light | toutes |
| `zeros_devant` | leading zeros | afficheur |
| `chiffres_min` | minimum number of digits | afficheur |
| `eteint_si` | blank when | afficheur |
| `allume_si` | blank unless (lit if) | afficheur |
| `entree` | input | `interrupteur` |
| `entrees` | inputs | plusieurs types |
| `inverse` | inverted | `interrupteur`, `encodeur` |
| `commande_on` | command sent when switched on | `interrupteur` |
| `commande_off` | command sent when switched off | `interrupteur` |
| `commande_plus` | command to go up | `encodeur` |
| `commande_moins` | command to go down | `encodeur` |
| `bascule` | toggle command | `interrupteur`, `encodeur_vitesse` |
| `etat` | state (dataref) | `interrupteur` |
| `etat_on` | value of the state when on | `interrupteur` |
| `positions` | positions | `selecteur` |
| `defaut` | default | `selecteur` |
| `valeurs` | values | `selecteur`, `ecran_lcd`, `boitier` |
| `dataref` | dataref | plusieurs types |
| `datarefs` | datarefs | `manette_gaz` |
| `min` | minimum | `encodeur` |
| `max` | maximum | `encodeur` |
| `pas` | step | `encodeur`, `panneau_annonces` |
| `boucle` | wrap around | `encodeur` |
| `depart` | initial value | `encodeur` |
| `acceleration` | acceleration | `encodeur`, `poussoirs`, `boitier` |
| `transitions` | state changes per detent | `encodeur`, `boitier` |
| `entree_bascule` | input of the C/O button | `encodeur_vitesse` |
| `niveau_bascule` | active level of the C/O button | `encodeur_vitesse` |
| `ias` | IAS settings | `encodeur_vitesse` |
| `mach` | Mach settings | `encodeur_vitesse` |
| `ias_depart` | initial IAS | `encodeur_vitesse` |
| `mach_depart` | initial Mach | `encodeur_vitesse` |
| `altitude_de` | altitude taken from | `encodeur_vitesse` |
| `mach_dataref` | dataref of the IAS / Mach mode | `encodeur_vitesse` |
| `niveau` | active level (0 or 1) | `poussoirs`, `modes`… |
| `repeter` | repeat while held | `poussoirs` |
| `touches` | keys | `clavier` |
| `leds` | LEDs | `voyant`, `modes`, `boitier` |
| `source` | source | `ecran_cdu`, `iocp_page` |
| `cote` | side | `ecran_cdu` |
| `echelle` | scale factor | `jauge`, `iocp_sortie` |
| `echelles` | scale factors | `ecran_lcd`, `boitier` |
| `repos` | rest value | `jauge` |
| `course` | travel of the needle | `jauge` |
| `rotation` | rotation | `jauge` |
| `axe` | axis | `levier`, `manette_gaz` |
| `crans` | detents | `levier` |
| `ralenti` | idle | `manette_gaz` |
| `plein_gaz` | full throttle | `manette_gaz` |
| `coupure` | cutoff | `manette_gaz` |
| `valeur_coupure` | value written at cutoff | `manette_gaz` |
| `lignes` | lines | `ecran_lcd` |
| `largeur` | width | `ecran_lcd` |
| `encodeurs` | encoders | `boitier` |
| `tourner` | turn | `boitier` |
| `pousser` | push | `boitier` |
| `suivant` | next (mode) | `boitier`, `modes` |
| `changer` | change (mode) | `modes` |
| `sources` | sources | `panneau_radio` |
| `molette_externe` | outer knob | `panneau_radio` |
| `molette_interne` | inner knob | `panneau_radio` |
| `echange` | transfer (swap active / standby) | `panneau_radio` |
| `alimentation` | power: ON / OFF input (`panneau_radio`), supply voltage (`iocp_sortie`) | `panneau_radio`, `iocp_sortie` |
| `alimentation_on` | level of that input when on | `panneau_radio` |
| `active` | active frequency | `panneau_radio`, source |
| `attente` | standby frequency | `panneau_radio`, source |
| `grossier` | coarse tuning commands | `panneau_radio`, source |
| `fin` | fine tuning commands | `panneau_radio`, source |
| `decimales` | decimals | `panneau_radio`, source |
| `variables` | variables | cartes IOCP |
| `essai` | test values | `iocp_sortie` |
| `seuil` | threshold | `iocp_sortie` |
| `pages` | pages | `iocp_page` |
| `choix` | how the page is chosen | `iocp_page` |
| `canal` | channel | `dme` |
| `autotest` | self-test | `dme` |
| `retroeclairage` | backlight | `dme` |
| `sel` | SEL button | `dme` |
| `pwr` | PWR button | `dme` |
| `boutons` | buttons | `pilote_auto_rj` |
| `fd_gauche` | left flight director | `pilote_auto_rj` |
| `fd_droit` | right flight director | `pilote_auto_rj` |
| `at_arme` | autothrottle armed | `pilote_auto_rj` |
| `desengager` | disengage | `pilote_auto_rj` |
| `voyants` | indicator lights (list) | `panneau_annonces` |
| `colonnes` | columns | `panneau_annonces` |
| `premier` | index of the first light | `panneau_annonces` |
| `case` | size of a light | `panneau_annonces` |
| `portee` | range | `radar_meteo` |
| `portees` | ranges | `radar_meteo` |
| `niveaux` | precipitation levels | `radar_meteo` |
| `points` | points per line | `radar_meteo` |
| `bouton_mode` | mode knob | `radar_meteo` |
| `bouton_portee` | range knob | `radar_meteo` |
| `bouton_tilt` | tilt knob | `radar_meteo` |
| `tilt` | antenna tilt | `radar_meteo` |
| `ouverture` | width of the beam | `radar_meteo` |
| `gps` | which GNS 430 (1 or 2) | `gns430` |
| `bandeau` | strip under the page | `gns430` |
| `taille` | size (mm) | `planche` |
| `eclairage` | lighting | `planche` |

## Dictionnaire des fonctions

Les fonctions se lisent de gauche à droite : `radio.com1.echange` est l'échange des fréquences de la COM 1. `pepit fonctions` donne la liste, avec le dataref ou la commande d'X-Plane derrière chaque nom.

| Mot | Anglais |
|---|---|
| `pa` | autopilot |
| `vitesse` | speed |
| `vitesse_verticale` | vertical speed |
| `cap` | heading |
| `altitude` | altitude |
| `molette` | knob |
| `synchro` | sync |
| `engager` | engage |
| `deconnexion` | disconnect |
| `calage` | altimeter setting |
| `attente` | standby |
| `echange` | swap |
| `volets` | flaps |
| `levier` | lever |
| `transpondeur` | transponder |
