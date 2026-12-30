# The assistant { #lassistant }

The panel on the right answers your questions and suggests changes to the profile. You say what you want in your own words; it finds the button, the right X-Plane command and the lines to write, then shows you the change. Nothing is written without "Apply".

<figure markdown>
![The Pepit window with the assistant open on the right: asked about input 30 of the MCP, it answers that it is the A/T ARM switch, which engages or disconnects the autopilot](../assets/images/volet-question.png)
<figcaption>A question about the wiring ("What is input 30 of my MCP for?"): the assistant read the profile to answer. This question cost about $0.02.</figcaption>
</figure>

It is optional: Pepit stays free and complete without it. To remove the panel: ⋯ menu → untick "Assistant".

## Setting it up { #le-mettre-en-route }

The assistant uses **Claude**, Anthropic's model, with **your own API key**. You pay Anthropic directly for your usage; Pepit takes nothing and does not see your account.

1. Create an account on [platform.claude.com](https://platform.claude.com/settings/keys), add credit to it and create a key. When asked where your code runs, choose the option for **anywhere else, with an API key**: the other choices do not give you a key. Copy it right away. A Claude subscription (the app) is not enough: the API is billed separately.
2. In Pepit, open the panel, then **"Set up the assistant…"**.
3. Paste the key, choose the model, **"Check and save"**. The check is free.

<figure markdown>
![The "Set up the assistant" window: the API key field and the choice of model](../assets/images/volet-reglages.png)
<figcaption>The key is pasted here, once.</figcaption>
</figure>

!!! tip "Do you have a subscription to an AI?"
    You can also [connect it to Pepit](ia.md), without an API key: it uses the same tools, from its own window.

## Using it { #sen-servir }

- "I want this button to turn on the landing lights." It tells you to operate the button and recognizes the card and the input.
- "What do inputs 12 and 13 of my io32 card do?"
- "My profile no longer loads, what is wrong?"

When it suggests a change, added lines are in green, removed lines in red:

- **"Apply"** writes the file. The original is kept in `config/sauvegardes/avant-ia/`, and the cockpit follows right away;
- **"Reject"** changes nothing;
- or **write what is wrong** ("no, on input 5"): it corrects its suggestion.

<figure markdown>
![A suggestion in the panel: four lines added in green in eclairage.yaml, with the "Reject" and "Apply" buttons](../assets/images/volet-proposition.png)
<figcaption>Nothing is written until you choose.</figcaption>
</figure>

You are never shown a text with a mistake in it. But an AI can pick the wrong command in a file without mistakes: read it, then try it in the aircraft.

If X-Plane is running on the same machine with an aircraft loaded, it also searches the aircraft's commands and datarefs. Otherwise it only has the [function dictionary](../configuration/dictionnaire.md).

The assistant sends no command to X-Plane, does not read the aircraft's values and lights no indicator.

## What it costs { #ce-que-ca-coute }

Below the question field, the panel shows an **estimate** of what the conversation has cost, based on Anthropic's public prices. The exact amount is in your account; an answer stopped halfway is not counted in it, but Anthropic bills it.

- A simple question about a profile cost **about $0.02** in our test, with Claude Sonnet 5.6. A complete change, with its searches, costs more.
- The whole conversation is sent again with each question: **"New conversation"** starts from scratch, and costs less when you change subject.
- **Claude Sonnet 5.6** costs half as much per token as Claude Opus 5.6. The choice is in "Settings".
- After 30 steps for a single question, the assistant stops by itself.
- You can set a spending limit in your Anthropic account.

## What leaves your machine { #ce-qui-sort-de-votre-machine }

Nothing, as long as you do not ask a question. When you ask one, Pepit sends Anthropic your message, the page on screen, and what the assistant looks up to answer: the profile files, `materiel.yaml`, the name and port of your cards, the paths of your folders (which may include your user name), the documentation. Anthropic keeps these exchanges under its own terms, for 30 days with Claude Opus 5.6.

**The key** is in a separate file, `~/.config/pepit/cle-claude`, which only your account can read. It is neither in the log nor in the diagnostic report. "Settings" → "Remove the key" deletes it from your machine; to cancel it completely, delete it in your Anthropic account too.
