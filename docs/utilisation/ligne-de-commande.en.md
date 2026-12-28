# Command line { #ligne-de-commande }

```sh
pepit list [--all]               # detect and classify the cards
pepit watch [--axes]             # input changes (50 ms debounce)
pepit diag -s 10                 # spot unstable inputs
pepit check                      # wizard: test the inputs pin by pin
pepit outputs                    # wizard: test the outputs one by one
pepit listen --port 1-14         # raw frames, without sending anything
pepit send --port 1-14 "…"       # send a raw frame (tests)
pepit fonctions [dossier d'avion] [--filtre hdg]   # function dictionary ([aircraft folder])
pepit fonctions --verifier           # its names compared with those of the running X-Plane
pepit convertir [dossier d'avion]    # bring profiles to the current format ([aircraft folder])
pepit mcp [--lecture]                # Pepit's tools for an AI
```

| Command | Use |
|---|---|
| `list` | The cockpit cards plugged in, their type and their USB port. `--all` adds the other HID devices (keyboards, joysticks…). |
| `watch` | Every input change, filtered by the debounce. `--axes` also shows the axes. |
| `diag` | Listens for a few seconds without touching anything and reports the inputs that change on their own (loose wire, interference). |
| `check` | Asks you to operate each pin in turn and draws up a report: pin → number mapping, dead, bridged or unstable inputs. |
| `outputs` | Turns the outputs on one by one, with confirmation, to identify each light. |
| `listen` | The raw frames received, without sending anything to the card: the reverse-engineering tool. |
| `send` | Sends a raw frame to a card (protocol tests). |
| `fonctions` | The [function dictionary](../configuration/dictionnaire.md): name, description, wiring, source. |
| `convertir` | (convert) Brings your profiles to the [current format](../configuration/migration.md), originals kept. Pepit already does it when it starts: the command is for a profile you received, or a PC without a screen. |
| `mcp` | Offers Pepit's tools to an AI, which starts the command by itself: [Connecting an AI](ia.md). `--lecture` (read-only) removes the tool that writes. |

`--port` designates a card by its USB port, useful when several cards are plugged in.
