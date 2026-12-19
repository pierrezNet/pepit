# Getting help { #obtenir-de-laide }

Something doesn't work? The [Pepit forum](https://avrobb.org/forum/15-pepit) (in French) is there for that. Two Pepit tools let you describe the problem without anyone needing access to your PC.

## The diagnostic report { #le-rapport-de-diagnostic }

⋯ menu (top right of the window, or the menu of the Pepit icon) → **"Diagnostic report (for the forum)…"**. Pepit gathers what is needed to help you:

- its version, and how it is installed;
- the system, Python, the tools (avrdude, PlatformIO) and access to the cards ("Allow" wizard, `plugdev` and `dialout` groups);
- the loaded profile and its error if any, the link with X-Plane and the loaded aircraft, the state of each card of the profile;
- the cards detected and, for an Arduino running the generic program, how it introduces itself (program version, screen, inputs);
- the USB devices plugged in and their access;
- the end of the Simulator page log, and the end of the Pepit log (below).

The text is shown before it is copied: read it through, remove whatever you like, then **Copy** and paste it into your message. Nothing personal is in it: your home folder is replaced by `~`, and neither the serial numbers of the devices nor your user name appear.

## When an error shows up { #quand-une-erreur-saffiche }

An error always shows up in the same place: a **red banner at the top of the window**, whatever the page (a card that no longer answers, an invalid profile, an unexpected Pepit error). Further errors are added to it ("and 2 others"); **Details…** shows them all, with what you need to understand an unexpected error, and **Close** clears them. A profile error says which file and which line it is in, with a button to open that file; it goes away by itself once the profile is fixed and saved.

Everything is also written to the **Pepit log**, `~/.local/state/pepit/pepit.log` ("Open the log" button in the details), which the diagnostic report includes: this way a problem can be understood afterwards, even with the window closed.

## The serial console of an Arduino { #la-console-serie-dun-arduino }

For a card running the generic Pepit program (Nano, D1 mini), the Cards page shows a **Serial console**: the lines the card sends (← ) and those Pepit sends it (→ ). By default, the state of the inputs (`E …`), repeated every second, is only shown when it changes.

You can also write a line to it: `?` asks it to introduce itself. Its answer, for example

```
PEPIT NANO 4 entrees=0,2,4-5,12-14 ecran=aucun carte=d1mini
```

gives the version of its program, the pins it reads and the screen it found (`aucun`: no I2C module; `i2c:27`: module at address 0x27; `direct` or `st7920`: screen wired directly, set in the "Screen" section). The full protocol is described at the top of `arduino/pepit_nano/pepit_nano.ino`.
