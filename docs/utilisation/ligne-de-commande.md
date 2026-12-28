# Ligne de commande

```sh
pepit list [--all]               # détecter et classer les cartes
pepit watch [--axes]             # changements d'entrées (anti-rebond 50 ms)
pepit diag -s 10                 # repérer les entrées instables
pepit check                      # assistant : tester les entrées borne par borne
pepit outputs                    # assistant : tester les sorties une par une
pepit listen --port 1-14         # trames brutes, sans rien envoyer
pepit send --port 1-14 "…"       # envoyer une trame brute (essais)
pepit fonctions [dossier d'avion] [--filtre hdg]   # dictionnaire des fonctions
pepit fonctions --verifier           # ses noms comparés à ceux d'X-Plane lancé
pepit convertir [dossier d'avion]    # mettre des profils au format actuel
pepit mcp [--lecture]                # les outils de Pepit pour une IA
```

| Commande | Usage |
|---|---|
| `list` | Les cartes de cockpit branchées, leur type et leur port USB. `--all` ajoute les autres périphériques HID (claviers, joysticks…). |
| `watch` | Chaque changement d'entrée, filtré par l'anti-rebond. `--axes` montre aussi les axes. |
| `diag` | Écoute pendant quelques secondes sans rien toucher et signale les entrées qui changent d'elles-mêmes (fil mal serré, parasites). |
| `check` | Demande d'actionner chaque borne à son tour et dresse le bilan : correspondance borne → numéro, entrées mortes, pontées ou instables. |
| `outputs` | Allume les sorties une par une, avec confirmation, pour repérer chaque voyant. |
| `listen` | Les trames brutes reçues, sans rien envoyer à la carte : l'outil de rétro-ingénierie. |
| `send` | Envoie une trame brute à une carte (essais de protocole). |
| `fonctions` | Le [dictionnaire des fonctions](../configuration/dictionnaire.md) : nom, description, branchement, source. |
| `convertir` | Met vos profils au [format actuel](../configuration/migration.md), originaux gardés. Pepit le fait déjà en s'ouvrant : la commande sert pour un profil reçu, ou un PC sans écran. |
| `mcp` | Offre les outils de Pepit à une IA, qui lance la commande elle-même : [Brancher une IA](ia.md). `--lecture` retire l'outil qui écrit. |

`--port` désigne une carte par son port USB, utile quand plusieurs cartes sont branchées.
