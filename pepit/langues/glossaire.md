# Glossaire des traductions

Les termes de Pepit, fixés pour toutes les traductions (validé le 2026-12-16).

| Français | English |
|---|---|
| carte (MasterCard, Nano…) | card |
| profil (d'avion) | aircraft profile |
| pages Simulateur / Cartes / Périphériques | Simulator / Cards / Devices |
| assistant d'assignation, assignation | assignment wizard, assignment |
| planche (de bord) | panel |
| cadran | dial |
| voyant | light |
| afficheur | display |
| entrée / sortie | input / output |
| interrupteur, sélecteur, poussoir, encodeur | switch, selector, push button, encoder |
| manette des gaz, levier à crans | throttle, detent lever |
| jauge | gauge |
| dictionnaire des fonctions | function dictionary |
| banc de test | test bench |
| mire | test pattern |
| journal | log |
| programmer (une carte) | flash |
| Relire le profil / Réaligner le cockpit | Reload profile / Resync cockpit |

L'anglais est celui des États-Unis (color, center, gray, catalog, license), dans l'interface
comme dans la documentation.

Les noms des fichiers YAML et leurs clés restent en français dans toutes les langues
(`fonction:`, `entrees:`…) : on les cite tels quels, entre guillemets ou en `code`.

## À garder tel quel dans une traduction

Le code découpe ou compare certains textes traduits : la traduction doit garder ces morceaux.

- `{texte} (X-Plane absent)` : garder ` (` juste après `{texte}` (les pages découpent la
  valeur sur ` (`).
- Les invites du banc de test en ligne de commande : le code accepte `o` ou `y` pour oui, et
  `o` ou `l` (lit) pour une sortie allumée ; ailleurs, garder les lettres que le code compare
  (`q`, [Entrée]).
- Les libellés des broches du Nano : garder « Arduino Nano » tel quel (remplacé ensuite par
  le nom de la carte).
- Tous les champs `{…}` : mêmes noms, même nombre (vérifié par
  `python -m pepit.langues.extraire --verifier`).
