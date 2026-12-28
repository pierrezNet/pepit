"""Page « Profil » : les fichiers YAML du profil chargé, écrits dans Pepit.

À gauche, les fichiers du profil et le materiel.yaml qu'il utilise ; à droite, le texte, ses
fautes, et ce qui va changer sur le disque. Un fichier enregistré est relu par le cockpit
aussitôt, comme s'il avait été modifié dans un autre éditeur (app/main._reload_yaml).

Les fautes et les noms proposés viennent de logic/edition.py, les fichiers de
logic/fichiers.py ; cette page les affiche.
"""

import logging
import os
import threading

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QTextDocument
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextDocumentLayout,
                               QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from ..hw import screens
from ..langues import tr, trn
from ..logic import cadrans, diff, edition, fichiers, format as fmt
from ..logic.catalogue import Catalogue
from ..logic.config import ConfigError
from ..sim import xplane_catalog
from . import erreurs, jetons, theme
from .briques import EnteteDetail, VueDiff
from .editeur import ChampYaml, CouleursYaml

log = logging.getLogger(__name__)
ESP = jetons.ESPACES
ROLE_CHEMIN = Qt.UserRole + 1
XPLANE_ESSAI = 30_000                     # ms avant de redemander sa liste à X-Plane absent


class _Ouvert:
    """Un fichier ouvert et son document (texte, annulation, couleurs)."""

    def __init__(self, chemin, police, change):
        self.fichier = fichiers.Fichier(chemin)
        self.doc = QTextDocument()
        self.doc.setDocumentLayout(QPlainTextDocumentLayout(self.doc))
        self.doc.setDefaultFont(police)
        self.doc.setPlainText(self.fichier.depart)
        self.doc.clearUndoRedoStacks()
        self.couleurs = CouleursYaml(self.doc)
        self.curseur = 0
        self.doc.contentsChange.connect(lambda _place, _moins, _plus: change(self))

    def texte(self):
        return self.doc.toPlainText()

    def modifie(self):
        return self.fichier.modifie(self.texte())


class PageProfil(QWidget):
    """`ctx` : le profil chargé (app/main.AssignContext) : profile_path(), cockpit(),
    web_address()."""

    _catalogue_lu = Signal(object, object)       # commandes, datarefs (None : X-Plane absent)

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.ouverts = {}                        # chemin → _Ouvert, tous profils confondus
        self.actuel = None
        self.dossier = None
        self._xplane = ((), ())                  # sa liste de commandes et de datarefs
        self._lecture = False
        self._contexte = edition.Contexte()
        self._construire()
        self._verifie = QTimer(self, singleShot=True, interval=350, timeout=self.verifier)
        self._disque = QTimer(self, interval=1000, timeout=self._surveiller)
        self._essai = QTimer(self, singleShot=True, interval=XPLANE_ESSAI,
                             timeout=self._lire_xplane)
        self._catalogue_lu.connect(self._xplane_lu)
        self.regler_profil()

    # ------------------------------------------------------------ construction
    def _construire(self):
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        h.addWidget(split)

        gauche = QWidget()
        g = QVBoxLayout(gauche)
        g.setContentsMargins(ESP["liste_gauche"], ESP["entre_blocs"], ESP["liste_marge"],
                             ESP["entre_blocs"])
        g.setSpacing(ESP["entre_blocs"])
        self.liste = QListWidget()
        self.liste.currentItemChanged.connect(self._choisi)
        g.addWidget(self.liste, 1)
        self.nouveau_btn = QPushButton(tr("Nouveau fichier…"))
        self.nouveau_btn.clicked.connect(self.nouveau)
        g.addWidget(self.nouveau_btn)
        split.addWidget(gauche)

        droite = QWidget()
        d = QVBoxLayout(droite)
        d.setContentsMargins(ESP["marge_panneau"], ESP["entre_blocs"], ESP["marge_panneau"],
                             ESP["entre_blocs"])
        d.setSpacing(ESP["entre_blocs"])
        self.entete = EnteteDetail(tr("Raccourcis"))
        self.entete.details.setText("\n".join((
            tr("Ctrl+Espace : ce qu'on peut écrire ici"),
            tr("Ctrl+S : enregistrer"),
            tr("Ctrl+Z, Ctrl+Maj+Z : annuler, refaire"),
            tr("Tab, Maj+Tab : décaler les lignes choisies"),
            tr("Ctrl+/ : mettre en commentaire, ou en sortir"))))
        d.addWidget(self.entete)

        self.conflit = QFrame()                  # modifié ailleurs pendant qu'on écrit
        self.conflit.setObjectName("encadre_attention")
        c = QHBoxLayout(self.conflit)
        texte = QLabel(tr("Ce fichier vient d'être modifié en dehors de cette page."))
        texte.setWordWrap(True)
        c.addWidget(texte, 1)
        relire = QPushButton(tr("Reprendre la version du disque"))
        relire.clicked.connect(self._reprendre_disque)
        c.addWidget(relire)
        garder = QPushButton(tr("Garder la mienne"))
        garder.clicked.connect(self._garder_mienne)
        c.addWidget(garder)
        self.conflit.hide()
        d.addWidget(self.conflit)

        self.vues = QStackedWidget()
        self.champ = ChampYaml(lambda: self._contexte)
        self.champ.ensurePolished()              # la police de la feuille de style, pour les textes
        self.vues.addWidget(self.champ)
        boite = QWidget()
        b = QVBoxLayout(boite)
        b.setContentsMargins(0, 0, 0, 0)
        self.diff = VueDiff()
        self.diff.LIGNES_MAX = 26
        b.addWidget(self.diff)
        b.addStretch()
        self.vues.addWidget(boite)
        d.addWidget(self.vues, 1)

        self.fautes = QListWidget()
        self.fautes.setWordWrap(True)
        self.fautes.itemClicked.connect(self._aller_faute)
        self.fautes.itemActivated.connect(self._aller_faute)
        self.fautes.hide()
        d.addWidget(self.fautes)

        pied = QHBoxLayout()
        self.voir_btn = QPushButton(tr("Voir les changements"))
        self.voir_btn.setCheckable(True)
        self.voir_btn.toggled.connect(self._voir_changements)
        pied.addWidget(self.voir_btn)
        self.abandon_btn = QPushButton(tr("Abandonner les changements"))
        self.abandon_btn.clicked.connect(self.abandonner)
        pied.addWidget(self.abandon_btn)
        pied.addStretch()
        self.enregistrer_btn = QPushButton(tr("Enregistrer"))
        self.enregistrer_btn.setProperty("role", "principal")
        self.enregistrer_btn.setToolTip(tr("Écrit le fichier ; le cockpit relit le profil (Ctrl+S)"))
        self.enregistrer_btn.clicked.connect(lambda: self.enregistrer())
        pied.addWidget(self.enregistrer_btn)
        d.addLayout(pied)
        raccourci = QShortcut(QKeySequence.Save, self, lambda: self.enregistrer())
        raccourci.setContext(Qt.WidgetWithChildrenShortcut)
        split.addWidget(droite)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([230, 900])

    # ------------------------------------------------------------ fichiers
    def regler_profil(self):
        """Le profil chargé a changé (ou été relu) : sa liste de fichiers. Un fichier modifié
        d'un autre profil reste en mémoire, et se retrouve en y revenant."""
        dossier = os.path.abspath(self.ctx.profile_path())
        change = dossier != self.dossier
        self.dossier = dossier
        nom = os.path.basename(os.path.normpath(dossier))
        self.setWindowTitle(tr("Pepit — profil ({profil})").format(profil=nom))
        if change:                               # l'avion change, ses commandes aussi
            self._xplane = ((), ())
        self._remplir()
        self._maj_contexte()
        if self.isVisible():
            self._lire_xplane()
        chemins = self._chemins()
        if change or self.actuel is None or self.actuel.fichier.chemin not in chemins:
            self.montrer(chemins[0] if chemins else None)
        else:
            self._cocher(self.actuel.fichier.chemin)
            self._verifie.start()

    def _remplir(self):
        liste, materiel = fichiers.du_profil(self.dossier)
        neufs = [c for c, o in self.ouverts.items()
                 if o.fichier.neuf and os.path.dirname(c) == self.dossier and c not in liste]
        with QSignalBlocker(self.liste):
            self.liste.clear()
            self._titre(tr("Ce profil"))
            for chemin in sorted(liste + neufs):
                self._ligne(chemin)
            if materiel:
                self._titre(tr("Tous les profils"))
                self._ligne(materiel)
        self._maj_liste()

    def _titre(self, texte):
        item = QListWidgetItem(texte)
        item.setFlags(Qt.NoItemFlags)
        item.setFont(theme.police("groupe"))
        self.liste.addItem(item)

    def _ligne(self, chemin):
        item = QListWidgetItem(os.path.basename(chemin))
        item.setData(ROLE_CHEMIN, chemin)
        item.setToolTip(chemin)
        self.liste.addItem(item)

    def _items(self):
        for i in range(self.liste.count()):
            item = self.liste.item(i)
            if item.data(ROLE_CHEMIN):
                yield item

    def _chemins(self):
        return [i.data(ROLE_CHEMIN) for i in self._items()]

    def _cocher(self, chemin):
        with QSignalBlocker(self.liste):
            for item in self._items():
                if item.data(ROLE_CHEMIN) == chemin:
                    self.liste.setCurrentItem(item)

    def _maj_liste(self):
        """Un point après le nom d'un fichier qui n'est pas enregistré."""
        for item in self._items():
            chemin = item.data(ROLE_CHEMIN)
            o = self.ouverts.get(chemin)
            item.setText(os.path.basename(chemin) + (" •" if o and o.modifie() else ""))

    def _choisi(self, item, _avant=None):
        if item is not None and item.data(ROLE_CHEMIN):
            self.montrer(item.data(ROLE_CHEMIN))

    def montrer(self, chemin):
        """Affiche ce fichier (None : aucun)."""
        if self.actuel is not None:
            self.actuel.curseur = self.champ.textCursor().position()
        self.voir_btn.setChecked(False)
        self.actuel = None
        if chemin is not None:
            chemin = os.path.abspath(chemin)
            try:
                if chemin not in self.ouverts:
                    self.ouverts[chemin] = _Ouvert(chemin, self.champ.font(), self._change)
                self.actuel = self.ouverts[chemin]
            except (OSError, UnicodeError) as e:
                erreurs.signaler(tr("{fichier} illisible : {erreur}").format(
                    fichier=os.path.basename(chemin), erreur=e), journal=False)
        actif = self.actuel is not None
        self.vues.setEnabled(actif)
        if actif:
            self.champ.montrer(self.actuel.doc)
            c = self.champ.textCursor()
            c.setPosition(min(self.actuel.curseur, self.actuel.doc.characterCount() - 1))
            self.champ.setTextCursor(c)
            self._cocher(chemin)
        self._surveiller()
        self.verifier()

    def ouvrir(self, chemin):
        """Va à ce fichier, sur sa première faute (bandeau d'erreur, clic droit d'un
        instrument). Faux s'il n'est pas de ce profil."""
        chemin = os.path.abspath(chemin)
        if chemin not in self._chemins():
            return False
        self.montrer(chemin)
        fautes = self.champ.problemes()
        if fautes:
            self.champ.aller(fautes[0].ligne, fautes[0].colonne)
        self.champ.setFocus()
        return self.actuel is not None

    def nouveau(self):
        nom, oui = QInputDialog.getText(self, tr("Nouveau fichier"), tr(
            "Nom du fichier (radio, eclairage…) :"))
        if oui:
            self.creer(nom)

    def creer(self, nom):
        try:
            chemin = fichiers.nouveau(self.dossier, nom)
        except ValueError as e:
            QMessageBox.warning(self, tr("Nouveau fichier"), str(e))
            return
        self.ouverts.setdefault(chemin, _Ouvert(chemin, self.champ.font(), self._change))
        self._remplir()
        self.montrer(chemin)
        self.champ.aller(self.champ.blockCount() - 1)
        self.champ.setFocus()

    # ------------------------------------------------------------ texte
    def _change(self, ouvert):
        if ouvert is self.actuel:
            self._verifie.start()

    def verifier(self):
        """Les fautes du texte affiché, et l'état des boutons."""
        self._verifie.stop()
        o = self.actuel
        fautes = []
        if o is not None:
            try:
                fautes = edition.problemes(o.texte(), o.fichier.chemin, self.dossier)
                if o.modifie() and not o.fichier.neuf:
                    fautes += edition.renommages(o.fichier.base, o.texte(),
                                                 screens.regles(screens.load_screens()))
            except Exception:                    # une vérification ne bloque jamais l'écriture
                log.exception("vérification de %s impossible", o.fichier.chemin)
        self.champ.regler_problemes(fautes)
        self.fautes.clear()
        for x in fautes:
            item = QListWidgetItem(tr("ligne {n} : {message}").format(n=x.ligne + 1,
                                                                      message=x.message))
            item.setData(ROLE_CHEMIN, (x.ligne, x.colonne))
            self.fautes.addItem(item)
        lignes = sum(self.fautes.sizeHintForRow(i) for i in range(min(len(fautes), 4)))
        self.fautes.setFixedHeight(lignes + 8)   # quatre au plus, puis la liste défile
        self.fautes.setVisible(bool(fautes))
        graves = sum(x.grave for x in fautes)
        self._maj_etat(graves, len(fautes) - graves)

    def _maj_etat(self, n, avis=0):
        o = self.actuel
        modifie = o is not None and o.modifie()
        if o is None:
            self.entete.regler(tr("Aucun fichier"), "debranche", tr("rien à afficher"))
        else:
            mot = (trn("{n} faute", "{n} fautes", n).format(n=n) if n else
                   trn("{n} avertissement", "{n} avertissements", avis).format(n=avis) if avis
                   else tr("aucune faute"))
            self.entete.regler(o.fichier.nom, "erreur" if n else "attente" if avis else "ok", mot,
                               tr("pas encore enregistré") if modifie else tr("enregistré"),
                               self.entete.details.text())
        for b in (self.voir_btn, self.abandon_btn, self.enregistrer_btn):
            b.setEnabled(modifie)
        if self.voir_btn.isChecked():
            if modifie:
                self._montrer_diff()
            else:
                self.voir_btn.setChecked(False)
        self._maj_liste()

    def _aller_faute(self, item):
        self.voir_btn.setChecked(False)
        self.champ.aller(*item.data(ROLE_CHEMIN))
        self.champ.setFocus()

    def _voir_changements(self, oui):
        self.voir_btn.setText(tr("Revenir au texte") if oui else tr("Voir les changements"))
        self.vues.setCurrentIndex(1 if oui else 0)
        if oui:
            self._montrer_diff()

    def _montrer_diff(self):
        o = self.actuel
        self.diff.montrer(diff.lignes(None if o.fichier.neuf else o.fichier.base, o.texte(), 3),
                          tr("Changements dans"), o.fichier.nom)

    # ------------------------------------------------------------ enregistrer
    def _demander(self, titre, texte, oui):
        """Une question ; vrai si on répond `oui`."""
        boite = QMessageBox(QMessageBox.Warning, titre, texte, QMessageBox.Cancel, self)
        b = boite.addButton(oui, QMessageBox.AcceptRole)
        boite.exec()
        return boite.clickedButton() is b

    def enregistrer(self):
        """Écrit le fichier affiché ; vrai si c'est fait."""
        o = self.actuel
        if o is None or not o.modifie():
            return False
        self.verifier()
        fautes = [x for x in self.champ.problemes() if x.grave]
        if fautes and not self._demander(
                tr("Enregistrer ce fichier ?"),
                trn("Il reste {n} faute. Le profil ne se chargera pas tant qu'elle n'est pas"
                    " corrigée.", "Il reste {n} fautes. Le profil ne se chargera pas tant"
                    " qu'elles ne sont pas corrigées.", len(fautes)).format(n=len(fautes)),
                tr("Enregistrer quand même")):
            return False
        if o.fichier.change_ailleurs() and not self._demander(
                tr("Enregistrer ce fichier ?"),
                tr("{fichier} a été modifié en dehors de cette page. L'enregistrer remplacera"
                   " cette autre version.").format(fichier=o.fichier.nom), tr("Remplacer")):
            return False
        return self._ecrire(o)

    def _ecrire(self, o):
        try:
            o.fichier.enregistrer(o.texte())
        except OSError as e:
            erreurs.signaler(tr("{fichier} non enregistré : {erreur}").format(
                fichier=o.fichier.nom, erreur=e))
            return False
        self.conflit.hide()
        self._remplir()
        if self.actuel is not None:
            self._cocher(self.actuel.fichier.chemin)
        self.verifier()
        return True

    def abandonner(self):
        o = self.actuel
        if o is None or not self._demander(
                tr("Abandonner les changements ?"),
                tr("Le texte de {fichier} reviendra à sa dernière version enregistrée.").format(
                    fichier=o.fichier.nom), tr("Abandonner")):
            return
        if o.fichier.neuf:                       # jamais écrit : il disparaît de la liste
            del self.ouverts[o.fichier.chemin]
            self._remplir()
            self.montrer(next(iter(self._chemins()), None))
            return
        self._reprendre_disque()

    # ------------------------------------------------------------ disque
    def _surveiller(self):
        """Le fichier affiché a-t-il changé sur le disque (autre éditeur, assistant
        d'assignation) ? Sans changement ici, la nouvelle version s'affiche toute seule."""
        o = self.actuel
        if o is None or not o.fichier.change_ailleurs():
            self.conflit.hide()
        elif o.modifie():
            self.conflit.show()
        else:
            self._reprendre_disque()

    def _reprendre_disque(self):
        o = self.actuel
        try:
            texte = o.fichier.relire()
        except FileNotFoundError:                # supprimé : il sort de la liste
            del self.ouverts[o.fichier.chemin]
            self.actuel = None
            self._remplir()
            self.montrer(next(iter(self._chemins()), None))
            return
        except (OSError, UnicodeError) as e:
            erreurs.signaler(tr("{fichier} illisible : {erreur}").format(
                fichier=o.fichier.nom, erreur=e), journal=False)
            return
        c = self.champ.textCursor()
        place = c.position()
        c.beginEditBlock()                       # Ctrl+Z retrouve ce qu'on vient d'écrire
        c.select(c.SelectionType.Document)
        c.insertText(texte)
        c.endEditBlock()
        c.setPosition(min(place, o.doc.characterCount() - 1))
        self.champ.setTextCursor(c)
        self.conflit.hide()
        self.verifier()

    def _garder_mienne(self):
        """L'autre version devient la base : « Voir les changements » compare avec elle."""
        o = self.actuel
        try:
            o.fichier.relire()
        except OSError:                          # supprimé entre-temps : à écrire en entier
            o.fichier.neuf = True
        self.conflit.hide()
        self.verifier()

    def non_enregistres(self):
        return [o for o in self.ouverts.values() if o.modifie()]

    def quitter(self):
        """Avant de fermer Pepit : que faire des fichiers non enregistrés ? Faux : rester."""
        restent = self.non_enregistres()
        if not restent:
            return True
        noms = ", ".join(o.fichier.nom for o in restent)
        boite = QMessageBox(QMessageBox.Warning, tr("Quitter Pepit ?"),
                            tr("Pas encore enregistré : {fichiers}.").format(fichiers=noms),
                            QMessageBox.Cancel, self)
        tout = boite.addButton(tr("Enregistrer et quitter"), QMessageBox.AcceptRole)
        rien = boite.addButton(tr("Quitter sans enregistrer"), QMessageBox.DestructiveRole)
        boite.exec()
        if boite.clickedButton() is tout:
            return all([self._ecrire(o) for o in restent])
        return boite.clickedButton() is rien

    # ------------------------------------------------------------ noms proposés
    def _maj_contexte(self):
        cockpit = self.ctx.cockpit()
        dictionnaire = getattr(cockpit, "dictionary", None)
        try:
            if dictionnaire is None:             # profil en erreur : le dictionnaire de base
                from ..logic.dictionary import Dictionary, load_base
                dictionnaire = Dictionary(load_base("xplane"))
            catalogue = getattr(cockpit, "cadrans", None) or cadrans.Catalogue.fourni()
            noms = tuple(sorted(catalogue.cadrans))
        except (ConfigError, ValueError, OSError):
            log.warning("noms proposés incomplets", exc_info=True)
            noms = ()
        self._contexte = edition.Contexte(self._cartes(),
                                          Catalogue.construire(dictionnaire, *self._xplane), noms)

    def _cartes(self):
        """Les cartes déclarées, même si le profil ne se charge pas."""
        import yaml
        liste, materiel = fichiers.du_profil(self.dossier)
        out = []
        for chemin in ([materiel] if materiel else []) + liste:
            try:
                with open(chemin, encoding="utf-8") as f:
                    data = fmt.lire(yaml.safe_load(f) or {}, strict=False)
                out += [c for c in data.get("cards") or {} if c not in out]
            except (OSError, yaml.YAMLError, AttributeError, TypeError):
                continue
        return tuple(str(c) for c in out)

    def _lire_xplane(self):
        """La liste d'X-Plane, dans un autre fil ; redemandée tant qu'il ne répond pas."""
        if self._lecture or self._xplane[0]:
            return
        self._lecture = True
        adresse = self.ctx.web_address()

        def lire():
            try:
                self._catalogue_lu.emit(*xplane_catalog.lister(*adresse))
            except RuntimeError:                 # page fermée entre-temps
                pass
            except Exception as e:
                log.debug("liste d'X-Plane : %s", e)
                try:
                    self._catalogue_lu.emit(None, None)
                except RuntimeError:
                    pass
        threading.Thread(target=lire, daemon=True).start()

    def _xplane_lu(self, commandes, datarefs):
        self._lecture = False
        if commandes is None:
            if self.isVisible():
                self._essai.start()
            return
        self._xplane = (commandes, datarefs)
        self._maj_contexte()

    # ------------------------------------------------------------ fenêtre
    def showEvent(self, event):
        super().showEvent(event)
        self._surveiller()
        self._disque.start()
        self._lire_xplane()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._disque.stop()
        self._essai.stop()

    def closeEvent(self, event):
        self._disque.stop()
        self._essai.stop()
        self._verifie.stop()
        super().closeEvent(event)
