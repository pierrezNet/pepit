"""Boîtier à modes décrit mode par mode, encodeur par encodeur (à la manière d'une Octavi) :
un raccourci d'écriture, traduit à la lecture du profil en commandes ordinaires (la forme
détaillée : un `type: modes`, des encodeurs et des poussoirs avec `mode:`, un `lcd_text`).

    boitier:
      type: boitier
      encodeurs:                      # chaque encodeur : ses deux contacts, puis son poussoir
        enc1: [2, 3, 4]
        enc2: [5, 6, 7]
        enc3: [8, 9, 10]
      modes:                          # le premier est le mode au démarrage
        radio:
          enc2: {turn: radio.com1.mhz, push: {mode: pilote}}
          enc3: {turn: radio.com1.khz, push: radio.com1.echange}
        pilote:
          enc1: {turn: pa.vitesse.molette}
          enc2: {turn: pa.cap.molette}
          enc3: {turn: pa.altitude.molette, push: {mode: radio}}
      ecran:                          # facultatif : les lignes de l'écran, par mode
        radio: ["COM1  Act  Stby", "{act:7.3f}↔{stby:7.3f}"]
        pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]
      valeurs: {act: radio.com1.active, stby: radio.com1.attente,
                vit: pa.vitesse, cap: pa.cap, alt: pa.altitude}
      leds: {radio: A1, pilote: A2}   # facultatif : une LED par mode
      transitions: 4                  # changements par cran (4 : module KY-040, d'office)

Pas de vocabulaire propre : `turn`, `push` et `valeurs` prennent les noms du dictionnaire
des fonctions (config/dictionnaire/xplane.yaml : molettes, radios…), ou des commandes et
datarefs d'X-Plane en toutes lettres. L'accélération et l'échelle viennent du dictionnaire.
« push: {mode: pilote} » change de mode ; « push: suivant », passe au mode suivant.
"""

class BoitierError(ValueError):
    pass


def _tourner(ou, valeur, accel):
    """« turn » → paramètres d'un encodeur à commandes."""
    if isinstance(valeur, str):                          # une molette du dictionnaire
        spec = {"fonction": valeur}
    elif isinstance(valeur, (list, tuple)) and len(valeur) == 2 and all(
            isinstance(c, str) for c in valeur):         # deux commandes en toutes lettres
        spec = {"command_up": valeur[0], "command_down": valeur[1]}
    else:
        raise BoitierError(f"{ou}.turn : une molette du dictionnaire (radio.com1.mhz,"
                           " pa.cap.molette…) ou deux commandes [sens horaire, sens inverse]")
    if accel is not None:
        spec["accel"] = bool(accel)
    return spec


def _appuyer(ou, valeur):
    if isinstance(valeur, str):
        return valeur
    if isinstance(valeur, (list, tuple)) and valeur and all(isinstance(c, str) for c in valeur):
        return list(valeur)
    raise BoitierError(f"{ou}.push : une commande (du dictionnaire ou d'X-Plane), une liste"
                       " de commandes, {mode: …} ou « suivant »")


def developper(nom, spec):
    """Le boîtier `nom` → {nom de commande: paramètres} des commandes ordinaires."""
    spec = dict(spec)
    encodeurs = spec.get("encodeurs") or {}
    modes = spec.get("modes") or {}
    if not isinstance(encodeurs, dict) or not encodeurs:
        raise BoitierError(f"{nom}.encodeurs : chaque encodeur et ses entrées (enc1: [2, 3, 4])")
    if not isinstance(modes, dict) or not modes:
        raise BoitierError(f"{nom}.modes : au moins un mode"
                           " (radio: {{enc2: {{turn: radio.com1.mhz}}}})")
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
                out[f"{enc}_{mode}"] = {"type": "encoder", "mode": mode,
                                        "inputs": contacts[:2], "transitions": transitions,
                                        **_tourner(ou, actions["turn"], actions.get("accel"))}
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
        if isinstance(lignes, dict) and len(noms_modes) == 1:   # un seul mode : ses lignes
            lignes = lignes.get(noms_modes[0]) or []
        valeurs = dict(spec.get("valeurs") or {})
        controles["ecran"] = {"type": "lcd_text", "lignes": lignes, "valeurs": valeurs}
        if spec.get("echelles"):
            controles["ecran"]["echelles"] = dict(spec["echelles"])
    return controles
