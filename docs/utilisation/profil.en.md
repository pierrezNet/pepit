# The Profile page { #la-page-profil }

The Profile page is Pepit's text editor: you write the YAML files of the loaded profile there, without opening another program. It underlines mistakes, suggests names and shows the changes before saving them. Open it from the rail on the left, or with **Ctrl+4**.

To assign a button without writing YAML, [the wizard on the Cards page](banc.md) is still the easiest way; this page is for everything else, and for touching up what the wizard wrote.

<figure markdown>
![The Profile page: on the left the files of the bae146-jf profile, on the right the transponder file with a misspelled word underlined in red, and below the text the mistake explained](../assets/images/profil.png)
<figcaption>"fonctoin" instead of "fonction": the mistake is on line 18, with the closest name.</figcaption>
</figure>

## The files { #les-fichiers }

The list on the left shows the files of the loaded profile and, under "All profiles", the shared `materiel.yaml`. A dot after the name (`radio.yaml •`) marks a file that has been changed but not saved yet. To work on another profile, choose it in the top bar; whatever is not saved waits for you, as long as Pepit stays open.

**"New file…"** adds a file to the profile, already started (`format: 1`, `instruments:`). It is only created on disk when you save. What goes in each file: [Organization](../configuration/index.md).

Two other ways lead to a file:

- the red banner of a profile with an error has an **"Open …"** button: it goes to the file, at the mistake;
- on the Simulator page, right-click an instrument, then **"Open its file"**.

## Writing { #ecrire }

**Ctrl+Space** suggests what can be written where the cursor is: the settings of the control, the types, your cards, the dials, the functions of the [dictionary](../configuration/dictionnaire.md). If X-Plane is running on the same computer, its commands and datarefs are suggested too, including those of the loaded aircraft: type one or two words of their name.

| Shortcut | Effect |
|---|---|
| Ctrl+Space | suggest what can be written here |
| Ctrl+S | save |
| Ctrl+Z, Ctrl+Shift+Z | undo, redo |
| Tab, Shift+Tab | indent or unindent the selected lines |
| Ctrl+/ | comment out, or uncomment |

## Mistakes { #les-fautes }

Pepit checks the text as you write. A mistake is underlined in red and explained below the text, with its line; a click takes you there. The whole profile is checked along with it: a card that does not exist, an input already used by another control.

Not every word is checked, because some of them are yours:

| Set by Pepit | Free |
|---|---|
| the settings (`instruments`, `commandes`, `carte`, `type`, `entree`…) and the types (`poussoir`, `encodeur`…) | the name of an instrument or of a control, the text of a `libelle` |

The name of a card is yours too, but it must be the same in `materiel.yaml` and in the profile.

What the French names mean: the [French-English lexicon](../configuration/lexique.md).

A **warning**, in orange, does not block anything. It appears when you rename an annunciator panel or an instrument panel whose screen has been set up: the video output and the framing are stored under the name of the control, and do not follow the new one. Go back to the old name to find them again, or set the screen up again on the Simulator page.

## Saving { #enregistrer }

- **"Show changes"** shows what will be added and removed, before writing.
- **"Discard changes"** goes back to the last saved version.
- **"Save"** (Ctrl+S) writes the file. Pepit reloads the profile at once: the change acts on the cockpit without restarting Pepit.

If a mistake remains, Pepit asks you to confirm before saving: the profile would no longer load until it is fixed. When you quit, Pepit also asks what to do with unsaved files.

## With another editor { #avec-un-autre-editeur }

You can keep writing your profiles in the editor of your choice: Pepit reloads the profile as soon as one of its files changes, and the page shows the new version. If you were changing that same file in Pepit, nothing is overwritten: the page offers **"Use the version on disk"** or **"Keep mine"**.
