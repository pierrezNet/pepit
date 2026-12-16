# Contribuer

## Échanger

- **Questions, montages, idées** : sur le [forum de Pepit](https://avrobb.org/forum/15-pepit). C'est le bon endroit pour montrer son cockpit ou demander comment brancher une carte.
- **Défauts reproductibles** : une [issue GitHub](https://github.com/pierrezNet/pepit/issues), avec la carte, l'avion, ce qui était attendu et ce qui s'est passé (et, si possible, la sortie de `bin/pepit list`).

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -t .
```

Les tests n'ont besoin ni des cartes ni d'X-Plane : ils rejouent des captures réelles (`tests/data/`) et simulent le simulateur.

## Structure du projet

```
arduino/        programmes des cartes Arduino / ESP (identifiants wifi dans secrets.h, non publié)
bin/            lanceurs : pepit (ligne de commande), pepit-app (dernière page), pepit-simulateur,
                pepit-cartes, pepit-peripheriques ; pepit-installer (droits matériels, une fois, sudo)
config/         configuration : matériel, dictionnaire, un dossier par avion
docs/           ce site (MkDocs Material)
pepit/app/      l'application : une seule instance, trois pages, icône de la barre du haut
pepit/hw/       accès aux cartes et protocoles (hidraw, evdev, serveur IOCP…), concentrateur,
                périphériques USB et autorisations
pepit/diag/     bruit, assistants de test des entrées et des sorties
pepit/logic/    configuration, dictionnaire des fonctions, types de commandes, moteur
pepit/langues/  langue de l'interface : tr(), traductions (en.po), glossaire, extracteur
pepit/sim/      liaison X-Plane (UDP et API web), lancement d'X-Plane
pepit/gui/      pages Cartes (banc de test) et Périphériques
pepit/panel/    page Simulateur (le cockpit, écran physique du CDU)
tests/          tests unitaires et captures réelles
udev/           règle d'accès aux cartes, assistant d'autorisation et sa règle polkit
```

## La règle d'architecture

**L'affichage n'affiche que.** Les protocoles et les calculs vivent dans `pepit/hw/`, la logique et la liaison au simulateur dans `pepit/logic/` et le YAML. Les fenêtres (`gui/`, `panel/`) ne font qu'afficher et appeler ces fonctions. Les cartes Arduino suivent la même règle : elles dessinent ce qu'on leur envoie, les données restent dans le YAML.

Si une fenêtre a besoin d'un calcul, il descend d'abord dans `hw/` ou `logic/`, avec un test.

## Ajouter une carte

1. Capturer ses trames sans rien lui envoyer : `bin/pepit listen --port …`.
2. Écrire le décodage dans `pepit/hw/` et le rejouer dans un test sur la capture.
3. Déclarer son type dans `pepit/hw/cards.py` (nom USB, entrées, sorties, ce qui est vérifié).
4. Ne rien écrire à une carte avant d'avoir compris son protocole.

## Ajouter un avion

1. Copier un dossier de `config/avions/`.
2. Relever les commandes et datarefs propres à l'avion (lecture seule) et les mettre dans son `fonctions.yaml`.
3. Citer ces fonctions dans les fichiers d'instruments.
4. N'ajouter au dictionnaire de base (`config/dictionnaire/xplane.yaml`) que des branchements essayés, avec la date et l'avion dans `verifie`.

## Les textes de l'interface et leurs traductions

Les textes sont écrits **en français dans le code** et traduits à l'affichage
(`pepit/langues/`, format gettext, sans Qt : la logique s'en sert aussi).

- `tr("Carte introuvable")` pour un texte affiché ; avec des valeurs :
  `tr("{nom} : port {port}").format(nom=…, port=…)`, jamais de f-string dans `tr()` ;
- `trn("{n} carte", "{n} cartes", n).format(n=n)` pour un singulier et un pluriel ;
- `N_("Clair")` pour une constante de module, traduite là où on l'affiche
  (`langues.tr(variable)`) : un `tr()` exécuté au chargement d'un module resterait en
  français, la langue n'étant choisie qu'au lancement.

Ne passent pas par `tr()` : le journal (`log.…`), les clés YAML et les identifiants, le
texte envoyé aux cartes ou à X-Plane, les textes d'avionique. Un texte que le code compare
reste en français ; on traduit seulement sa copie affichée (voir `Engine.etat_affiche`).

Après avoir ajouté ou changé des textes :

```sh
.venv/bin/python -m pepit.langues.extraire
```

met à jour `pepit/langues/en.po`. Les tests échouent tant qu'il n'est pas à jour, qu'un
texte n'y est pas traduit, ou qu'une traduction perd un champ `{…}`.

**Traduire** : ouvrir le fichier `.po` avec [Poedit](https://poedit.net/) ou un éditeur de
texte et remplir les lignes `msgstr`, en suivant le glossaire `pepit/langues/glossaire.md`
(les mots de Pepit et leur traduction, et les morceaux à garder tels quels).

**Ajouter une langue** : ajouter son code à `LANGUES` dans `pepit/langues/__init__.py`
(`"de": "Deutsch"`), lancer l'extracteur, qui crée `de.po`, puis le traduire. Un texte pas
encore traduit s'affiche en français. Les boutons propres à Qt (Oui, Annuler…) prennent la
traduction fournie avec Qt.

## La documentation

Les pages sont dans `docs/`, en Markdown. Pour les voir en local :

```sh
.venv/bin/pip install -r requirements-docs.txt
.venv/bin/mkdocs serve
```

Le site est publié automatiquement par une action GitHub à chaque modification de `docs/` sur la branche `main`.

## Remerciements

Le format des entrées Master Card et le codage des sorties ont été établis en lisant le code de [xpiocards](https://sourceforge.net/projects/xpiocards/) et de [xpcockpit](https://github.com/retostockli/xpcockpit) (Reto Stöckli). Pepit est une réécriture indépendante : aucun code de ces projets n'a été copié. Les protocoles du DME et du bus de jauges ont été communiqués par EFDE.

## Licence

Pepit est un logiciel libre, distribué sous la **GNU General Public License, version 3 ou toute version ultérieure** (GPL-3.0-or-later), comme xpcockpit, dont il s'inspire.
