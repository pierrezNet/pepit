"""Feuille de style Qt de Pepit, tirée des jetons (jetons.py) : un gabarit où chaque
couleur, taille et marge s'écrit @nom_du_jeton, rempli au moment d'appliquer le thème.
Aucune couleur écrite en dur ici.

QSS de Qt (pas du CSS) : ni ombre, ni transition, ni variable. Un widget stylé perd une
partie du dessin de Fusion : flèches et coches sont donc fournies en SVG, générés aux
couleurs du thème (icones()).

Propriétés dynamiques reconnues (setProperty, puis polir() si elle change après coup) :
- QPushButton / QToolButton `role` : « principal », « discret » (sinon : secondaire) ;
- QLabel `role` : « page », « section », « secondaire », « groupe », « mono »,
  « afficheur » (chiffres jaunes sur fond toujours sombre) ;
- QLabel `case` : « repos », « active », « change » (grille d'entrées), et `cible` = true
  (repère posé par l'assistant) ;
- QPlainTextEdit et QListWidget `role` : « journal » (trames : police mono, fond des
  champs) ;
- briques.py : QToolButton `role` « repli » (SectionRepliable), QFrame / QLabel /
  QPlainTextEdit `role` « diff » et « diff_tete » (VueDiff) ;
- pages : QListView `role` « cote » (liste de gauche), QFrame `role` « element » et
  `cible` (ligne d'un élément), QLabel `voyant` « on », « off », « alerte » ;
- assistant d'assignation : QWidget#etapes et QFrame `role` « etape » (actif), QLabel
  « etape_numero » / « etape_nom », QFrame#zone_attente, QFrame#encadre_attention,
  QListView `role` « resultats », QWidget#pied_dialogue ;
- page Cartes : QGroupBox `role` « section » (titre sans cadre), QFrame#bandeau_aide,
  QPushButton `role` « sortie » (+ `allumee`) et « voyant » (+ `teinte` « attente »,
  « erreur »), QLabel `role` « alerte », QToolButton « repli » + `alerte` ;
- volet de l'assistant : QFrame#bulle_utilisateur, #proposition (VueDiff sans cadre
  dedans), #choix, QLabel `role` « ok » ;
- page Périphériques : QPushButton `role` « segment » + `bord` « gauche » / « droite »
  (onglets USB / Wi-Fi), QTableView `role` « pleine_page » (sans cadre, un trait par ligne).
"""

import re
from pathlib import Path

from . import jetons

JETON = re.compile(r"@([a-z0-9_]+)")

GABARIT = """
QMainWindow, QDialog { background: @fond; }
QToolTip {
  background: @fond_bouton; color: @texte; border: 1px solid @bordure_forte;
  padding: 4px 8px; border-radius: @px_rayon;
}

/* ------------------------------------------------------------- textes */
QLabel[role="page"] { font-size: @taille_titre_page; font-weight: @graisse_titre_page; }
QLabel[role="section"] { font-size: @taille_titre_section; font-weight: @graisse_titre_section; }
QLabel[role="secondaire"] { font-size: @taille_secondaire; color: @texte_secondaire; }
QLabel[role="discret"] { font-size: @taille_secondaire; color: @texte_discret; }
QLabel[role="groupe"] { font-size: @taille_groupe; color: @texte_discret; }
QLabel[role="mono"] { font-family: "@police_mono"; font-size: @taille_mono; }
QLabel[role="afficheur"] {
  background: @fond_afficheur; color: @afficheur_chiffres; border: 1px solid @bordure;
  border-radius: @px_rayon; padding: 4px 12px;
  font-family: "@police_mono"; font-size: @taille_chiffres_afficheur;
  font-weight: @graisse_chiffres_afficheur;
}

/* ------------------------------------------------------------- boutons */
QPushButton {
  min-height: @px_bouton; padding: 0 12px; border-radius: @px_rayon_bouton;
  font-size: @taille_bouton;
  background: @bouton_secondaire_normal_fond; border: 1px solid @bouton_secondaire_normal_bordure;
  color: @bouton_secondaire_normal_texte;
}
QPushButton:hover { background: @bouton_secondaire_survol_fond; border-color: @bouton_secondaire_survol_bordure; }
QPushButton:pressed, QPushButton:checked { background: @bouton_secondaire_appuye_fond; border-color: @bouton_secondaire_appuye_bordure; }
QPushButton:disabled {
  background: @bouton_secondaire_desactive_fond; border-color: @bouton_secondaire_desactive_bordure;
  color: @bouton_secondaire_desactive_texte;
}
QPushButton:focus { border: 2px solid @accent; }

QPushButton[role="principal"] {
  background: @bouton_principal_normal_fond; border-color: @bouton_principal_normal_bordure;
  color: @bouton_principal_normal_texte; font-weight: 600;
}
QPushButton[role="principal"]:hover { background: @bouton_principal_survol_fond; border-color: @bouton_principal_survol_bordure; }
QPushButton[role="principal"]:pressed { background: @bouton_principal_appuye_fond; border-color: @bouton_principal_appuye_bordure; }
QPushButton[role="principal"]:disabled {
  background: @bouton_principal_desactive_fond; border-color: @bouton_principal_desactive_bordure;
  color: @bouton_principal_desactive_texte;
}
QPushButton[role="principal"]:focus { border: 2px solid @texte; }

QPushButton[role="discret"], QToolButton {
  background: @bouton_discret_normal_fond; border: 1px solid @bouton_discret_normal_bordure;
  color: @bouton_discret_normal_texte;
}
QToolButton { min-height: @px_bouton_compact; padding: 0 8px; border-radius: @px_rayon_bouton; font-size: @taille_bouton; }
QPushButton[role="discret"]:hover, QToolButton:hover {
  background: @bouton_discret_survol_fond; border-color: @bouton_discret_survol_bordure;
  color: @bouton_discret_survol_texte;
}
QPushButton[role="discret"]:pressed, QToolButton:pressed, QToolButton:checked {
  background: @bouton_discret_appuye_fond; border-color: @bouton_discret_appuye_bordure;
  color: @bouton_discret_appuye_texte;
}
QPushButton[role="discret"]:disabled, QToolButton:disabled { color: @bouton_discret_desactive_texte; }
QPushButton[role="discret"]:focus, QToolButton:focus { border: 2px solid @accent; }
QToolButton::menu-indicator { image: url(@icone_chevron_bas); width: 10px; subcontrol-position: right center; right: 4px; }
QToolButton[popupMode="1"], QToolButton[popupMode="2"] { padding-right: 18px; }

/* ------------------------------------------------------------- champs */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
  min-height: @px_champ; padding: 0 8px; border-radius: @px_rayon;
  background: @fond_champ; border: 1px solid @bordure_forte; color: @texte;
  selection-background-color: @fond_selection; selection-color: @texte;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 2px solid @accent; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
  color: @texte_discret; border-color: @bordure;
}
QComboBox { padding-right: 24px; }
QComboBox::drop-down { border: none; width: 22px; subcontrol-origin: padding; subcontrol-position: right center; }
QComboBox::down-arrow { image: url(@icone_chevron_bas); width: 10px; height: 10px; }
QComboBox QAbstractItemView {
  background: @fond_panneau; border: 1px solid @bordure_forte; outline: none;
  selection-background-color: @fond_selection; selection-color: @texte;
}
QSpinBox, QDoubleSpinBox { padding-right: 20px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {
  width: 18px; border: none; background: transparent; subcontrol-origin: border;
}
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position: bottom right; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(@icone_chevron_haut); width: 9px; height: 9px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(@icone_chevron_bas); width: 9px; height: 9px; }
QPlainTextEdit, QTextEdit {
  background: @fond_champ; border: 1px solid @bordure; border-radius: @px_rayon; color: @texte;
  selection-background-color: @fond_selection; selection-color: @texte;
}
QPlainTextEdit:focus, QTextEdit:focus { border-color: @accent; }
QPlainTextEdit[role="journal"] {
  background: @fond_champ; font-family: "@police_mono"; font-size: @taille_mono;
}
QPlainTextEdit[role="editeur"] {
  background: @fond_champ; font-family: "@police_mono"; font-size: @taille_texte;
}

QCheckBox, QRadioButton { spacing: 8px; }
QCheckBox::indicator, QRadioButton::indicator {
  width: 16px; height: 16px; background: @fond_champ; border: 1px solid @bordure_forte;
}
QCheckBox::indicator { border-radius: 2px; }
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked { background: @accent; border-color: @accent; image: url(@icone_coche); }
QRadioButton::indicator:checked { background: @accent; border-color: @accent; image: url(@icone_point); }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { border-color: @bordure; background: @fond; }
QCheckBox:disabled, QRadioButton:disabled { color: @texte_discret; }

QSlider::groove:horizontal { height: 4px; background: @bordure_forte; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }
QSlider::handle:horizontal {
  width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: @texte;
}
QProgressBar {
  background: @fond_champ; border: 1px solid @bordure; border-radius: @px_rayon;
  text-align: center; color: @texte; min-height: 16px;
}
QProgressBar::chunk { background: @accent; border-radius: 2px; }

/* ------------------------------------------------------------- listes et tableaux */
QListView, QTreeView {
  background: @fond_panneau; border: 1px solid @bordure; outline: none;
}
QListView::item, QTreeView::item { padding: 8px 14px 8px 11px; border-left: 3px solid transparent; color: @texte; }
QListView::item:hover, QTreeView::item:hover { background: @fond_survol; }
QListView::item:selected, QTreeView::item:selected {
  background: @fond_selection; border-left: 3px solid @accent; color: @texte;
}
QListView::item:disabled { color: @texte_discret; }

QTableView {
  background: @fond_panneau; border: 1px solid @bordure; gridline-color: @bordure;
  outline: none; selection-background-color: @fond_selection; selection-color: @texte;
}
QTableView::item { padding: 0 8px; border: none; }
QTableView::item:hover { background: @fond_survol; }
QTableView::item:selected { background: @fond_selection; color: @texte; }
QAbstractItemView QPushButton { min-height: 0; padding: 0 8px; margin: 3px 0; }
QHeaderView { background: @fond_survol; }
QHeaderView::section {
  background: @fond_survol; color: @texte_secondaire; font-size: @taille_secondaire;
  border: none; border-right: 1px solid @bordure; border-bottom: 1px solid @bordure;
  padding: 0 8px; min-height: @px_ligne_tableau;
}
QTableCornerButton::section { background: @fond_survol; border: none; }

/* ------------------------------------------------------------- onglets, menus, cadres */
QTabWidget::pane { border: 1px solid @bordure; border-radius: @px_rayon; top: -1px; background: @fond_panneau; }
QTabBar::tab {
  background: transparent; color: @texte_secondaire; font-size: @taille_bouton;
  padding: 6px 14px; border: none; border-bottom: 2px solid transparent;
}
QTabBar::tab:hover { color: @texte; }
QTabBar::tab:selected { color: @texte; border-bottom: 2px solid @accent; }

QMenu { background: @fond_panneau; border: 1px solid @bordure_forte; padding: 4px; }
QMenu::item { padding: 6px 24px 6px 12px; border-radius: @px_rayon; color: @texte; }
QMenu::item:selected { background: @fond_selection; }
QMenu::item:disabled { color: @texte_discret; }
QMenu::separator { height: 1px; background: @bordure; margin: 4px 8px; }
QMenu::indicator { width: 14px; height: 14px; margin-left: 4px; }
QMenu::indicator:checked { image: url(@icone_coche_accent); }

QGroupBox {
  border: 1px solid @bordure; border-radius: @px_rayon; margin-top: 18px;
  padding: 12px 12px 8px 12px;
}
QGroupBox::title {
  subcontrol-origin: margin; left: 4px; padding: 0 4px;
  color: @texte; font-size: @taille_titre_section; font-weight: @graisse_titre_section;
}
QSplitter::handle { background: @bordure; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }
QSplitter::handle:hover { background: @accent; }

/* ------------------------------------------------------------- barres de défilement */
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle:vertical { background: @bordure_forte; min-height: 32px; border-radius: 4px; margin: 2px; }
QScrollBar::handle:horizontal { background: @bordure_forte; min-width: 32px; border-radius: 4px; margin: 2px; }
QScrollBar::handle:hover { background: @texte_discret; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }

/* ------------------------------------------------------------- grille d'entrées */
QLabel[case] {
  min-width: @px_case_largeur; min-height: @px_case_hauteur; border-radius: @px_rayon;
  font-family: "@police_mono"; font-size: @taille_mono; qproperty-alignment: AlignCenter;
}
QLabel[case="repos"] { background: @case_repos_fond; border: 1px solid @case_repos_bordure; color: @case_repos_texte; }
QLabel[case="active"] { background: @case_active_fond; border: 1px solid @case_active_bordure; color: @case_active_texte; }
QLabel[case="change"] { background: @case_change_fond; border: 1px solid @case_change_bordure; color: @case_change_texte; }
QLabel[case][cible="true"] { border: 2px solid @accent; }

/* ------------------------------------------------------------- briques (briques.py) */
QToolButton[role="repli"] {
  border: none; background: transparent; min-height: 0; padding: 2px 0;
  color: @texte_secondaire; font-size: @taille_secondaire;
}
QToolButton[role="repli"]:hover, QToolButton[role="repli"]:checked { background: transparent; color: @texte; }
QToolButton[role="repli"]:focus { border: none; color: @accent; }
QFrame[role="diff"] { background: @fond_champ; border: 1px solid @bordure; border-radius: @px_rayon; }
QLabel[role="diff_tete"] {
  background: @fond_panneau; color: @texte_secondaire; font-size: @taille_secondaire;
  padding: 6px 12px; border: none; border-bottom: 1px solid @bordure;
}
QPlainTextEdit[role="diff"] {
  background: @fond_champ; border: none; font-family: "@police_mono"; font-size: @taille_mono;
}

/* ------------------------------------------------------------- coque (coque.py) */
QWidget#rail { background: @fond_rail; border-right: 1px solid @bordure; }
QToolButton[role="rail"] {
  border: none; border-left: 3px solid transparent; border-radius: 0; background: transparent;
  color: @texte_secondaire; font-size: @taille_groupe; padding: 10px 0 8px 0; min-height: 0;
}
QToolButton[role="rail"]:hover { background: @fond_survol; color: @texte; }
QToolButton[role="rail"]:checked { background: @fond_survol; color: @accent; border-left: 3px solid @accent; }
QToolButton[role="rail"]:focus { border: none; border-left: 3px solid @accent; }
QWidget#barre_haute { background: @fond_panneau; border-bottom: 1px solid @bordure; }
QWidget#pied { background: @fond_panneau; border-top: 1px solid @bordure; }
QToolButton[role="profil"] {
  background: @fond_champ; border: 1px solid @bordure_forte; border-radius: @px_rayon_bouton;
  min-height: @px_bouton; padding: 0 26px 0 10px; color: @texte; font-size: @taille_texte;
}
QToolButton[role="profil"]:hover { border-color: @accent; background: @fond_champ; }
QToolButton[role="profil"]:focus { border: 2px solid @accent; }
QToolButton[role="plus"] { font-size: 18px; padding: 0 8px; }
QToolButton[role="plus"]::menu-indicator { image: none; width: 0; }
QWidget#assistant, QWidget#assistant_replie { background: @fond_panneau; border-left: 1px solid @bordure; }
QWidget#assistant_tete { border-bottom: 1px solid @bordure; }
QWidget#assistant_bas { border-top: 1px solid @bordure; }
QScrollArea#assistant_messages, QWidget#assistant_fil { background: @fond_panneau; border: none; }
QFrame#bulle_utilisateur {
  background: @fond_bouton; border: 1px solid @bordure; border-radius: @px_rayon;
}
QFrame#proposition, QFrame#choix {
  background: @fond_champ; border: 1px solid @bordure; border-radius: @px_rayon;
}
QFrame#proposition QFrame[role="diff"] {
  border: none; border-bottom: 1px solid @bordure; border-radius: 0;
}
QFrame#proposition QLabel, QFrame#choix QLabel { background: transparent; }
QLabel[role="ok"] { color: @etat_ok; font-weight: 600; }
QFrame#bandeau_info { background: @fond_selection; border-bottom: 1px solid @accent; }
QFrame#bandeau_erreur { background: @diff_retrait_fond; border-bottom: 1px solid @etat_erreur; }
QFrame#bandeau_info QLabel, QFrame#bandeau_erreur QLabel { color: @texte; font-weight: 600; }

/* ------------------------------------------------------------- pages (panel/, gui/) */
QWidget#barre_page { background: @fond; border-bottom: 1px solid @bordure; }
QListView[role="cote"] { border: none; border-right: 1px solid @bordure; background: @fond_panneau; }
QFrame[role="elements"] { border: none; border-top: 1px solid @bordure; }
QFrame[role="element"] { border: none; border-bottom: 1px solid @bordure; border-left: 3px solid transparent; }
QFrame[role="element"][cible="true"] { border-left: 3px solid @accent; }
QLabel[role="element_nom"] { font-weight: 600; }
QFrame#encadre_erreur {
  background: @diff_retrait_fond; border: 1px solid @etat_erreur; border-radius: @px_rayon;
}
QFrame#encadre_erreur QLabel { background: transparent; }
QLabel[role="erreur_titre"] { font-weight: 600; color: @texte; }
QLabel[role="alerte"] { color: @etat_erreur; font-weight: 600; }
QToolButton[role="repli"][alerte="true"] { color: @etat_erreur; }
QGroupBox[role="section"] {
  border: none; border-radius: 0; margin-top: 24px; padding: 4px 0 0 0;
  font-size: @taille_titre_section; font-weight: @graisse_titre_section;
}
QGroupBox[role="section"]::title { subcontrol-origin: margin; left: 0; padding: 0; }
QFrame#bandeau_aide {
  background: @fond_panneau; border: 1px solid @bordure; border-left: 3px solid @accent;
  border-radius: @px_rayon;
}
QFrame#bandeau_aide QLabel { background: transparent; }
QFrame#encadre_attention {
  background: @attention_fond; border: 1px solid @etat_attente; border-radius: @px_rayon;
}
QFrame#encadre_attention QLabel { background: transparent; color: @attention_texte; }
QLabel[role="attention"] { color: @etat_attente; font-weight: 600; }
QWidget#etapes, QWidget#pied_dialogue { background: @fond_panneau; }
QWidget#etapes { border-bottom: 1px solid @bordure; }
QWidget#pied_dialogue { border-top: 1px solid @bordure; }
QFrame[role="etape"] { border: none; border-bottom: 3px solid transparent; }
QFrame[role="etape"][actif="true"] { border-bottom: 3px solid @accent; }
QLabel[role="etape_numero"] {
  min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px;
  border: 1px solid @texte_secondaire; border-radius: 10px; color: @texte_secondaire;
  font-size: @taille_secondaire;
}
QLabel[role="etape_nom"] { font-size: @taille_titre_section; color: @texte_secondaire; }
QLabel[role="etape_numero"][actif="true"] { border-color: @accent; color: @accent; font-weight: 600; }
QLabel[role="etape_nom"][actif="true"] { color: @accent; font-weight: 600; }
QFrame#zone_attente {
  background: @fond_champ; border: 1px solid @bordure; border-radius: @px_rayon;
}
QFrame#zone_attente QLabel, QFrame#zone_attente QRadioButton { background: transparent; }
QLabel[role="reconnu"] { font-size: 20px; font-weight: 600; }
QLabel[role="regle"] { font-weight: 600; }
QListView[role="resultats"] { border-radius: @px_rayon; }
QPushButton[role="segment"] {
  border-radius: 0; min-height: @px_bouton_compact; padding: 0 12px; color: @texte_secondaire;
}
QPushButton[role="segment"][bord="gauche"] {
  border-top-left-radius: @px_rayon_bouton; border-bottom-left-radius: @px_rayon_bouton;
}
QPushButton[role="segment"][bord="droite"] {
  border-top-right-radius: @px_rayon_bouton; border-bottom-right-radius: @px_rayon_bouton;
  border-left: none;
}
QPushButton[role="segment"]:checked {
  background: @accent; border-color: @accent; color: @texte_sur_accent; font-weight: 600;
}
QTableView[role="pleine_page"] { border: none; background: @fond; }
QTableView[role="pleine_page"]::item { border-bottom: 1px solid @bordure; }
QTableView[role="pleine_page"] QHeaderView::section { border-right: none; }
QListView[role="journal"] {
  background: @fond_champ; border: 1px solid @bordure; border-radius: @px_rayon;
  font-family: "@police_mono"; font-size: @taille_mono;
}
QListView[role="journal"]::item { padding: 1px 8px; border: none; }
QListView[role="journal"]::item:selected { border: none; }
QPushButton[role="sortie"] {
  min-height: 0; padding: 0; font-family: "@police_mono"; font-size: @taille_mono;
  background: @case_repos_fond; border: 1px solid @case_repos_bordure; color: @case_repos_texte;
}
QPushButton[role="sortie"][allumee="true"] {
  background: @case_active_fond; border-color: @case_active_bordure; color: @case_active_texte;
  font-weight: 600;
}
QPushButton[role="sortie"]:disabled { color: @texte_discret; border-color: @bordure; }
QPushButton[role="voyant"]:checked {
  background: @case_active_fond; border-color: @case_active_bordure; color: @case_active_texte;
  font-weight: 600;
}
QPushButton[role="voyant"][teinte="attente"]:checked {
  background: @case_change_fond; border-color: @case_change_bordure; color: @case_change_texte;
}
QPushButton[role="voyant"][teinte="erreur"]:checked {
  background: @diff_retrait_fond; border-color: @etat_erreur; color: @diff_retrait_texte;
}
QLabel[voyant] {
  border-radius: @px_rayon; padding: 4px 10px; font-size: @taille_bouton; min-height: 18px;
  qproperty-alignment: AlignCenter;
}
QLabel[voyant="off"] { background: @case_repos_fond; border: 1px solid @case_repos_bordure; color: @case_repos_texte; }
QLabel[voyant="on"] {
  background: @case_active_fond; border: 1px solid @case_active_bordure; color: @case_active_texte;
  font-weight: 600;
}
QLabel[voyant="alerte"] {
  background: @case_change_fond; border: 1px solid @case_change_bordure; color: @case_change_texte;
  font-weight: 600;
}
"""

# icônes SVG (24 × 24) : nom → (tracé, jeton de couleur, épaisseur ou None si plein)
ICONES = {
    "chevron_bas": ('<path d="M6 9l6 6 6-6"/>', "texte_secondaire", 2.2),
    "chevron_haut": ('<path d="M6 15l6-6 6 6"/>', "texte_secondaire", 2.2),
    "coche": ('<path d="M5 12.5l4.5 4.5L19 7.5"/>', "texte_sur_accent", 3),
    "coche_accent": ('<path d="M5 12.5l4.5 4.5L19 7.5"/>', "accent", 3),
    "point": ('<circle cx="12" cy="12" r="5"/>', "texte_sur_accent", None),
    "etincelle": ('<path d="M12 2.5l2.3 7.2 7.2 2.3-7.2 2.3-2.3 7.2-2.3-7.2-7.2-2.3 7.2-2.3z"/>',
                  "accent", None),
}

# icônes du rail (pages) : au repos en texte secondaire, page affichée en accent
RAIL = {
    "profil": '<path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 15.5h6M9 8.5h2"/>',
    "simulateur": '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/>',
    "cartes": ('<rect x="7" y="7" width="10" height="10" rx="1"/>'
               '<path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>'),
    "peripheriques": ('<circle cx="12" cy="19.5" r="1.8"/><path d="M12 17.7V4.5M9.8 6.7L12 4.5l2.2 2.2'
                      'M12 14.5l-4.5-3V9M12 12.5l4.5-3V7.5"/><circle cx="7.5" cy="8" r="1.2"/>'
                      '<path d="M15.3 5.3h2.4v2.4h-2.4z"/>'),
}
for _nom, _trace in RAIL.items():
    ICONES[f"rail_{_nom}"] = (_trace, "texte_secondaire", 1.8)
    ICONES[f"rail_{_nom}_actif"] = (_trace, "accent", 1.8)


def _svg(trace, couleur, epaisseur):
    if epaisseur is None:
        dessin = f'fill="{couleur}"'
    else:
        dessin = (f'fill="none" stroke="{couleur}" stroke-width="{epaisseur}" '
                  'stroke-linecap="round" stroke-linejoin="round"')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
            f'viewBox="0 0 24 24" {dessin}>{trace}</svg>\n')


def icones(theme, dossier):
    """Écrit les icônes du thème dans `dossier` (si elles ont changé) ; nom → chemin."""
    dossier = Path(dossier) / theme
    dossier.mkdir(parents=True, exist_ok=True)
    couleurs = jetons.COULEURS[theme]
    chemins = {}
    for nom, (trace, jeton, epaisseur) in ICONES.items():
        f = dossier / f"{nom}.svg"
        texte = _svg(trace, couleurs[jeton], epaisseur)
        if not f.is_file() or f.read_text(encoding="utf-8") != texte:
            f.write_text(texte, encoding="utf-8")
        chemins[nom] = f.as_posix()
    return chemins


def rendre(theme, dossier_icones):
    """La feuille de style du thème. Lève KeyError si le gabarit cite un jeton inconnu."""
    v = jetons.valeurs(theme)
    v.update({f"icone_{nom}": chemin for nom, chemin in icones(theme, dossier_icones).items()})
    return JETON.sub(lambda m: v[m.group(1)], GABARIT)
