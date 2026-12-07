"""Boîtier à modes décrit mode par mode, encodeur par encodeur (à la manière d'une Octavi).

    boitier:
      type: boitier
      encodeurs:                      # chaque encodeur : ses deux contacts, puis son poussoir
        enc1: [2, 3, 4]
        enc2: [5, 6, 7]
        enc3: [8, 9, 10]
      modes:                          # le premier est le mode au démarrage
        radio:
          enc2: {turn: com1_mhz, push: {mode: pilote}}
          enc3: {turn: com1_khz, push: com1_swap}
        pilote:
          enc1: {turn: ap_speed}
          enc2: {turn: ap_heading}
          enc3: {turn: ap_altitude, push: {mode: radio}}
      ecran:                          # facultatif : les lignes de l'écran, par mode
        radio: ["COM1  Act  Stby", "{com1:7.3f}↔{com1_stby:7.3f}"]
        pilote: ["VIT  CAP   ALT", "{ap_speed:3.0f}  {ap_heading:03.0f} {ap_altitude:5.0f}"]
      leds: {radio: A1, pilote: A2}   # facultatif : une LED par mode
      transitions: 4                  # changements par cran (4 : module KY-040, d'office)

Tourner vite accélère (×3, puis ×10) le cap, l'altitude, la vitesse, la course et le
calage ; pas les fréquences, où chaque cran compte. « accel: false » (ou true) à côté de
« turn » change cela pour un encodeur.

À la lecture du profil, Pepit le traduit en commandes ordinaires : une commande « modes »
(logic/modes.py), un encodeur et un poussoir par mode qui les utilise (`mode: …`), un écran
aux lignes par mode. « push: {mode: pilote} » change de mode ; « push: suivant », passe
au mode suivant.

`turn` : un nom du vocabulaire ci-dessous (ACTIONS), ou deux commandes X-Plane
[sens horaire, sens inverse]. `push` : un nom du vocabulaire (POUSSOIRS), une commande
X-Plane, une liste de commandes, ou {mode: …}. Dans les lignes de l'écran, les noms entre
accolades viennent de VALEURS (ou de `valeurs:` pour d'autres).
"""

# tourner : (commande sens horaire, commande sens inverse)
ACTIONS = {
    "com1_mhz": ("sim/radios/stby_com1_coarse_up_833", "sim/radios/stby_com1_coarse_down_833"),
    "com1_khz": ("sim/radios/stby_com1_fine_up_833", "sim/radios/stby_com1_fine_down_833"),
    "com2_mhz": ("sim/radios/stby_com2_coarse_up_833", "sim/radios/stby_com2_coarse_down_833"),
    "com2_khz": ("sim/radios/stby_com2_fine_up_833", "sim/radios/stby_com2_fine_down_833"),
    "nav1_mhz": ("sim/radios/stby_nav1_coarse_up", "sim/radios/stby_nav1_coarse_down"),
    "nav1_khz": ("sim/radios/stby_nav1_fine_up", "sim/radios/stby_nav1_fine_down"),
    "nav1_obs": ("sim/radios/obs1_up", "sim/radios/obs1_down"),
    "ap_speed": ("sim/autopilot/airspeed_up", "sim/autopilot/airspeed_down"),
    "ap_heading": ("sim/autopilot/heading_up", "sim/autopilot/heading_down"),
    "ap_altitude": ("sim/autopilot/altitude_up", "sim/autopilot/altitude_down"),
    "ap_vs": ("sim/autopilot/vertical_speed_up", "sim/autopilot/vertical_speed_down"),
    "baro": ("sim/instruments/barometer_up", "sim/instruments/barometer_down"),
}
# tourner vite multiplie les crans (×3, puis ×10) pour ces réglages-là ; pas pour les
# fréquences, où chaque cran doit compter (« accel: true / false » pour changer)
ACCELERES = {"nav1_obs", "ap_speed", "ap_heading", "ap_altitude", "ap_vs", "baro"}
# appuyer : une commande (ou une liste)
POUSSOIRS = {
    "com1_swap": "sim/radios/com1_standy_flip",
    "com2_swap": "sim/radios/com2_standy_flip",
    "nav1_swap": "sim/radios/nav1_standy_flip",
    "ap_toggle": "sim/autopilot/servos_toggle",
    "ap_heading_sync": "sim/autopilot/heading_sync",
    "baro_std": "sim/instruments/barometer_2992",
}
# écran : nom → (dataref, échelle)
VALEURS = {
    "com1": ("sim/cockpit2/radios/actuators/com1_frequency_hz_833", 0.001),
    "com1_stby": ("sim/cockpit2/radios/actuators/com1_standby_frequency_hz_833", 0.001),
    "com2": ("sim/cockpit2/radios/actuators/com2_frequency_hz_833", 0.001),
    "com2_stby": ("sim/cockpit2/radios/actuators/com2_standby_frequency_hz_833", 0.001),
    "nav1": ("sim/cockpit2/radios/actuators/nav1_frequency_hz", 0.01),
    "nav1_stby": ("sim/cockpit2/radios/actuators/nav1_standby_frequency_hz", 0.01),
    "nav1_obs": ("sim/cockpit2/radios/actuators/nav1_obs_deg_mag_pilot", 1.0),
    "ap_speed": ("sim/cockpit2/autopilot/airspeed_dial_kts_mach", 1.0),
    "ap_heading": ("sim/cockpit2/autopilot/heading_dial_deg_mag_pilot", 1.0),
    "ap_altitude": ("sim/cockpit2/autopilot/altitude_dial_ft", 1.0),
    "ap_vs": ("sim/cockpit2/autopilot/vvi_dial_fpm", 1.0),
    "baro": ("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot", 1.0),
}


class BoitierError(ValueError):
    pass


def _tourner(nom, valeur):
    if isinstance(valeur, str) and valeur in ACTIONS:
        return ACTIONS[valeur]
    if isinstance(valeur, (list, tuple)) and len(valeur) == 2 and all(
            isinstance(c, str) for c in valeur):
        return tuple(valeur)
    raise BoitierError(f"{nom}.turn : {valeur!r} inconnu ; un nom ({', '.join(ACTIONS)}) ou"
                       " deux commandes X-Plane [sens horaire, sens inverse]")


def _appuyer(nom, valeur):
    if isinstance(valeur, str):
        if valeur in POUSSOIRS:
            return POUSSOIRS[valeur]
        if "/" in valeur or "." in valeur:          # commande X-Plane, fonction du dictionnaire
            return valeur
    if isinstance(valeur, (list, tuple)) and valeur and all(isinstance(c, str) for c in valeur):
        return [POUSSOIRS.get(c, c) for c in valeur]
    raise BoitierError(f"{nom}.push : {valeur!r} inconnu ; un nom ({', '.join(POUSSOIRS)}),"
                       " une commande X-Plane, ou {mode: …}")


def developper(nom, spec):
    """Le boîtier `nom` → {nom de commande: paramètres} des commandes ordinaires."""
    spec = dict(spec)
    encodeurs = spec.get("encodeurs") or {}
    modes = spec.get("modes") or {}
    if not isinstance(encodeurs, dict) or not encodeurs:
        raise BoitierError(f"{nom}.encodeurs : chaque encodeur et ses entrées (enc1: [2, 3, 4])")
    if not isinstance(modes, dict) or not modes:
        raise BoitierError(f"{nom}.modes : au moins un mode (radio: {{enc2: {{turn: com1_mhz}}}})")
    entrees = {}
    for enc, e in encodeurs.items():
        if not isinstance(e, (list, tuple)) or len(e) not in (2, 3):
            raise BoitierError(f"{nom}.encodeurs.{enc} : deux contacts, puis le poussoir"
                               " s'il y en a un ([2, 3, 4])")
        entrees[str(enc)] = [int(x) for x in e]
    noms_modes = [str(m) for m in modes]
    transitions = int(spec.get("transitions", 4))
    out, changer = {}, {m: {} for m in noms_modes}
    for mode, encs in modes.items():
        mode = str(mode)
        for enc, actions in (encs or {}).items():
            enc = str(enc)
            ou = f"{nom}.modes.{mode}.{enc}"
            if enc not in entrees:
                raise BoitierError(f"{ou} : encodeur inconnu (encodeurs : {', '.join(entrees)})")
            if not isinstance(actions, dict) or set(actions) - {"turn", "push", "accel"}:
                raise BoitierError(f"{ou} : « turn » (tourner) et/ou « push » (appuyer),"
                                   " et « accel » (accélération)")
            contacts = entrees[enc]
            if "turn" in actions:
                plus, moins = _tourner(ou, actions["turn"])
                accel = actions.get("accel", actions["turn"] in ACCELERES
                                    if isinstance(actions["turn"], str) else False)
                out[f"{enc}_{mode}"] = {"type": "encoder", "mode": mode, "inputs": contacts[:2],
                                        "transitions": transitions, "accel": bool(accel),
                                        "command_up": plus, "command_down": moins}
            if "push" in actions:
                if len(contacts) < 3:
                    raise BoitierError(f"{ou}.push : l'encodeur {enc} n'a pas de poussoir")
                p = actions["push"]
                if isinstance(p, dict) or p == "suivant":
                    cible = p.get("mode") if isinstance(p, dict) else "suivant"
                    if cible != "suivant" and str(cible) not in noms_modes:
                        raise BoitierError(f"{ou}.push : mode inconnu {cible!r} (modes :"
                                           f" {', '.join(noms_modes)}, ou « suivant »)")
                    changer[mode][contacts[2]] = str(cible)
                else:
                    out[f"{enc}_appui_{mode}"] = {"type": "commands", "mode": mode,
                                                  "inputs": {contacts[2]: _appuyer(ou, p)}}
    controles = {}
    if len(noms_modes) > 1:
        if not any(changer.values()):
            raise BoitierError(f"{nom} : aucun « push: {{mode: …}} » pour changer de mode")
        controles["mode"] = {"type": "modes", "modes": noms_modes,
                             "changer": {m: t for m, t in changer.items() if t}}
        if spec.get("leds"):
            controles["mode"]["leds"] = dict(spec["leds"])
    elif any(changer.values()):
        raise BoitierError(f"{nom} : un seul mode, rien à changer")
    else:                                        # un seul mode : pas de commande « modes »
        for c in out.values():
            c.pop("mode", None)
    controles.update(out)
    if spec.get("ecran"):
        lignes = spec["ecran"]
        valeurs = dict(spec.get("valeurs") or {})
        echelles = dict(spec.get("echelles") or {})
        import string
        toutes = lignes.values() if isinstance(lignes, dict) else [lignes]
        for ls in toutes:
            for l in ls or []:
                for _t, champ, _f, _c in string.Formatter().parse(str(l)):
                    if champ and champ not in valeurs and champ in VALEURS:
                        valeurs[champ], echelle = VALEURS[champ]
                        if echelle != 1.0:
                            echelles.setdefault(champ, echelle)
        controles["ecran"] = {"type": "lcd_text", "lignes": lignes, "valeurs": valeurs}
        if echelles:
            controles["ecran"]["echelles"] = echelles
    return controles
