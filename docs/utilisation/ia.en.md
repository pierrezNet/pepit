# Connecting an AI { #brancher-une-ia }

If you already have an AI that can use tools (Claude, for example), it can use Pepit's: recognize the button you operate, find the right X-Plane command, write the lines of the profile and check them. You describe what you want, it makes a proposal, you accept it or not.

It is free on Pepit's side, and optional: without an AI, nothing changes.

!!! tip "No API key to create here"
    Your AI uses its own account, the one it is already signed in to. The API key only concerns [the assistant](assistant.md) inside the Pepit window. These are two separate ways, take your pick.

!!! note "Two MCPs"
    The connection uses **MCP** (*Model Context Protocol*), a protocol shared by several AIs. It has nothing to do with the MCP in the cockpit, the autopilot's mode control panel.

## Connecting { #le-branchement }

The AI starts the `pepit mcp` command by itself. Give it the full path, replacing `vous` with your user name (from a git clone: the path of `bin/pepit`).

**Claude Code**, in a terminal:

```sh
claude mcp add --scope user pepit -- /home/vous/.local/bin/pepit mcp
claude mcp list        # pepit should be "Connected"
```

**Claude Desktop**: Settings → Developer → "Edit Config", then restart the application:

```json
{
  "mcpServers": {
    "pepit": {
      "command": "/home/vous/.local/bin/pepit",
      "args": ["mcp"]
    }
  }
}
```

**Another AI**: look in its settings for how to add a local ("stdio") MCP server, with the same command and the same argument.

The AI must run on the computer where Pepit is installed, the one with the cards.

## Using it { #sen-servir }

Leave Pepit open, with the profile to work on, then ask in your own words:

- "I want this button to turn on the landing lights." The AI tells you to operate the button, recognizes the card and the input, finds the command and suggests the lines.
- "What are inputs 12 and 13 of my io32 card for?"
- "My profile no longer loads, what is wrong?"

If X-Plane is running on the same computer with an aircraft loaded, the AI also searches its commands and datarefs, including those of the aircraft. Otherwise it only has the [function dictionary](../configuration/dictionnaire.md).

Read what it suggests: an AI can pick the wrong command even when the file has no mistakes. The safest is to try it in the aircraft afterwards.

The tools and the words of the profiles are in French in every language, but you can talk to the AI in yours.

## What it can do { #ce-quelle-peut-faire }

| Tool | Purpose |
|---|---|
| `etat` | (status) the loaded profile, the aircraft in X-Plane, the list of profiles |
| `cartes` | (cards) the cards plugged in, and the inputs already used |
| `ecouter` | (listen) recognize the control you operate (20 seconds) |
| `chercher` | (search) find a function, a command or a dataref |
| `documentation` | read this documentation |
| `lire` | (read) read the files of a profile |
| `verifier` | (check) report the mistakes in a text, without writing anything |
| `ecrire` | (write) write a file of the profile |

**`ecrire`** is the only tool that changes anything, and only a profile file or `materiel.yaml`:

- a text with a mistake is refused, and so is a file changed since the AI read it;
- the original is kept in `config/sauvegardes/avant-ia/`;
- Pepit reloads the profile at once.

Pepit asks the AI to wait for your approval before writing, but it is your AI software that enforces it: keep its confirmation prompt for this tool. To forbid writing altogether, add `--lecture` (read-only): `pepit mcp --lecture`. The AI then suggests the lines, and you copy them into [the Profile page](profil.md).

No tool sends a command to X-Plane, reads the aircraft's values, or turns on a light.

## What leaves your computer { #ce-qui-sort-de-votre-machine }

Pepit sends nothing: it answers the AI software installed on your computer, without opening a port. But that software usually passes on what it reads to the AI service: your profile files, the names of your cards, the paths of your folders. If you do not want that, do not connect one, or choose an AI that runs on your own computer.

## If it does not work { #si-ca-ne-marche-pas }

- **The server does not start**: run `pepit mcp` in a terminal. It should wait without an error (Ctrl+C to quit). Otherwise, check the path.
- **"Pepit is open but does not answer"**: quit Pepit (⋯ menu) and start it again, it dates from before the update.
- **Nothing is recognized when you operate a control**: the card must appear on [the Cards page](banc.md). Wi-Fi and IOCP cards cannot be listened to this way: their input numbers are those of their own program.
