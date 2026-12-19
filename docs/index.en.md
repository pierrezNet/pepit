---
hide:
  - navigation
  - toc
---

<div class="pepit-hero" markdown>

<div markdown>

# Pepit { #pepit }

<p class="pepit-hero__lede">The free SIOC for Linux: your OpenCockpits, EFDE and Arduino cards, connected to X-Plane 12, with no plugin. The cockpit is described in YAML.</p>

<div class="pepit-hero__buttons" markdown>
[Install](demarrage/installation.md){ .md-button .md-button--primary }
[First steps](demarrage/premiers-pas.md){ .md-button }
[GitHub](https://github.com/pierrezNet/pepit){ .md-button }
[Forum (in French)](https://avrobb.org/forum/15-pepit){ .md-button }
</div>

<ul class="pepit-hero__tags">
<li>Linux</li><li>X-Plane 12</li><li>OpenCockpits</li><li>EFDE</li><li>Arduino / ESP</li><li>GPL-3.0</li>
</ul>

</div>

<div class="pepit-hero__panel">
<img src="assets/mcp.svg" alt="Lit MCP front panel: course 045, speed 250, heading 310, altitude 17400, vertical speed -1200, HDG SEL, ALT HLD and CMD A modes engaged">
</div>

</div>

## What Pepit does { #ce-que-fait-pepit }

<div class="grid cards" markdown>

-   :material-usb-port:{ .lg .middle } **Your cards, recognized**

    ---

    OpenCockpits, EFDE, Thrustmaster throttles: detected as soon as they are plugged in, with no driver to install, checked input by input on the test bench, and their access opened with one click.

    [:octicons-arrow-right-24: Supported cards](materiel/cartes.md)

-   :material-airplane-takeoff:{ .lg .middle } **Connected to X-Plane 12**

    ---

    MCP, CDU and its screen, radio, transponder, gauges, throttles: complete aircraft profiles for the BAe 146 and the Boeing 737-800, picked according to the loaded aircraft. X-Plane starts with one click.

    [:octicons-arrow-right-24: The Simulator page](utilisation/cockpit.md)

-   :material-wifi:{ .lg .middle } **Arduino and ESP cards**

    ---

    Cards written for SIOC connect to Pepit just as they do to SIOC (IOCP protocol), over Wi-Fi or through the USB cable. An Arduino Nano gets a generic program, uploaded once: everything else is set in Pepit.

    [:octicons-arrow-right-24: Arduino and ESP cards](materiel/cartes-wifi.md)

-   :material-file-cog-outline:{ .lg .middle } **A cockpit in YAML**

    ---

    Selectors, encoders, lights, gauges: each part is described in a few lines, with readable function names.

    [:octicons-arrow-right-24: Control types](configuration/types.md)

-   :material-gauge:{ .lg .middle } **Instruments on your screens**

    ---

    Airspeed indicator, attitude indicator, HSI, RMI… drawn by Pepit behind a cut-out faceplate, with no X-Plane view and no frames per second lost. Each dial is described once in a catalog, in YAML or drawn in Inkscape, then placed on a panel.

    [:octicons-arrow-right-24: Dials and panels](configuration/cadrans.md)

</div>

## Three layers, one method { #trois-couches-une-methode }

Every part of the cockpit follows the same path. Changing aircraft, or one day changing simulator, only touches the last step.

```mermaid
flowchart LR
    A["Hardware<br/><small>card and channel<br/>checked on the bench</small>"] --> B["Logic<br/><small>instrument in YAML<br/>with no mention of the simulator</small>"]
    B --> C["Dictionary<br/><small>transpondeur.code,<br/>pa.mode.hdg…</small>"]
    C --> D["X-Plane 12<br/><small>datarefs<br/>and commands</small>"]
```

[:octicons-arrow-right-24: The function dictionary](configuration/dictionnaire.md)

## Get started in three commands { #demarrer-en-trois-commandes }

<div class="pepit-steps" markdown>

1.  **See the cards plugged in**

    ```sh
    pepit list
    ```

2.  **Test them on the bench**: each input lights up when you operate it, each output can be driven.

    ```sh
    pepit-cartes
    ```

3.  **Start the cockpit**, then X-Plane with one click from the Simulator page:

    ```sh
    pepit-simulateur config/avions/bae146-jf
    ```

</div>

## Two ways to use it { #deux-facons-de-sen-servir }

**Ready to use.** You have the same hardware and the same aircraft as an existing aircraft profile: plug in, install, start. The [BAe 146](avions/bae146.md) and [Boeing 737-800](avions/b737.md) profiles already connect the MCP, the CDU, the radio, the transponder, the gauges and the throttles.

**A method for your cockpit.** Your hardware or your aircraft is different: the [first steps](demarrage/premiers-pas.md) show the path of one part, from the test bench all the way to X-Plane, and every existing profile serves as a model.

!!! note "Project status"
    Pepit runs a real cockpit, but it is still a personal project. What comes next (Pepit on a mini-PC or a Raspberry Pi with X-Plane on another PC, ease of use, version 1.0): see the [roadmap](https://github.com/pierrezNet/pepit/blob/main/ROADMAP.md). The protocols were worked out on real hardware or provided by the manufacturers. Pepit is not affiliated with OpenCockpits, EFDE or Laminar Research.
