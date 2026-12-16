"""Galerie du thème : chaque composant de l'interface dans ses états, en sombre et en clair.
Outil de développement, pour régler la feuille de style (qss.py) en la comparant aux
maquettes (archives/claude-design/maquettes-png/F2-espacements-etats.png).

    python -m pepit.gui.galerie [sombre|clair]
"""

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QPlainTextEdit,
                               QProgressBar, QPushButton, QRadioButton, QScrollArea, QSlider,
                               QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget,
                               QToolButton, QVBoxLayout, QWidget)

from ..logic import diff
from . import briques, jetons, theme

AVANT = """manettes:
  gauche:
    axe: 0
    ralenti: 0.7
    off_au_dela: 0.8
"""
APRES = """manettes:
  gauche:
    axe: 0
    ralenti: 0.68
    off_au_dela: 0.8
    plein_gaz: 0.03
"""


def label(texte, role=None):
    w = QLabel(texte)
    if role:
        w.setProperty("role", role)
    return w


def bouton(texte, role=None, actif=True):
    b = QPushButton(texte)
    if role:
        b.setProperty("role", role)
    b.setEnabled(actif)
    return b


def section(titre, contenu):
    boite = QWidget()
    lay = QVBoxLayout(boite)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    lay.addWidget(label(titre, "section"))
    lay.addWidget(contenu)
    return boite


class Galerie(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Pepit — galerie du thème")
        self.resize(1280, 800)
        racine = QWidget()
        lay = QVBoxLayout(racine)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(16)

        tete = QHBoxLayout()
        titres = QVBoxLayout()
        titres.addWidget(label("Galerie du thème", "page"))
        titres.addWidget(label("Chaque composant dans ses états. Survol et appui : passez la"
                               " souris, cliquez.", "secondaire"))
        tete.addLayout(titres, 1)
        self.choix = QButtonGroup(self)
        for nom, texte in ((jetons.SOMBRE, "Sombre"), (jetons.CLAIR, "Clair")):
            b = QToolButton()
            b.setText(texte)
            b.setCheckable(True)
            b.setChecked(nom == theme.dessine(QApplication.instance()))
            b.clicked.connect(lambda _=False, n=nom: self.basculer(n))
            self.choix.addButton(b)
            tete.addWidget(b)
        lay.addLayout(tete)

        grille = QGridLayout()
        grille.setHorizontalSpacing(24)
        grille.setVerticalSpacing(16)
        grille.addWidget(section("Boutons", self._boutons()), 0, 0)
        grille.addWidget(section("Textes", self._textes()), 0, 1)
        grille.addWidget(section("Champs", self._champs()), 1, 0)
        grille.addWidget(section("Grille d'entrées et afficheurs", self._grille()), 1, 1)
        grille.addWidget(section("Liste", self._liste()), 2, 0)
        grille.addWidget(section("Tableau", self._tableau()), 2, 1)
        grille.addWidget(section("Onglets, cadre, journal, menu", self._divers()), 3, 0, 1, 2)
        grille.addWidget(section("Briques : puces, section repliable", self._puces()), 4, 0)
        grille.addWidget(section("Briques : ce qui sera écrit", self._diff()), 4, 1)
        grille.addWidget(section("Volet de l'assistant (exemples, fournisseur factice)",
                                 self._assistant()), 5, 0, 1, 2)
        lay.addLayout(grille)
        lay.addStretch()

        defil = QScrollArea()
        defil.setWidgetResizable(True)
        defil.setWidget(racine)
        defil.setFrameShape(QScrollArea.NoFrame)
        self.setCentralWidget(defil)

    def basculer(self, nom):
        theme.appliquer(QApplication.instance(), nom)
        self._icones_tableau()          # icônes d'items : figées, à refaire (les pages
        #                                 les refont à leur prochaine mise à jour)

    # ------------------------------------------------------------ sections
    def _boutons(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        for c, entete in enumerate(("", "normal", "désactivé", "compact")):
            g.addWidget(label(entete, "discret"), 0, c)
        for r, (role, nom) in enumerate((("principal", "Principal"), (None, "Secondaire"),
                                         ("discret", "Discret")), start=1):
            g.addWidget(label(nom, "secondaire"), r, 0)
            g.addWidget(bouton("Lancer X-Plane", role), r, 1)
            g.addWidget(bouton("Lancer X-Plane", role, actif=False), r, 2)
            outil = QToolButton()
            outil.setText("Relire")
            if role:
                outil.setProperty("role", role)
            g.addWidget(outil, r, 3)
        aide = bouton("Avec infobulle")
        aide.setToolTip("Lancez X-Plane ici ou sur un PC du réseau.")
        g.addWidget(aide, 4, 1)
        menu = QToolButton()
        menu.setText("Profil  bae146-jf")
        menu.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(menu)
        for i, p in enumerate(("bae146-jf", "b738-laminar", "c172")):
            a = m.addAction(p)
            a.setCheckable(True)
            a.setChecked(i == 0)
        m.addSeparator()
        suivre = m.addAction("Suivre l'avion d'X-Plane")
        suivre.setCheckable(True)
        suivre.setChecked(True)
        m.addAction("Nouveau profil…")
        menu.setMenu(m)
        g.addWidget(menu, 4, 2, 1, 2)
        return w

    def _textes(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        v.addWidget(label("Manettes des gaz et volets", "page"))
        v.addWidget(label("Entrées", "section"))
        v.addWidget(label("Noms d'instruments, de cartes, corps de texte (14 px)."))
        v.addWidget(label("Descriptions et sous-titres : manette des gaz, axe 0 → 2 moteurs.",
                          "secondaire"))
        v.addWidget(label("Légendes et aides, en texte discret.", "discret"))
        v.addWidget(label("ÉCRANS · COMMANDES · JAUGES ET AFFICHEURS", "groupe"))
        v.addWidget(label("/dev/hidraw5 · port 1-4.4 · VID:PID 0000:0009", "mono"))
        etats = QHBoxLayout()
        etats.addWidget(briques.LegendeEtats())
        etats.addStretch()
        v.addLayout(etats)
        lien = QLabel('<a href="#">changer de profil</a>')
        v.addWidget(lien)
        return w

    def _champs(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        saisie = QLineEdit("bae146-jf")
        vide = QLineEdit()
        vide.setPlaceholderText("3 chiffres")
        grise = QLineEdit("désactivé")
        grise.setEnabled(False)
        g.addWidget(saisie, 0, 0)
        g.addWidget(vide, 0, 1)
        g.addWidget(grise, 0, 2)
        nombre = QSpinBox()
        nombre.setRange(0, 255)
        nombre.setValue(15)
        liste = QComboBox()
        liste.addItems(["Selon X-Plane", "Jour", "Nuit"])
        liste_grise = QComboBox()
        liste_grise.addItem("DP-3 (absent)")
        liste_grise.setEnabled(False)
        g.addWidget(nombre, 1, 0)
        g.addWidget(liste, 1, 1)
        g.addWidget(liste_grise, 1, 2)
        coche = QCheckBox("Suivre la carte active")
        coche.setChecked(True)
        g.addWidget(coche, 2, 0)
        g.addWidget(QCheckBox("Débranchés"), 2, 1)
        coche_grise = QCheckBox("Désactivée")
        coche_grise.setEnabled(False)
        g.addWidget(coche_grise, 2, 2)
        r1, r2 = QRadioButton("Pepit"), QRadioButton("X-Plane")
        r1.setChecked(True)
        g.addWidget(r1, 3, 0)
        g.addWidget(r2, 3, 1)
        curseur = QSlider(Qt.Horizontal)
        curseur.setValue(70)
        g.addWidget(curseur, 3, 2)
        barre = QProgressBar()
        barre.setValue(42)
        g.addWidget(barre, 4, 0, 1, 3)
        return w

    def _grille(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        g = QGridLayout()
        g.setSpacing(4)
        etats = {2: "active", 5: "active", 9: "change"}
        for octet in range(2):
            g.addWidget(label(f"octet {octet}", "mono"), octet, 0)
            for bit in range(8):
                n = octet * 8 + bit
                case = briques.CaseEntree(n, etats.get(n, "repos"))
                case.cibler(n == 13)
                g.addWidget(case, octet, bit + 1)
        g.setColumnStretch(9, 1)
        v.addLayout(g)
        legende = label("repos · vert : hors repos · orange : vient de changer · contour :"
                        " ciblée par l'assistant", "discret")
        v.addWidget(legende)
        afficheurs = QHBoxLayout()
        for valeur, legende in (("62 %", "axe 0 · 0.38"), ("18°", "cran 18° · 0.257"),
                                ("", "manette pas encore lue")):
            afficheurs.addWidget(briques.FenetreAfficheur(valeur, legende))
        afficheurs.addStretch()
        v.addLayout(afficheurs)
        return w

    def _liste(self):
        liste = QListWidget()
        liste.setItemDelegate(briques.DelegueLigneInstrument(liste))
        liste.setMinimumHeight(260)
        for nom, detail, etat in (
                ("Écrans", None, None),
                ("Panneau d'annonces", "tablette wifi", "ok"),
                ("CDU", "OpenCockpits CDU", "erreur"),
                ("Commandes", None, None),
                ("Manettes des gaz et volets", "Thrustmaster TCA Q-Eng 1&2", "pilote"),
                ("Pilote automatique 146 avec un nom bien trop long pour la colonne",
                 "OpenCockpits MCP", "attente"),
                ("Transpondeur", "EFDE IO32", "debranche")):
            item = QListWidgetItem(nom)
            if detail is None:
                item.setFlags(Qt.NoItemFlags)                # titre de groupe
            else:
                item.setData(briques.ROLE_DETAIL, detail)
                item.setData(briques.ROLE_ETAT, etat)
            liste.addItem(item)
        liste.setCurrentRow(4)
        return liste

    def _tableau(self):
        t = QTableWidget(4, 5)
        self.tableau = t
        t.setHorizontalHeaderLabels(["Périphérique", "Accès", "Pour Pepit", "VID:PID", "Port"])
        lignes = (("Manuel Velez IOCard-MCP", "ouvert", "OpenCockpits MCP", "0000:0009", "1-4.4"),
                  ("Thrustmaster TCA Q-Eng 1&2", "ouvert", "manettes des gaz", "044f:0407",
                   "1-4.1.6"),
                  ("USB2.0-Serial", "", "", "1a86:7523", "1-10"),
                  ("Opencockpits USBFMC V1.0", "", "OpenCockpits CDU", "0000:0013", "1-14"))
        discret = QColor(jetons.COULEURS[theme.dessine(QApplication.instance())
                                         or jetons.SOMBRE]["texte_discret"])
        for r, ligne in enumerate(lignes):
            for c, texte in enumerate(ligne):
                item = QTableWidgetItem(texte)
                if r == 3:
                    item.setForeground(discret)          # débranché
                t.setItem(r, c, item)
        self._icones_tableau()
        autoriser = QPushButton("Autoriser")
        t.setCellWidget(2, 1, autoriser)
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(jetons.ESPACES["ligne_tableau"])
        t.horizontalHeader().setStretchLastSection(True)
        t.resizeColumnsToContents()
        # Taille avec la feuille de style, plus le retrait des cases (2 × 8 px).
        autoriser.ensurePolished()
        t.setColumnWidth(1, max(t.columnWidth(1), autoriser.sizeHint().width() + 16))
        t.setMinimumHeight(170)
        return t

    def _icones_tableau(self):
        for r, etat in enumerate(("ok", "ok", "erreur", "debranche")):
            self.tableau.item(r, 0).setIcon(briques.icone_etat(etat))

    def _puces(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        puces = QHBoxLayout()
        puces.setSpacing(16)
        puces.addWidget(briques.PuceEtat("X-Plane", "attente", "en attente"))
        puces.addWidget(briques.PuceEtat("Cartes", "ok", "11 / 11"))
        puces.addStretch()
        v.addLayout(puces)
        details = label("/dev/hidraw4 · port 1-4.1.6 · VID:PID 044f:0407 · entrées 0 à 2",
                        "mono")
        v.addWidget(briques.SectionRepliable("Détails techniques : port, VID:PID, entrées",
                                             details))
        ouverte = label("Le contenu déplié reste à un clic.", "secondaire")
        v.addWidget(briques.SectionRepliable("Section dépliée", ouverte, ouverte=True))
        v.addStretch()
        return w

    def _diff(self):
        vue = briques.VueDiff()
        vue.montrer(diff.lignes(AVANT, APRES), "Modification de", "manettes.yaml")
        return vue

    def _assistant(self):
        """Le panneau avec le fournisseur d'exemples : une question déjà posée sur la page
        Simulateur, puis une suggestion de l'assistant d'assignation. « Appliquer » écrit
        dans une copie jetable."""
        from ..logic import assistant
        from ..logic.catalogue import FONCTION, Element
        from .coque import PanneauAssistant
        self.fournisseur = assistant.Factice()
        p = PanneauAssistant()
        p.brancher(self.fournisseur, lambda: assistant.Contexte(page="simulateur"))
        p.ajouter([assistant.Message.de(assistant.UTILISATEUR,
                                        "La manette [[gauche|manettes.gauche]] coupe trop tôt.")])
        p.ajouter(self.fournisseur.repondre("", assistant.Contexte(page="simulateur")))
        p.ajouter(self.fournisseur.suggerer("sélecteur OFF / ON, entrée 6",
                                            [Element(FONCTION, "landinglightleft")]))
        p.setFixedSize(jetons.ESPACES["assistant"], 620)
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(p)
        h.addStretch()
        return w

    def _divers(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(16)
        onglets = QTabWidget()
        onglets.addTab(QLabel("  Tableau des périphériques USB"), "USB (9)")
        onglets.addTab(QLabel("  Cartes Wi-Fi"), "Wi-Fi (IOCP) (0)")
        onglets.setMinimumHeight(110)
        h.addWidget(onglets, 1)
        cadre = QGroupBox("Écran physique")
        f = QGridLayout(cadre)
        f.addWidget(QLabel("Rotation"), 0, 0)
        rot = QComboBox()
        rot.addItems(["0°", "90°", "180°", "270°"])
        f.addWidget(rot, 0, 1)
        f.addWidget(label("Sortie DP-3 absente", "discret"), 1, 0, 1, 2)
        h.addWidget(cadre, 1)
        journal = QPlainTextEdit("14:02:11  entrée 13  0 → 1\n14:02:09  entrée 21  1 → 0\n"
                                 "14:02:08  entrée 5   0 → 1")
        journal.setReadOnly(True)
        journal.setProperty("role", "journal")
        journal.setMaximumHeight(110)
        h.addWidget(journal, 1)
        return w


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    app = QApplication(sys.argv[:1])
    theme.appliquer(app, argv[0] if argv and argv[0] in theme.CHOIX else jetons.SOMBRE)
    g = Galerie()
    g.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
