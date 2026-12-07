"""Sentinelle des lenteurs : quand le fil de l'interface reste bloqué (sablier), noter où.

Un minuteur Qt bat toutes les 100 ms dans le fil de l'interface ; un fil à part vérifie le
battement. S'il manque plus de SEUIL secondes, la pile du fil de l'interface est relevée
(ce qu'il est en train de faire) et notée dans ~/.local/state/pepit/lenteurs.log, avec la
durée du blocage une fois fini. Coût : négligeable. Le rapport de diagnostic reprend les
dernières lenteurs.
"""

import os
import sys
import threading
import time
import traceback
from pathlib import Path

SEUIL = 0.5              # s sans battement : un blocage
DEBUT_FIN = 20.0         # s : au démarrage, les petits blocages aussi sont relevés…
SEUIL_DEBUT = 0.15       # … dès 0,15 s, et résumés en une entrée du journal
FICHIER = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / \
    "pepit" / "lenteurs.log"
TAILLE_MAX = 200_000     # octets : au-delà, le journal repart de sa seconde moitié


class Sentinelle:
    def __init__(self, fichier=FICHIER, seuil=SEUIL):
        self.fichier, self.seuil = Path(fichier), seuil
        self._battement = time.monotonic()
        self._principal = threading.main_thread().ident
        self._stop = threading.Event()
        self._timer = None

    def demarrer(self, parent=None):
        from PySide6.QtCore import QTimer
        self._timer = QTimer(parent, interval=100, timeout=self.battre)
        self._timer.start()
        threading.Thread(target=self._veiller, name="sentinelle", daemon=True).start()
        return self

    def battre(self):
        self._battement = time.monotonic()

    def arreter(self):
        self._stop.set()

    def _veiller(self):
        bloque_depuis, pile = None, None
        debut, premiers, resume_fait = time.monotonic(), [], False
        while not self._stop.wait(0.05):
            maintenant = time.monotonic()
            au_debut = maintenant - debut < DEBUT_FIN
            seuil = min(self.seuil, SEUIL_DEBUT) if au_debut else self.seuil
            retard = maintenant - self._battement
            if retard > seuil and bloque_depuis is None:
                bloque_depuis = self._battement
                cadre = sys._current_frames().get(self._principal)
                pile = "".join(traceback.format_stack(cadre)[-12:]) if cadre else "?\n"
            elif retard <= seuil and bloque_depuis is not None:
                duree = self._battement - bloque_depuis
                if duree > self.seuil:
                    self.noter(duree, pile)
                elif au_debut:
                    premiers.append((duree, pile))
                bloque_depuis, pile = None, None
            if not au_debut and not resume_fait:
                resume_fait = True
                if premiers:
                    self.noter_debut(premiers)

    def noter_debut(self, blocages):
        """Résumé des petits blocages des premières secondes, les plus longs d'abord."""
        total = sum(d for d, _p in blocages)
        texte = (f"  démarrage : {len(blocages)} petit(s) blocage(s) dans les {DEBUT_FIN:.0f}"
                 f" premières secondes, {total:.1f} s en tout ; les plus longs :\n")
        for duree, pile in sorted(blocages, key=lambda b: -b[0])[:3]:
            texte += f"  [{duree:.2f} s]\n{pile}"
        self.noter(total, texte)

    def noter(self, duree, pile):
        """Un blocage de `duree` secondes, et la pile relevée pendant."""
        texte = (f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} interface bloquée"
                 f" {duree:.1f} s, dans :\n{pile}")
        try:
            self.fichier.parent.mkdir(parents=True, exist_ok=True)
            if self.fichier.exists() and self.fichier.stat().st_size > TAILLE_MAX:
                ancien = self.fichier.read_text(encoding="utf-8", errors="replace")
                self.fichier.write_text(ancien[len(ancien) // 2:], encoding="utf-8")
            with open(self.fichier, "a", encoding="utf-8") as f:
                f.write(texte)
        except OSError:
            pass


def dernieres(n=5, fichier=FICHIER):
    """Les n dernières lenteurs notées (texte), pour le rapport de diagnostic."""
    try:
        blocs = Path(fichier).read_text(encoding="utf-8", errors="replace").split("--- ")
    except OSError:
        return []
    return ["--- " + b.rstrip() for b in blocs if b.strip()][-n:]


class Chrono:
    """Durées des étapes du démarrage. Au-delà de `seuil` secondes au total, elles sont
    notées dans le journal des lenteurs (« démarrage en 7,8 s : imports 1,2 s, … »)."""

    def __init__(self, debut=None, seuil=2.0, fichier=FICHIER):
        self.debut = debut if debut is not None else time.monotonic()
        self.seuil, self.fichier = seuil, Path(fichier)
        self.etapes = []                    # [(nom, durée)]
        self._dernier = self.debut

    def etape(self, nom):
        maintenant = time.monotonic()
        self.etapes.append((nom, maintenant - self._dernier))
        self._dernier = maintenant

    def total(self):
        return self._dernier - self.debut

    def texte(self):
        lentes = sorted(self.etapes, key=lambda e: -e[1])
        return (f"démarrage en {self.total():.1f} s : "
                + ", ".join(f"{n} {d:.1f} s" for n, d in self.etapes)
                + (f" (la plus longue : {lentes[0][0]})" if lentes else ""))

    def fin(self):
        if self.total() < self.seuil:
            return False
        Sentinelle(self.fichier).noter(self.total(), "  " + self.texte() + "\n")
        return True


CHRONO = Chrono()              # créé à l'import : compte aussi le chargement des modules
