"""Captures d'écran de Pepit, hors écran et sans matériel : pour la doc, le forum, ou
vérifier une modification de l'interface d'un coup d'œil.

    .venv/bin/python -m tests.captures                     # tout, dans reports/captures/
    .venv/bin/python -m tests.captures --quoi assistant --langues en --themes clair
    .venv/bin/python -m tests.captures --reduire           # PNG 256 couleurs (Pillow)
    .venv/bin/python -m tests.captures --doc               # les images de la doc

Ce qui est capturé :
- fenetre : les quatre pages dans la coque (profil bae146-jf), assistant replié puis
  ouvert, avec des exemples dans le volet ;
- assistant : les trois étapes de l'assistant d'assignation (faux X-Plane, fausse carte,
  profil jetable) ;
- --doc : les images de docs/assets/images/ (DOC), en français, thème sombre, réduites,
  écrites à leur place (ou dans --sortie) : la fenêtre, les mires du radar et du CDU, les
  pages Cartes, Périphériques et Profil, l'assistant d'assignation pas à pas (un interrupteur sur
  l'entrée 3, la pompe à carburant cliquée dans le cockpit 3D) et ses assignations, le volet
  de l'assistant (une vraie réponse, rejouée sans rien envoyer) et sa fenêtre de réglage.

Rien n'est lu ni écrit chez l'utilisateur : réglages Qt dans un dossier jetable, aucun
port série ni serveur ouvert (tests/test_largeurs.sans_materiel), profils copiés. Les
images vont dans un dossier à part (reports/ est ignoré par git) : on recopie à la main
celles qu'on veut dans docs/assets/images/.
"""

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

INSTRUMENT = "planche"         # l'instrument montré par la page Simulateur (bae146-jf)
RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "reports" / "captures"
SORTIE_DOC = RACINE / "docs" / "assets" / "images"
DOC = ("fenetre", "simulateur-radar-essai", "simulateur-cdu-essai", "cartes", "peripheriques",
       "profil", "assistant-1-actionner", "assistant-2-clic-cockpit", "assistant-3-enregistrer",
       "assistant-assignations", "volet-question", "volet-proposition", "volet-reglages")
LANGUES = ("fr", "en")
THEMES = ("sombre", "clair")
QUOI = ("fenetre", "assistant")

# ce que l'on demande à l'assistant d'exemple, page par page (le volet ouvert)
QUESTIONS = {
    "fr": {"simulateur": "Le OFF de la manette gauche arrive trop tôt",
           "cartes": "À quoi sert l'entrée 13 ?",
           "peripheriques": "Que faire de ce périphérique ?",
           "profil": "Ajoute les phares sur l'entrée 13"},
    "en": {"simulateur": "The left lever's OFF comes too early",
           "cartes": "What is input 13 for?",
           "peripheriques": "What should I do with this device?",
           "profil": "Add the landing lights on input 13"}}

RECHERCHE, CIBLE = "beacon", "sim/lights/beacon_lights_toggle"   # l'étape Choisir
COMMANDES = [{"name": n, "description": d} for n, d in (
    ("sim/lights/beacon_lights_toggle", "Beacon lights toggle."),
    ("sim/lights/strobe_lights_toggle", "Strobe lights toggle."),
    ("sim/lights/landing_lights_on", "Landing lights on."),
    ("sim/lights/landing_lights_off", "Landing lights off."),
    ("sim/lights/landing_lights_toggle", "Landing lights toggle."))]
COMMANDES_DOC = COMMANDES + [{"name": n, "description": d} for n, d in (
    ("sim/fuel/fuel_pumps_on", "Fuel pumps on."),
    ("sim/fuel/fuel_pumps_off", "Fuel pumps off."),
    ("sim/fuel/fuel_pump_1_on", "Fuel pump #1 on."),
    ("sim/fuel/fuel_pump_1_off", "Fuel pump #1 off."))]
CLIQUEES = ["sim/fuel/fuel_pumps_off", "sim/fuel/fuel_pumps_on"]   # la dernière en tête

# un fichier du profil écrit à la main, à côté de ce qu'écrit l'assistant
ECLAIRAGE = """\
instruments:
  eclairage:
    libelle: Éclairage
    carte: io32
    commandes:
      phares:
        type: interrupteur
        entree: 12
        commande_on: sim/lights/landing_lights_on
        commande_off: sim/lights/landing_lights_off
      anticollision:
        type: poussoir
        entrees:
          13: sim/lights/beacon_lights_toggle
"""


# le volet : une question posée le 2026-12-30, sa réponse et son prix, tels quels
QUESTION = "À quoi sert l'entrée 30 de mon MCP"
REPONSE = """\
Sur ton `bae146-jf`, l'entrée 30 du MCP est l'interrupteur **A/T ARM** (`at_arm`, dans \
`mcp.yaml`) :

- **levé** : engage le pilote automatique (`pa.engage`) ;
- **baissé** : le déconnecte (`pa.deconnexion`).

La LED `A/T ARM` s'allume quand le PA est engagé."""
PHARES = """\
      phares_atterrissage:
        type: poussoir
        entrees:
          3: sim/lights/landing_lights_toggle
"""


REDUIRE = """
import sys
from PIL import Image
for chemin in sys.argv[1:]:
    with Image.open(chemin) as img:
        petite = img.convert("RGB").quantize(256)
    petite.save(chemin, optimize=True)
"""


def reduire_couleurs(chemins):
    """PNG en 256 couleurs (Pillow), comme ceux de la doc : dans ce Python s'il a Pillow,
    sinon dans le python3 du système. Faux si aucun des deux ne l'a."""
    chemins = [str(c) for c in chemins]
    if not chemins:
        return True
    python = sys.executable
    if importlib.util.find_spec("PIL") is None:
        python = shutil.which("python3")
        if python is None:
            return False
    return subprocess.run([python, "-I", "-c", REDUIRE, *chemins]).returncode == 0


class Capteur:
    """Enregistre les images du widget demandé, et la liste de ce qui est écrit."""

    def __init__(self, sortie):
        self.sortie, self.faites = Path(sortie), []
        self.sortie.mkdir(parents=True, exist_ok=True)

    def __call__(self, widget, nom):
        chemin = self.sortie / f"{nom}.png"
        if not widget.grab().save(str(chemin)):
            raise OSError(f"impossible d'écrire {chemin}")
        self.faites.append(chemin)
        return chemin


def _sans_bruit(genre, _contexte, message):
    """Les avertissements de la plateforme hors écran (« propagateSizeHints ») : sans
    intérêt ici ; le reste passe."""
    if "propagateSizeHints" not in message:
        sys.stderr.write(message + "\n")


def _pointeur_ailleurs(fenetre):
    """Hors écran, le pointeur est en (0, 0) : sur le premier bouton du rail, survolé sur
    chaque image. Avant d'afficher la fenêtre (après, aucun événement de sortie ne
    vient), on le pose hors de la fenêtre."""
    from PySide6.QtGui import QCursor
    g = fenetre.frameGeometry()
    QCursor.setPos(g.right() + 10, g.bottom() + 10)


def _vider(app):
    from PySide6.QtCore import QEvent
    app.processEvents()
    app.sendPostedEvents(None, QEvent.DeferredDelete)


def fenetre(app, capter, prefixe, dossier):
    """Les quatre pages, assistant replié puis ouvert (avec la réponse d'exemple)."""
    from pepit import langues
    from pepit.logic import assistant
    from tests import test_largeurs

    win, coque, pages = test_largeurs.fenetre(dossier)
    exemples = assistant.Factice(os.path.join(dossier, "exemples"))
    os.makedirs(exemples.dossier, exist_ok=True)
    pages["simulateur"].surligner(INSTRUMENT)
    _pointeur_ailleurs(win)
    win.show()
    app.processEvents()
    if app.focusWidget() is not None:           # le premier bouton du rail, sinon
        app.focusWidget().clearFocus()
    try:
        for ouvert in (False, True):
            coque.ouvrir_assistant(ouvert)
            for nom, page in pages.items():
                coque.pages.setCurrentWidget(page)
                coque.rail.cocher(nom)
                if ouvert:
                    coque.panneau.brancher(exemples, lambda nom=nom: assistant.Contexte(page=nom))
                    _vider(app)                   # les bulles de la page précédente
                    coque.panneau.question.setText(QUESTIONS[langues.langue()][nom])
                    coque.panneau.envoyer.click()
                app.processEvents()
                capter(win, f"{prefixe}-{nom}-{'assistant' if ouvert else 'replie'}")
    finally:
        for p in pages.values():
            p.close()
        win.close()
        win.deleteLater()
        _vider(app)


def assistant_assignation(app, capter, prefixe, dossier):
    """Les étapes Actionner (en attente, puis poussoir reconnu), Choisir (la commande du
    phare anticollision, la suggestion d'exemple dans le volet) et Vérifier."""
    import yaml
    from unittest import mock
    from pepit.gui.assistant import AssignDialog
    from pepit.logic.assistant import Factice
    from tests.test_assistant_fenetre import Contexte, FausseVue, attendre

    profil = os.path.join(dossier, "c172-perso")
    os.makedirs(profil, exist_ok=True)
    with open(os.path.join(profil, "sim.yaml"), "w") as f:
        yaml.safe_dump({"sim": {"type": "xplane", "adresse": "127.0.0.1", "port": 49000}}, f)
    with open(os.path.join(profil, "materiel.yaml"), "w") as f:
        yaml.safe_dump({"cartes": {"io32": {"produit": "USB32I04AD"}}}, f)
    exemples = Factice(os.path.join(dossier, "exemples-assignation"))
    os.makedirs(exemples.dossier, exist_ok=True)
    ctx = Contexte(profil)
    ctx.fournisseur = lambda: exemples
    vue = FausseVue()
    with mock.patch("pepit.sim.xplane_catalog.lister", return_value=(COMMANDES, [])):
        d = AssignDialog(vue, ctx)
        try:
            d.volet.ouvrir(False)
            _pointeur_ailleurs(d)
            d.show()
            attendre(lambda: d.catalogue is not None)
            app.processEvents()
            capter(d, f"{prefixe}-1-actionner")
            vue.input_seen.emit(6, 1, 1.0)
            vue.input_seen.emit(6, 0, 1.2)
            app.processEvents()
            capter(d, f"{prefixe}-1-reconnu")
            d.suivant.click()
            d.volet.ouvrir(True)
            app.processEvents()
            # la suggestion d'exemple reste dans le volet ; on cherche comme un utilisateur
            d.recherche.setText(RECHERCHE)
            d._chercher()
            attendre(lambda: d.resultats.count() > 0)
            noms = [d.resultats.item(i).text() for i in range(d.resultats.count())]
            d.resultats.setCurrentRow(next((i for i, t in enumerate(noms) if CIBLE in t), 0))
            app.processEvents()
            capter(d, f"{prefixe}-2-choisir")
            d.volet.ouvrir(False)
            d.suivant.click()
            app.processEvents()
            capter(d, f"{prefixe}-3-verifier")
        finally:
            d.close()
            d.deleteLater()
            _vider(app)


def _horloge(app, page, pas=15):
    """La page Simulateur, horloge arrêtée (tests/test_largeurs.fenetre) : quelques pas
    pour que les mires partent et que les aperçus les rejouent (rien ne sort : voir
    sans_materiel)."""
    import time
    for _ in range(pas):
        page.tick.timeout.emit()
        time.sleep(0.03)
        app.processEvents()


def _mire(page, instrument, oui):
    from PySide6.QtWidgets import QCheckBox
    for case in page.pages[instrument].findChildren(QCheckBox, "essai"):
        case.setChecked(oui)


def _profil_c172(dossier):
    """Un profil « c172 » jetable : l'avion C172, une carte io32, un fichier écrit à la main."""
    import yaml
    profil = os.path.join(dossier, "c172")
    os.makedirs(profil, exist_ok=True)
    with open(os.path.join(profil, "sim.yaml"), "w") as f:
        yaml.safe_dump({"sim": {"type": "xplane", "avion": "C172", "adresse": "127.0.0.1",
                                "port": 49000}}, f)
    with open(os.path.join(profil, "materiel.yaml"), "w") as f:
        yaml.safe_dump({"cartes": {"io32": {"produit": "USB32I04AD"}}}, f)
    with open(os.path.join(profil, "eclairage.yaml"), "w", encoding="utf-8") as f:
        f.write(ECLAIRAGE)
    return profil


def documentation(app, capter, dossier):
    """Les images de la doc (DOC), sous leur nom ; assistant replié, comme au départ."""
    from unittest import mock
    from pepit.gui.assignations_dialog import AssignationsDialog
    from pepit.gui.assistant import AssignDialog
    from pepit.sim.xplane_web import XPlaneCommandes
    from tests import test_largeurs
    from tests.test_assistant_fenetre import Contexte, FausseVue, attendre

    win, coque, pages = test_largeurs.fenetre(dossier)
    sim = pages["simulateur"]
    coque.ouvrir_assistant(False)
    _pointeur_ailleurs(win)
    win.show()
    app.processEvents()
    if app.focusWidget() is not None:
        app.focusWidget().clearFocus()
    try:
        for instrument, nom in ((INSTRUMENT, "fenetre"), ("radar", "simulateur-radar-essai"),
                                ("cdu", "simulateur-cdu-essai")):
            sim.surligner(instrument)
            if instrument != INSTRUMENT:
                _mire(sim, instrument, True)
            _horloge(app, sim)
            capter(win, nom)
            if instrument != INSTRUMENT:
                _mire(sim, instrument, False)
        for nom in ("cartes", "peripheriques"):
            coque.pages.setCurrentWidget(pages[nom])
            coque.rail.cocher(nom)
            app.processEvents()
            capter(win, nom)
        profil = pages["profil"]                 # une faute de frappe, jamais enregistrée
        coque.pages.setCurrentWidget(profil)
        coque.rail.cocher("profil")
        profil.montrer(os.path.join(test_largeurs.PROFIL, "transpondeur.yaml"))
        doc = profil.champ.document()
        c = doc.find("fonction: transpondeur.code")
        c.insertText("fonctoin: transpondeur.code")
        c.clearSelection()
        profil.champ.setTextCursor(c)
        profil.verifier()
        app.processEvents()
        capter(win, "profil")
    finally:
        for p in pages.values():
            p.close()
        win.close()
        win.deleteLater()
        _vider(app)

    class Vue(FausseVue):                    # ce que la liste des assignations demande
        def nom_entree(self, i):
            return str(i)

        def surligner(self, *_a):
            pass

    ctx, vue = Contexte(_profil_c172(dossier)), Vue()
    vue.state = [1] * len(vue.state)        # la Master Card : 1 au repos, 0 actionnée
    ctx.fournisseur = lambda: None
    with mock.patch("pepit.sim.xplane_catalog.lister", return_value=(COMMANDES_DOC, [])):
        d = AssignDialog(vue, ctx)
        try:
            d.volet.ouvrir(False)
            _pointeur_ailleurs(d)
            d.show()
            attendre(lambda: d.catalogue is not None)
            vue.input_seen.emit(3, 0, 1.0)               # basculé, il reste : interrupteur
            app.processEvents()
            capter(d, "assistant-1-actionner")
            d.suivant.click()
            app.processEvents()
            # le clic dans le cockpit 3D : ce que l'abonnement aux commandes aurait reçu
            if d._cmd_suivi is None:
                d._cmd_suivi = XPlaneCommandes()
            d._cmd_suivi.connected = True
            d.reperage.fin_calage_cmd = 0                # calage passé : ce sont des clics
            d._cmd_suivi._actives = list(CLIQUEES)
            d._cmd_poll()
            app.processEvents()
            capter(d, "assistant-2-clic-cockpit")
            d.suivant.click()
            app.processEvents()
            capter(d, "assistant-3-enregistrer")
            d._enregistrer()
        finally:
            d.close()
            d.deleteLater()
            _vider(app)
    liste = AssignationsDialog(vue, ctx)
    try:
        _pointeur_ailleurs(liste)
        liste.show()
        app.processEvents()
        capter(liste, "assistant-assignations")
    finally:
        liste.close()
        liste.deleteLater()
        _vider(app)


def _volet(app, capter, dossier):
    """Le volet de l'assistant : la question et sa réponse dans la fenêtre, une proposition,
    la fenêtre de réglage. Le fournisseur rejoue des textes : ni clé, ni réseau."""
    from PySide6.QtCore import QSettings
    from pepit.app.ia import Ia
    from pepit.gui.coque import PanneauAssistant
    from pepit.gui.ia_dialog import IaDialog
    from pepit.logic import assistant, claude
    from tests import test_largeurs

    class Rejoue(assistant.Fournisseur):
        DIFFERE = True
        nom = claude.MODELES["claude-sonnet-5-6"][0]
        accueil = claude.Claude.accueil

        def __init__(self, *dits):
            self.dits = dits

        def demander(self, _question, _contexte, dire):
            for quoi, valeur in self.dits:
                dire(quoi, valeur)

        def arreter(self):
            pass

    def poser(panneau, question, *dits):
        panneau.brancher(Rejoue(*dits))
        panneau.question.setText(question)
        panneau.envoyer.click()
        for _ in range(4):                       # le fil descend jusqu'au dernier message
            _vider(app)

    win, coque, pages = test_largeurs.fenetre(dossier)
    try:
        pages["simulateur"].surligner("mcp")
        coque.ouvrir_assistant(True)
        _pointeur_ailleurs(win)
        win.show()
        poser(coque.panneau, QUESTION, (assistant.TEXTE, REPONSE), (assistant.COUT, 0.02),
              (assistant.FIN, ""))
        if app.focusWidget() is not None:
            app.focusWidget().clearFocus()
        app.processEvents()
        capter(win, "volet-question")
    finally:
        for p in pages.values():
            p.close()
        win.close()
        win.deleteLater()
        _vider(app)

    panneau = PanneauAssistant()
    dialogue = IaDialog(Ia(QSettings("pepit", "app")))
    try:
        panneau.resize(380, 520)
        panneau.show()
        poser(panneau, "Le bouton 3 de l'io32 doit allumer les phares d'atterrissage",
              (assistant.TEXTE, "L'entrée 3 est libre. Un appui allume les phares, le suivant"
                                " les éteint :"),
              (assistant.PROPOSITION, assistant.Proposition(
                  os.path.join(dossier, "eclairage.yaml"), ECLAIRAGE, ECLAIRAGE + PHARES,
                  "c172/eclairage.yaml")),
              (assistant.ETAT, "Attend votre décision."))
        panneau.bouton_replier.clearFocus()
        app.processEvents()
        capter(panneau, "volet-proposition")
        dialogue.show()
        app.processEvents()
        capter(dialogue, "volet-reglages")
    finally:
        for w in (panneau, dialogue):
            w.close()
            w.deleteLater()
        _vider(app)


ETAPES = {"fenetre": fenetre, "assistant": assistant_assignation}


def capturer(sortie=SORTIE, langues=LANGUES, themes=THEMES, quoi=QUOI, reduire=False,
             doc=False):
    """Fait les captures demandées ; rend la liste des fichiers écrits. `doc` : les images
    de la doc (DOC), en français et en sombre, au lieu de `langues`, `themes` et `quoi`."""
    from PySide6.QtCore import QSettings, qInstallMessageHandler
    from PySide6.QtWidgets import QApplication
    from pepit import langues as lg
    from pepit.gui import theme

    app = QApplication.instance() or QApplication([])
    avant = qInstallMessageHandler(_sans_bruit)
    capter = Capteur(sortie)
    jetable = tempfile.mkdtemp(prefix="pepit-captures-")
    langue_avant = lg.langue()
    try:
        from tests.test_largeurs import sans_materiel
        with sans_materiel():
            if doc:
                lg.choisir("fr")
                theme.appliquer(app, "sombre")
                QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope,
                                  os.path.join(jetable, "reglages"))
                documentation(app, capter, jetable)
                _volet(app, capter, jetable)
                langues = ()
            for langue in langues:
                lg.choisir(langue)                # avant les fenêtres : tr() à la construction
                for nom_theme in themes:
                    theme.appliquer(app, nom_theme)
                    for q in quoi:
                        dossier = tempfile.mkdtemp(dir=jetable)
                        # réglages neufs à chaque fois : assistant actif, rien de retenu
                        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope,
                                          os.path.join(dossier, "reglages"))
                        ETAPES[q](app, capter, f"{q}-{langue}-{nom_theme}", dossier)
    finally:
        qInstallMessageHandler(avant)
        lg.choisir(langue_avant)
        shutil.rmtree(jetable, ignore_errors=True)
    if reduire and not reduire_couleurs(capter.faites):
        print("Pillow introuvable (ni ici ni dans python3) : images non réduites",
              file=sys.stderr)
    return capter.faites


def _liste(valeurs, permises):
    choix = tuple(v.strip() for v in valeurs.split(",") if v.strip())
    inconnues = [v for v in choix if v not in permises]
    if inconnues:
        raise argparse.ArgumentTypeError(
            f"{', '.join(inconnues)} : à choisir parmi {', '.join(permises)}")
    return choix


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tests.captures",
                                description="Captures d'écran de Pepit, sans matériel.")
    p.add_argument("--sortie", help=f"dossier (défaut : {SORTIE} ; avec --doc, {SORTIE_DOC})")
    p.add_argument("--langues", default=",".join(LANGUES),
                   type=lambda v: _liste(v, LANGUES), help="fr,en")
    p.add_argument("--themes", default=",".join(THEMES),
                   type=lambda v: _liste(v, THEMES), help="sombre,clair")
    p.add_argument("--quoi", default=",".join(QUOI),
                   type=lambda v: _liste(v, QUOI), help="fenetre,assistant")
    p.add_argument("--reduire", action="store_true",
                   help="PNG en 256 couleurs, comme ceux de la doc (Pillow)")
    p.add_argument("--doc", action="store_true",
                   help="les images de la doc, réduites, à leur place dans docs/assets/images/")
    a = p.parse_args(argv)
    sortie = a.sortie or str(SORTIE_DOC if a.doc else SORTIE)
    faites = capturer(sortie, a.langues, a.themes, a.quoi, a.reduire or a.doc, a.doc)
    print(f"{len(faites)} images dans {sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
