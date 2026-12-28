# Installation

Pepit fonctionne sous Linux. Il est testé sur **Ubuntu** avec **X-Plane 12**.

## Installer Pepit

Une seule commande installe la dernière version publiée, sans git et sans `sudo`. Lisez d'abord le script : il dit en tête tout ce qu'il fait.

```sh
sudo apt install python3-venv
wget https://github.com/pierrezNet/pepit/releases/latest/download/installer-pepit.sh
less installer-pepit.sh                 # lire le script (touche q pour quitter)
bash installer-pepit.sh
```

Pepit apparaît dans le menu d'Ubuntu, avec une seule icône « Pepit » (clic droit : Simulateur, Cartes, Périphériques), et en ligne de commande : `pepit-simulateur`, `pepit-cartes`, `pepit-peripheriques`, `pepit-app`, `pepit`. Si ces commandes sont introuvables juste après l'installation, fermez puis rouvrez votre session : Ubuntu n'ajoute `~/.local/bin` au chemin des commandes qu'à l'ouverture de la session.

| Où | Quoi |
|---|---|
| `~/Pepit` | **vos réglages** : profils d'avions (`config/avions/`), `config/materiel.yaml`, réglages des cartes. Créé au premier lancement avec les profils d'exemple. Une mise à jour n'y touche jamais. |
| `~/.local/share/pepit` | le programme : une version par dossier (`versions/`), la version active (`courante`), l'environnement Python (`venv`, avec PySide6, PyYAML et esptool) |
| `~/.local/bin`, `~/.local/share/applications` | les commandes et les entrées du menu |

## Les mises à jour

Au premier lancement, Pepit demande s'il peut vérifier, une fois par jour au plus, qu'une nouvelle version est publiée. C'est une seule requête à GitHub, qui ne transmet rien sur vous ni sur votre cockpit. Quand une version paraît, un bandeau bleu l'annonce en haut de la fenêtre de Pepit, sur toutes les pages (« Pepit 0.4.1 est disponible ») ; son bouton, comme « Mettre à jour Pepit » dans le menu ⋯ (en haut à droite de la fenêtre) ou celui de l'icône, montre les nouveautés, installe la version puis relance Pepit. Au premier lancement de la nouvelle version, une fenêtre « Quoi de neuf » rappelle ce qui a changé depuis la vôtre. On peut aussi vérifier à la main (« Vérifier les mises à jour » dans le même menu), ou relancer `bash installer-pepit.sh`.

**Vous avez répondu « Non » et ne voyez jamais le bandeau ?** Menu ⋯ → cochez **« Chercher les nouvelles versions au lancement »** : Pepit vérifie aussitôt, puis à chaque lancement (une fois par jour au plus). La même case, décochée, arrête la vérification.

La version précédente est gardée. Pour y revenir :

```sh
cd ~/.local/share/pepit && ls versions        # par exemple 0.1.0 et 0.2.0
ln -sfn versions/0.1.0 courante
```

## L'accès aux cartes

Les cartes OpenCockpits et EFDE sont des périphériques HID que Linux réserve à `root`. Une installation unique, avec `sudo`, règle l'accès aux cartes connues et prépare le bouton « Autoriser » de la [page Périphériques](../utilisation/peripheriques.md), qui ouvre ensuite l'accès à tout autre périphérique sans mot de passe.

Lisez d'abord le script, puis lancez-le :

```sh
less ~/.local/share/pepit/courante/bin/pepit-installer    # touche q pour quitter
sudo ~/.local/share/pepit/courante/bin/pepit-installer
```

Il installe :

| Fichier | Rôle |
|---|---|
| `/etc/udev/rules.d/99-pepit.rules` | l'accès aux cartes OpenCockpits et EFDE pour le groupe `plugdev` |
| `/usr/local/libexec/pepit-autoriser` | l'assistant du bouton « Autoriser », propriété de `root` ; Pepit n'appelle jamais une copie modifiable |
| `/usr/share/polkit-1/actions/org.pepit.autoriser.policy` | la règle polkit : l'assistant se lance sans mot de passe pour l'utilisateur assis devant le PC, jamais pour une session distante |
| `/etc/udev/rules.d/70-pepit-autorises.rules` | les modèles autorisés par le bouton, vide au départ |

Débranchez puis rebranchez les cartes. Vérifiez que vous êtes dans le groupe `plugdev` avec la commande `id` ; sinon, ajoutez-vous avec `sudo usermod -aG plugdev $USER`, puis fermez et rouvrez votre session.

Le même script avec `--desinstaller` retire l'assistant et la règle polkit.

Les manettes Thrustmaster et autres joysticks n'ont besoin de rien : Pepit les lit par l'interface joystick de Linux, déjà accessible à l'utilisateur de la session.

## Programmer un Arduino depuis Pepit

Le programme générique Pepit se téléverse depuis Pepit lui-même (« Programmer cette carte », voir le [tutoriel](tutoriel-nano.md)), sans rien compiler : chaque version de Pepit apporte le programme déjà compilé.

- **Arduino Nano** : il faut l'outil `avrdude`, une fois : `sudo apt install avrdude`.
- **Wemos D1 mini** (ESP8266) et [carte écran](../materiel/cartes-wifi.md#un-petit-ecran-sans-programmer-la-carte-ecran-pepit) (ESP32) : rien à installer, l'outil (esptool) vient avec Pepit.

La carte doit être accessible : bouton « Autoriser » de la [page Périphériques](../utilisation/peripheriques.md), ou groupe `dialout` (`sudo usermod -aG dialout $USER`, puis fermez et rouvrez votre session).

PlatformIO n'est utile que pour les [cartes wifi](../materiel/cartes-wifi.md) à programme sur mesure, ou pour modifier le programme générique.

## Les fenêtres sous GNOME Wayland

Les fenêtres de Pepit retiennent leur taille. Pour qu'elles retiennent aussi leur position et leur écran (par exemple l'écran du CDU), elles passent par XWayland, qui demande ces bibliothèques :

```sh
sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-xkb1 libxkbcommon-x11-0
```

## Vérifier

```sh
pepit list
```

La commande affiche les cartes de cockpit branchées, leur type et leur port USB. Si une carte manque, ouvrez la page Périphériques (`pepit-peripheriques`) : elle montre chaque périphérique branché et si Pepit y a accès.

## Désinstaller

```sh
rm -r ~/.local/share/pepit ~/.local/bin/pepit*  ~/.local/share/applications/pepit-*.desktop
```

Vos réglages (`~/Pepit`) restent ; supprimez-les à la main si vous le voulez. L'accès aux cartes se retire avec `pepit-installer --desinstaller` (avant de supprimer le programme).

## Depuis git (pour développer)

Pour suivre le code au jour le jour ou contribuer :

```sh
sudo apt install python3-venv git
git clone https://github.com/pierrezNet/pepit.git && cd pepit
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Les commandes sont alors dans `bin/` (`bin/pepit-cartes`, `sudo bin/pepit-installer`…), et les réglages restent dans le dossier `config/` du clone. La mise à jour se fait par `git pull`. Le bouton « Programmer cette carte » compile le programme générique avec PlatformIO s'il est installé.

Publier une version (mainteneur) : mettre à jour `__version__` dans `pepit/__init__.py` et ajouter sa section à `CHANGELOG.md`, puis `git tag vX.Y.Z && git push origin vX.Y.Z`. GitHub Actions teste, compile les programmes des cartes et publie l'archive avec `installer-pepit.sh`.
