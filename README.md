# Pepit

Pilotage libre, sous **Linux**, des cartes d'interface d'un cockpit de simulateur de vol (**OpenCockpits**, **EFDE**, manettes Thrustmaster, cartes **Arduino / ESP** en wifi ou par USB, dont un programme générique pour Arduino Nano à téléverser une fois), relié à **X-Plane 12** sans plugin. Une alternative à SIOC, qui ne fonctionne que sous Windows.

La logique du cockpit se décrit en YAML : transpondeur, pilote automatique, radios, CDU, jauges, manettes des gaz. Pepit dessine aussi des instruments sur les écrans du cockpit, sans vue d'X-Plane : des cadrans décrits un par un dans un catalogue (en YAML, ou dessinés dans Inkscape), puis assemblés en planche de bord. Un seul outil pour tout le cockpit : cartes, jauges, afficheurs et écrans. Des profils complets relient le BAe 146 de Just Flight et le Boeing 737-800 de Laminar.

**Documentation : https://pierreznet.github.io/pepit/**

*In English: Pepit's interface (⋯ menu → Language) and the documentation, https://pierreznet.github.io/pepit/en/ (getting started, the application, the cards; the rest is being translated).*

**Forum (questions, montages, idées) : https://avrobb.org/forum/15-pepit**

**À venir (Pepit sur un mini-PC ou une Raspberry Pi, l'ergonomie, la 1.0…) : [feuille de route](ROADMAP.md)**

## Installation (Ubuntu / Debian)

Sans git ni `sudo`, la dernière version publiée (lisez le script avant de le lancer) :

```sh
sudo apt install python3-venv
wget https://github.com/pierrezNet/pepit/releases/latest/download/installer-pepit.sh
bash installer-pepit.sh
```

Pepit se met ensuite à jour lui-même (avec votre accord) ; vos réglages sont dans `~/Pepit`. Détails, accès aux cartes et installation depuis git pour développer : [Installation](https://pierreznet.github.io/pepit/demarrage/installation/).

## Démarrer

```sh
pepit-simulateur config/avions/bae146-jf    # le cockpit, relié à X-Plane (bouton « Lancer X-Plane »)
pepit-cartes                                # le banc de test : entrées, sorties, jauges
pepit-peripheriques                         # les périphériques USB, leur accès, leur historique
```

Les trois lanceurs (aussi dans le menu d'Ubuntu) ouvrent les pages d'**une seule application**, qui tourne en fond avec une icône dans la barre du haut : lancer `pepit-cartes` alors que Pepit tourne ajoute la page Cartes au Pepit ouvert. Le banc et le cockpit partagent les cartes. `pepit list` liste les cartes branchées en ligne de commande. Depuis un clone git, ces commandes sont dans `bin/` (`bin/pepit-cartes`…).

Suite : [premiers pas](https://pierreznet.github.io/pepit/demarrage/premiers-pas/), [cartes prises en charge](https://pierreznet.github.io/pepit/materiel/cartes/), [configuration](https://pierreznet.github.io/pepit/configuration/).

> Projet personnel, utilisé sur un cockpit réel. Les protocoles ont été retrouvés sur du matériel réel ou communiqués par les fabricants. Pepit n'est affilié ni à OpenCockpits, ni à EFDE, ni à Laminar Research.

## Licence

Logiciel libre sous **GPL-3.0-or-later**. Voir [LICENSE](LICENSE).
