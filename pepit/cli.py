"""Ligne de commande : python -m pepit <commande>."""

import argparse
import queue
import sys
import time

from . import langues
from .hw import manager
from .hw.device import Card
from .hw.hidraw import HidDevice
from .langues import tr, trn


def choisir_langue():
    """La langue de Pepit pour la ligne de commande : le réglage de l'interface (lu sans
    l'ouvrir), ou celle du système si PySide6 n'est pas encore installé."""
    try:
        from PySide6.QtCore import QSettings
    except ImportError:
        return langues.choisir()
    return langues.choisir(QSettings("pepit", "app").value(langues.CLE, langues.SYSTEME))


def _pick(args):
    d = manager.find(args.port)
    if d is None:
        sys.exit(tr("Aucune carte connue sur le port {port}. Voir : bin/pepit list --all")
                 .format(port=args.port) if args.port else
                 tr("Aucune carte connue. Voir : bin/pepit list --all"))
    print(tr("Carte : {nom}  ({produit}, port {port}, {chemin})").format(
        nom=d.label, produit=d.info.product, port=d.info.usb_port, chemin=d.info.path))
    return d


def cmd_list(args):
    from .hw import nano
    manager.scan(include_unknown=args.all)          # lance le sondage des Arduino
    nano.sondeur().attendre(nano.ATTENTE_ACCUEIL + 1)
    found = manager.scan(include_unknown=args.all)
    if not found:
        print(tr("Aucune carte de cockpit détectée."))
        return 1
    for d in found:
        i, t = d.info, d.type
        print(tr("{chemin:14} port {port:8} {fabricant} {produit}").format(
            chemin=i.path, port=i.usb_port, fabricant=i.manufacturer, produit=i.product))
        print(f"{'':14} → {d.label}" + (
            tr(" : {entrees} entrées, {sorties} sorties, {axes} axes,"
               " actif à {niveau} (vérifié : {verifie})").format(
                entrees=t.inputs, sorties=t.outputs, axes=t.axes, niveau=t.active_level,
                verifie=t.verified or tr("non")) if d.known else ""))
    return 0


def cmd_listen(args):
    d = _pick(args)
    print(tr("Écoute passive : rien n'est envoyé à la carte (sans init, elle n'envoie souvent"
             " que les axes)."))
    n, t0 = 0, time.monotonic()
    with HidDevice(d.info.path, writable=False) as dev:
        try:
            while (t := time.monotonic() - t0) < args.seconds:
                pkt = dev.read(timeout=0.2)
                if pkt:
                    print(f"{t:8.3f}  RX {pkt.hex(' ')}")
                    n += 1
        except KeyboardInterrupt:
            pass
    print(trn("{n} rapport reçu", "{n} rapports reçus", n).format(n=n))
    return 0


def cmd_watch(args):
    d = _pick(args)
    card = Card(d.info, d.type, debounce=args.debounce / 1000).start()
    print(tr("Anti-rebond {ms:.0f} ms. Ctrl+C pour quitter.").format(ms=args.debounce))
    try:
        while True:
            try:
                ev = card.events.get(timeout=0.5)
            except queue.Empty:
                continue
            if ev.kind == "ready":
                act = [i for i, v in enumerate(ev.value[:d.type.inputs]) if card.is_active(v)]
                print(f"{ev.t:8.3f}  " + tr("état initial, entrées actionnées : {entrees}")
                      .format(entrees=act))
            elif ev.kind == "input":
                etat = tr("ACTIVÉE") if card.is_active(ev.value) else tr("repos")
                print(f"{ev.t:8.3f}  " + tr("entrée {n:2d} -> {etat} ({valeur})").format(
                    n=ev.index, etat=etat, valeur=ev.value))
            elif ev.kind == "axis" and args.axes:
                print(f"{ev.t:8.3f}  " + tr("axe {n} = {valeur}").format(n=ev.index,
                                                                         valeur=ev.value))
            elif ev.kind == "error":
                print(f"{ev.t:8.3f}  " + tr("ERREUR : {erreur} (carte débranchée ?)")
                      .format(erreur=ev.value))
                return 1
    except KeyboardInterrupt:
        pass
    finally:
        card.stop()
    return 0


def cmd_diag(args):
    from .diag import noise
    d = _pick(args)
    print(tr("Ne touchez à rien pendant {s:.0f} s…").format(s=args.seconds))
    flips, state = noise.measure(d, args.seconds)
    print(noise.report(flips, state, d.type.inputs))
    return 0


def cmd_check(args):
    from .diag import input_check
    d = _pick(args)
    card = Card(d.info, d.type, debounce=0.03).start()
    try:
        input_check.run_wizard(card, args.first, args.last or d.type.inputs, timeout=args.timeout)
    except KeyboardInterrupt:
        print("\n" + tr("Interrompu."))
    finally:
        card.stop()
    return 0


def cmd_outputs(args):
    from .diag import output_check
    d = _pick(args)
    card = Card(d.info, d.type).start()
    try:
        output_check.run_wizard(card, args.first, args.last)
    except (KeyboardInterrupt, EOFError):
        print("\n" + tr("Interrompu."))
    finally:
        card.stop()
    return 0


def cmd_send(args):
    """Envoie des trames brutes (essais de rétro-ingénierie)."""
    import time as _t
    from .hw import mastercard
    d = manager.find(args.port)
    if d is None:
        sys.exit(tr("Aucune carte sur le port {port}").format(port=args.port))
    reports = []
    for text in args.reports:
        data = bytes.fromhex(text)
        if len(data) == 2 and args.repeat:
            data = data * 4                      # une seule commande par trame
        if len(data) != 8:
            sys.exit(tr("« {trame} » : il faut 8 octets (ou 2 avec --repeat)").format(trame=text))
        reports.append(data)
    def pause(dev, seconds):
        # Lit les rapports de la carte pendant l'attente : certaines cartes (MCP) ne
        # traitent correctement les écritures que si l'on consomme leurs rapports.
        end = _t.monotonic() + seconds
        n = 0
        while _t.monotonic() < end:
            if dev.read(timeout=max(0.0, min(0.05, end - _t.monotonic()))):
                n += 1
        return n

    with HidDevice(d.info.path) as dev:
        pause(dev, args.settle)
        if args.init:
            dev.write(mastercard.init_packet(1, d.type.axes))
            print("init :", mastercard.init_packet(1, d.type.axes).hex(" "))
            pause(dev, args.gap)
        for r in reports:
            dev.write(r)
            print(tr("envoyé {trame}  → {nom} [{port}]").format(trame=r.hex(" "), nom=d.label,
                                                                 port=d.info.usb_port))
            pause(dev, args.gap)
        n = pause(dev, args.hold)
        print(trn("(carte lue pendant l'envoi ; {n} rapport dans les {s:.1f} s finales)",
                  "(carte lue pendant l'envoi ; {n} rapports dans les {s:.1f} s finales)", n)
              .format(n=n, s=args.hold))
    return 0


def cmd_fonctions(args):
    """Dictionnaire des fonctions : noms logiques à citer dans les profils d'avion."""
    from .logic import config
    from .logic.dictionary import Dictionary, load_base
    if args.avion:
        try:
            dictionary = config.load(args.avion).dictionary
        except config.ConfigError as e:
            print(tr("configuration invalide : {erreur}").format(erreur=e), file=sys.stderr)
            return 1
    else:
        dictionary = Dictionary()
        dictionary.extend(load_base(args.simulateur), f"dictionnaire/{args.simulateur}.yaml")
    if args.verifier:                        # noms seulement : rien n'est lu ni écrit
        from .sim import xplane_catalog
        try:
            commandes, datarefs = xplane_catalog.lister()
        except OSError as e:
            print(tr("X-Plane ne répond pas ({erreur}) : lancez-le, avion chargé").format(erreur=e),
                  file=sys.stderr)
            return 1
        absents = dictionary.absents({c["name"] for c in commandes},
                                     {d["name"] for d in datarefs}, args.filtre or "")
        for name, field, ref in absents:
            print(tr("{nom:<32} {champ:<14} {ref}  — absent d'X-Plane").format(
                nom=name, champ=field, ref=ref))
        print(trn("{n} nom absent sur {total} fonctions (celles d'un avion manquent si cet"
                  " avion n'est pas chargé)",
                  "{n} noms absents sur {total} fonctions (celles d'un avion manquent si cet"
                  " avion n'est pas chargé)", len(absents))
              .format(n=len(absents), total=len(dictionary.functions)))
        return 1 if absents else 0
    lines = dictionary.describe(args.filtre or "")
    print("\n".join(lines) if lines else tr("aucune fonction ne correspond"))
    return 0


def cmd_cadrans(args):
    """Catalogue des cadrans : instruments dessinés à l'écran, à poser sur une planche."""
    from .logic import config
    from .logic.cadrans import CadranError, Catalogue, nom_fichier
    try:
        catalogue = config.load(args.avion).cadrans if args.avion else None
        catalogue = catalogue or Catalogue.fourni()
    except (config.ConfigError, CadranError) as e:
        print(tr("configuration invalide : {erreur}").format(erreur=e), file=sys.stderr)
        return 1
    voulu = (args.filtre or "").casefold()
    noms = [n for n in sorted(catalogue.cadrans) if not voulu or voulu in n.casefold()
            or voulu in str(catalogue.cadrans[n].get("description", "")).casefold()]
    if args.images or args.svg:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from .panel.cadrans import exporter_svg, image
        dossier = args.images or args.svg
        os.makedirs(dossier, exist_ok=True)
        for nom in noms:
            modele = catalogue.modeles[nom]
            if args.images:
                chemin = os.path.join(dossier, nom_fichier(nom) + ".png")
                image(modele, args.echelle).save(chemin)
            else:
                chemin = os.path.join(dossier, nom_fichier(nom) + ".svg")
                exporter_svg(modele, chemin)
            print(chemin)
        return 0
    lignes = catalogue.describe(args.filtre or "")
    print("\n".join(lignes) if lignes else tr("aucun cadran ne correspond"))
    return 0


def cmd_convertir(args):
    """Met des profils au format actuel (logic/conversion.py) ; Pepit le fait déjà en ouvrant."""
    from pathlib import Path
    from .chemins import CONFIG
    from .logic import conversion
    if args.profil:
        config = CONFIG if Path(args.profil).resolve().is_relative_to(CONFIG) else Path(args.profil)
        if not Path(args.profil).exists():
            print(tr("{chemin} : introuvable").format(chemin=args.profil), file=sys.stderr)
            return 1
        faits, echecs = conversion.convertir_profil(args.profil, config)
    else:
        faits, echecs = conversion.convertir_reglages()
    for f in faits:
        print(tr("converti : {fichier}").format(fichier=f))
    for f, raison in echecs:
        print(tr("laissé tel quel : {fichier} ({raison})").format(fichier=f, raison=raison),
              file=sys.stderr)
    if faits:
        print(tr("Les originaux sont gardés dans un dossier « sauvegardes »."))
    elif not echecs:
        print(tr("Tout est déjà au format actuel."))
    return 1 if echecs else 0


def cmd_mcp(args):
    """Le serveur MCP : lancé par une IA, pas à la main."""
    import os
    from .app.instance import SansReponse, demander
    from .chemins import REGLAGES, preparer
    from .logic import conversion, ecoute, outils
    from .serveur_mcp import servir
    from PySide6.QtCore import QSettings

    def au_pepit_ouvert(demande, attente, annule=lambda: False):
        try:
            return demander(demande, attente, annule)
        except SansReponse:
            raise outils.OutilErreur(tr(
                "Pepit est ouvert mais ne répond pas. S'il vient d'être mis à jour, quittez-le"
                " et relancez-le.")) from None

    if sys.stdin.isatty():
        print(tr("Cette commande attend une IA, qui la lance elle-même. Branchement :"
                 " https://pierreznet.github.io/pepit/utilisation/ia/ (Ctrl+C pour quitter)"),
              file=sys.stderr)
    preparer()
    os.chdir(REGLAGES)
    conversion.convertir_reglages()
    return servir(outils.Outils(
        au_pepit_ouvert, ecoute.Direct(), str(QSettings("pepit", "app").value("profil") or ""),
        ecriture=not args.lecture))


def main(argv=None):
    p = argparse.ArgumentParser(prog="pepit", description=tr("Cartes de home cockpit sous Linux"))
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("list", help=tr("détecter et classer les cartes"))
    s.add_argument("--all", action="store_true", help=tr("inclure les périphériques HID inconnus"))
    s.set_defaults(func=cmd_list)

    for name, func, helptext in (
        ("listen", cmd_listen, tr("trames brutes, sans rien envoyer")),
        ("watch", cmd_watch, tr("changements d'entrées filtrés")),
        ("diag", cmd_diag, tr("bilan des entrées instables")),
    ):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--port", help=tr("port USB de la carte (ex. 1-14), voir « list »"))
        s.set_defaults(func=func)
        if name in ("listen", "diag"):
            s.add_argument("-s", "--seconds", type=float, default=10.0)
        if name == "watch":
            s.add_argument("--debounce", type=float, default=50.0, help=tr("en ms (défaut 50)"))
            s.add_argument("--axes", action="store_true", help=tr("afficher aussi les axes"))

    s = sub.add_parser("send", help=tr("envoyer des trames brutes (essais)"))
    s.add_argument("reports", nargs="+", help=tr("trame hexa de 8 octets, ex. \"0b 00 0b 00 0b 00 0b 00\""))
    s.add_argument("--port", required=True, help=tr("port USB de la carte (ex. 1-4.4)"))
    s.add_argument("--repeat", action="store_true", help=tr("2 octets répétés 4 fois"))
    s.add_argument("--init", action="store_true", help=tr("envoyer d'abord l'init Master"))
    s.add_argument("--gap", type=float, default=0.1, help=tr("s entre deux trames (défaut 0.1)"))
    s.add_argument("--settle", type=float, default=0.5, help=tr("s de lecture avant d'envoyer"))
    s.add_argument("--hold", type=float, default=1.5, help=tr("s de lecture après l'envoi"))
    s.set_defaults(func=cmd_send)

    s = sub.add_parser("check", help=tr("assistant : vérifier les entrées borne par borne"))
    s.add_argument("--port")
    s.add_argument("--first", type=int, default=1, help=tr("première borne (défaut 1)"))
    s.add_argument("--last", type=int, help=tr("dernière borne (défaut : nb d'entrées de la carte)"))
    s.add_argument("--timeout", type=float, default=20.0, help=tr("s d'attente par borne"))
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("outputs", help=tr("assistant : vérifier les sorties une par une"))
    s.add_argument("--port")
    s.add_argument("--first", type=int, default=11, help=tr("première sortie SIOC (défaut 11)"))
    s.add_argument("--last", type=int, help=tr("dernière sortie (défaut : selon la carte)"))
    s.set_defaults(func=cmd_outputs)

    s = sub.add_parser("fonctions", help=tr("dictionnaire des fonctions (noms logiques des YAML)"))
    s.add_argument("avion", nargs="?", help=tr("dossier d'avion : base du simulateur + ses fonctions"))
    s.add_argument("--filtre", help=tr("seulement les fonctions dont le nom ou la description contient ce texte"))
    s.add_argument("--simulateur", default="xplane", help=tr("sans dossier d'avion (défaut xplane)"))
    s.add_argument("--verifier", action="store_true",
                   help=tr("comparer les commandes et datarefs à ceux d'X-Plane lancé (noms seulement)"))
    s.set_defaults(func=cmd_fonctions)

    s = sub.add_parser("cadrans", help=tr("catalogue des cadrans (instruments dessinés à l'écran)"))
    s.add_argument("avion", nargs="?", help=tr("dossier d'avion : catalogue fourni + ses cadrans"))
    s.add_argument("--filtre", help=tr("seulement les cadrans dont le nom ou la description contient ce texte"))
    s.add_argument("--images", metavar=tr("DOSSIER"), help=tr("une image PNG par cadran, aux valeurs de la mire"))
    s.add_argument("--svg", metavar=tr("DOSSIER"),
                   help=tr("un SVG par cadran (à la taille réelle, en mm) : point de départ dans Inkscape"))
    s.add_argument("--echelle", type=float, default=8.0, help=tr("pixels par mm des images (défaut 8)"))
    s.set_defaults(func=cmd_cadrans)

    s = sub.add_parser("convertir", help=tr("mettre des profils au format actuel"))
    s.add_argument("profil", nargs="?",
                   help=tr("dossier d'avion ou fichier (défaut : tous vos profils)"))
    s.set_defaults(func=cmd_convertir)

    s = sub.add_parser("mcp", help=tr("serveur MCP : les outils de Pepit pour une IA"))
    s.add_argument("--lecture", action="store_true",
                   help=tr("sans l'outil qui écrit les fichiers de profil"))
    s.set_defaults(func=cmd_mcp)

    args = p.parse_args(argv)
    return args.func(args)
