# Contribuer

## Échanger

- **Questions, montages, idées** : sur le [forum de Pepit](https://avrobb.org/forum/15-pepit). C'est le bon endroit pour montrer son cockpit ou demander comment brancher une carte.
- **Défauts reproductibles** : une [issue GitHub](https://github.com/pierrezNet/pepit/issues), avec la carte, l'avion, ce qui était attendu et ce qui s'est passé (et, si possible, la sortie de `bin/pepit list`).

## Tests

```sh
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .
```

Les tests n'ont besoin ni des cartes ni d'X-Plane : ils rejouent des captures réelles (`tests/data/`) et simulent le simulateur. Les fenêtres se construisent hors écran (`offscreen`), avec des réglages Qt dans un dossier jetable : un test ne touche jamais aux réglages de votre Pepit.

**Jamais de vrai matériel ni de vrai X-Plane dans un test ou une capture d'écran.** Ouvrir le port série d'un Arduino le redémarre ; un moteur qui se croit relié à X-Plane lui écrit la position du cockpit. `tests/test_largeurs.sans_materiel()` remplace tout ce qui ouvre un port (série, Nano, IOCP, serveur de la tablette), le sondeur des Nano, et tout ce qui parle à X-Plane (UDP, API web, radar) : à reprendre pour toute fenêtre qui charge un vrai profil.

## Structure du projet

```
arduino/        programmes des cartes Arduino / ESP (identifiants wifi dans secrets.h, non publié)
bin/            lanceurs : pepit (ligne de commande), pepit-app (dernière page), pepit-simulateur,
                pepit-cartes, pepit-peripheriques ; pepit-installer (droits matériels, une fois, sudo)
config/         configuration : matériel, dictionnaire, un dossier par avion
docs/           ce site (MkDocs Material)
pepit/app/      l'application : une seule instance, quatre pages, icône de la barre du haut
pepit/hw/       accès aux cartes et protocoles (hidraw, evdev, serveur IOCP…), concentrateur,
                périphériques USB et autorisations
pepit/diag/     bruit, assistants de test des entrées et des sorties
pepit/logic/    configuration, dictionnaire des fonctions, types de commandes, moteur
pepit/langues/  langue de l'interface : tr(), traductions (en.po), glossaire, extracteur
pepit/serveur_mcp.py   serveur MCP (« pepit mcp ») ; ses outils sont dans logic/outils.py
pepit/sim/      liaison X-Plane (UDP et API web), lancement d'X-Plane
pepit/gui/      coque de la fenêtre, thème (jetons, feuille de style), briques, galerie,
                assistant d'assignation, pages Cartes (banc de test), Périphériques et Profil
pepit/panel/    page Simulateur (le cockpit, écrans, aperçus et mires)
tests/          tests unitaires et captures réelles
udev/           règle d'accès aux cartes, assistant d'autorisation et sa règle polkit
```

## La règle d'architecture

**L'affichage n'affiche que.** Les protocoles et les calculs vivent dans `pepit/hw/`, la logique et la liaison au simulateur dans `pepit/logic/` et le YAML. Les fenêtres (`gui/`, `panel/`) ne font qu'afficher et appeler ces fonctions. Les cartes Arduino suivent la même règle : elles dessinent ce qu'on leur envoie, les données restent dans le YAML.

Si une fenêtre a besoin d'un calcul, il descend d'abord dans `hw/` ou `logic/`, avec un test.

## L'interface : thème et briques

Les couleurs, tailles de texte et espacements sont des **jetons** (`pepit/gui/jetons.py`), en deux thèmes, sombre et clair. La feuille de style (`pepit/gui/qss.py`) ne cite que des jetons (`@accent`, `@px_rayon`) ; une fenêtre ne donne jamais de couleur en dur, elle pose un rôle (`setProperty("role", "principal")`, `"secondaire"`, `"alerte"`…) que la feuille de style habille. Ce qui ne se fait pas en feuille de style se dessine avec les jetons du thème en cours (`theme.couleur("accent")`) : pastilles d'état, lignes de listes, cadrans, avant / après d'un fichier. Ces pièces communes sont dans `pepit/gui/briques.py`.

Pour voir chaque composant dans ses états, en sombre et en clair :

```sh
.venv/bin/python -m pepit.gui.galerie            # ou : … galerie clair
```

Les tests vérifient les contrastes des jetons, et que la fenêtre entière tient dans l'écran de référence, 1280 × 800, en français et en anglais (`tests/test_largeurs.py`).

### Captures d'écran

Pour voir une modification d'un coup d'œil, ou refaire les images de la doc :

```sh
.venv/bin/python -m tests.captures                       # tout, dans reports/captures/
.venv/bin/python -m tests.captures --langues en --themes clair --quoi assistant
.venv/bin/python -m tests.captures --reduire             # PNG en 256 couleurs, comme la doc
.venv/bin/python -m tests.captures --doc                 # refait les images de la doc
```

En une dizaine de secondes, sans matériel ni X-Plane, le script capture :

- **`fenetre`** : les quatre pages dans la fenêtre de 1280 × 800, avec le profil `bae146-jf`. Chaque page est prise avec l'assistant replié, puis ouvert avec une réponse d'exemple ;
- **`assistant`** : les trois étapes de l'assistant d'assignation (poussoir sur l'entrée 6, commande du phare anticollision).

Les images sont prises en français et en anglais, en sombre et en clair, et nommées `fenetre-en-clair-cartes-assistant.png`, `assistant-fr-sombre-2-choisir.png`, etc.

**`--doc`** refait les images de la doc à leur place, dans `docs/assets/images/` : la fenêtre, les mires du radar et du CDU, les pages Cartes, Périphériques et Profil, l'assistant d'assignation pas à pas et la liste des assignations. Elles sont en français, en thème sombre et réduites. Après un changement d'interface, une commande suffit, puis `git diff --stat docs/assets/images` montre ce qui a changé.

Le script n'écrit rien chez vous, hors de son dossier de sortie : réglages Qt jetables, profils jetables, ports et serveurs remplacés comme dans les tests. Il ne parle pas non plus à un X-Plane lancé à côté : aucun paquet UDP ne part, l'API web n'est ni lue ni écoutée (`tests/test_largeurs.sans_materiel()`, vérifié par un test). Sans `--doc`, les images vont dans `reports/`, que git ne suit pas. `--reduire` passe par Pillow, celui du venv ou à défaut celui du `python3` du système.

## Ajouter un écran ou une jauge : sa mire

Tout type d'instrument qui envoie une image ou des valeurs au matériel (écran, jauge, afficheur) a une **mire d'essai** : une image ou des valeurs connues, envoyées par une case de sa vue dans la page Simulateur, même sans X-Plane. Dans la classe du type (`pepit/logic/`) :

- `ESSAI = N_("…")` : le libellé de la case ;
- `essai` : vrai pendant la mire (une propriété si cocher doit déclencher quelque chose) ;
- `sans_essai` : la raison pour laquelle la case est grisée, ou `None`.

La vue pose la case avec `panel/outils.case_essai(ctrl)`. `tests/test_mires.py` échoue si un nouveau type d'écran ou de jauge n'a pas sa mire.

La vue d'un écran ou d'un afficheur dessiné suit toujours la même disposition : l'écran à gauche, dans `panel/outils.CadreApercu` (proportions gardées, jamais plus haut que la page visible), ses réglages à droite, moitié-moitié, avec `panel/outils.deux_colonnes`. `tests/test_cdu_essai.TestEcransEnDeuxColonnes` vérifie chaque vue.

## Le volet de l'assistant

Le panneau de droite affiche ce que lui donne un **fournisseur** (`pepit/logic/assistant.py`, sans Qt) : des messages, des propositions de modification d'un fichier, des suggestions. Une proposition n'écrit rien sans « Appliquer », et refuse d'écrire si le fichier a changé depuis. Un mot d'un message écrit `[[13|entree_13]]` s'affiche « 13 » encadré ; cliqué, la page affichée le montre (`page.surligner("entree_13")`).

Le vrai fournisseur est `pepit/logic/claude.py` : il répond au fil de l'eau, depuis un autre fil, avec les outils de `pepit/logic/outils.py` (ceux du serveur MCP). `tests/test_claude.py` l'essaie contre un faux service, sans clé ni réseau.

Pour voir le panneau avec des exemples, dont les propositions portent sur des copies jetables (le profil n'est jamais modifié) :

```sh
PEPIT_ASSISTANT=factice bin/pepit-simulateur
```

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

**En anglais**, une page traduite se place à côté de la française : `docs/x/page.en.md` pour `docs/x/page.md` (extension mkdocs-static-i18n). Une page pas encore traduite s'affiche en français dans le site anglais (`/en/`). Pour traduire une page :

- garder les termes du glossaire (`pepit/langues/glossaire.md`) et les textes anglais de l'interface (`pepit/langues/en.po`) ;
- laisser en français ce qui est le format des fichiers : clés et valeurs YAML, noms du dictionnaire, noms de fichiers ;
- donner à chaque titre l'ancre du titre français, pour que les liens marchent dans les deux langues : `## Declaring a card { #declarer-une-carte }` ;
- lier `page.md`, jamais `page.en.md`.

`tests/test_doc_en.py` vérifie les ancres et les liens. Une page française modifiée demande la même modification dans sa traduction.

## Remerciements

Le format des entrées Master Card et le codage des sorties ont été établis en lisant le code de [xpiocards](https://sourceforge.net/projects/xpiocards/) et de [xpcockpit](https://github.com/retostockli/xpcockpit) (Reto Stöckli). Pepit est une réécriture indépendante : aucun code de ces projets n'a été copié. Les protocoles du DME et du bus de jauges ont été communiqués par EFDE.

## Licence

Pepit est un logiciel libre, distribué sous la **GNU General Public License, version 3 ou toute version ultérieure** (GPL-3.0-or-later), comme xpcockpit, dont il s'inspire.
