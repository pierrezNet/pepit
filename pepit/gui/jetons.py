"""Jetons de l'interface (direction A de la 0.9) : couleurs, textes, espacements, en deux
thèmes. Données pures, sans Qt : theme.py en tire la palette Qt, qss.py la feuille de style.

Source : archives/claude-design/pepit-fondations.md (les noms y ont des tirets :
`fond-panneau` s'écrit ici fond_panneau).
"""

SOMBRE, CLAIR = "sombre", "clair"

COULEURS = {
    SOMBRE: {
        "fond": "#101318",             # fond de la fenêtre
        "fond_rail": "#0b0e12",        # rail et zones en retrait
        "fond_panneau": "#171b21",     # listes, barres, panneaux
        "fond_champ": "#0b0d10",       # champs, afficheurs, journal
        "fond_bouton": "#232933",      # bouton secondaire, case au repos
        "fond_survol": "#1d222a",      # survol d'une ligne ou d'un bouton discret
        "fond_selection": "#2a2540",   # ligne sélectionnée
        "bordure": "#2a303a",          # filets et contours
        "bordure_forte": "#3a4250",    # contour des boutons et des champs
        "texte": "#e8ebf0",
        "texte_secondaire": "#a1aab8",  # descriptions, sous-titres
        "texte_discret": "#7a8494",    # légendes, aides (jamais sur fond_selection)
        "accent": "#a78bfa",           # bouton principal, sélection, focus, assistant
        "texte_sur_accent": "#14101f",
        "etat_ok": "#3fb950",          # connecté, accessible
        "etat_pilote": "#4c8dff",      # piloté par le cockpit
        "etat_lu": "#7fd0ff",          # lu par le cockpit
        "etat_attente": "#e3a008",     # en attente, accès partiel
        "etat_erreur": "#f0524f",      # erreur, non trouvé, refusé
        "etat_debranche": "#6b7380",   # débranché
        "fond_afficheur": "#0b0d10",   # fenêtre des afficheurs (toujours sombre)
        "afficheur_chiffres": "#f2b01e",
        "diff_ajout_fond": "#16301f", "diff_ajout_texte": "#9be3ad",
        "diff_retrait_fond": "#3a1d1f", "diff_retrait_texte": "#ffb4b0",
        "attention_fond": "#2b2210", "attention_texte": "#f2c25b",   # encadré « attention »
    },
    CLAIR: {
        "fond": "#f3f4f6",
        "fond_rail": "#e6e8ec",
        "fond_panneau": "#ffffff",
        "fond_champ": "#eef0f3",
        "fond_bouton": "#e9ecf0",
        "fond_survol": "#e1e4e9",
        "fond_selection": "#e4ddfb",
        "bordure": "#cdd2da",
        "bordure_forte": "#aab1bd",
        "texte": "#181c22",
        "texte_secondaire": "#4a5260",
        "texte_discret": "#5f6876",
        "accent": "#6a4bd6",
        "texte_sur_accent": "#ffffff",
        "etat_ok": "#1a7f37",
        "etat_pilote": "#1d5fd0",
        "etat_lu": "#0b7fa8",
        "etat_attente": "#a15c00",
        "etat_erreur": "#c62828",
        "etat_debranche": "#7a8493",
        "fond_afficheur": "#0b0d10",
        "afficheur_chiffres": "#f2b01e",
        "diff_ajout_fond": "#dcf3e3", "diff_ajout_texte": "#14532d",
        "diff_retrait_fond": "#fbe0df", "diff_retrait_texte": "#7f1d1d",
        "attention_fond": "#fdf0d5", "attention_texte": "#5c3500",
    },
}

# boutons : (rôle, état) → (fond, bordure, texte) ; rôles : principal, secondaire, discret
ROLES_BOUTON = ("principal", "secondaire", "discret")
ETATS_BOUTON = ("normal", "survol", "appuye", "desactive")
_T = "transparent"
BOUTONS = {
    SOMBRE: {
        ("principal", "normal"): ("#a78bfa", "#a78bfa", "#14101f"),
        ("principal", "survol"): ("#b9a3fb", "#b9a3fb", "#14101f"),
        ("principal", "appuye"): ("#8f6df0", "#8f6df0", "#14101f"),
        ("principal", "desactive"): ("#3a3550", "#3a3550", "#7a7690"),
        ("secondaire", "normal"): ("#232933", "#3a4250", "#e8ebf0"),
        ("secondaire", "survol"): ("#2b3340", "#4a5466", "#e8ebf0"),
        ("secondaire", "appuye"): ("#1a1f27", "#3a4250", "#e8ebf0"),
        ("secondaire", "desactive"): ("#1a1e25", "#262c35", "#5f6978"),
        ("discret", "normal"): (_T, _T, "#a1aab8"),
        ("discret", "survol"): ("#1d222a", "#1d222a", "#e8ebf0"),
        ("discret", "appuye"): ("#232933", "#232933", "#e8ebf0"),
        ("discret", "desactive"): (_T, _T, "#525b69"),
    },
    CLAIR: {
        ("principal", "normal"): ("#6a4bd6", "#6a4bd6", "#ffffff"),
        ("principal", "survol"): ("#7a5fe0", "#7a5fe0", "#ffffff"),
        ("principal", "appuye"): ("#5a3dbd", "#5a3dbd", "#ffffff"),
        ("principal", "desactive"): ("#cfc6f0", "#cfc6f0", "#7d7699"),
        ("secondaire", "normal"): ("#e9ecf0", "#aab1bd", "#181c22"),
        ("secondaire", "survol"): ("#dde1e7", "#9aa2af", "#181c22"),
        ("secondaire", "appuye"): ("#d0d5dc", "#9aa2af", "#181c22"),
        ("secondaire", "desactive"): ("#f0f2f5", "#dde1e7", "#8b93a0"),
        ("discret", "normal"): (_T, _T, "#4a5260"),
        ("discret", "survol"): ("#e1e4e9", "#e1e4e9", "#181c22"),
        ("discret", "appuye"): ("#d0d5dc", "#d0d5dc", "#181c22"),
        ("discret", "desactive"): (_T, _T, "#9aa2af"),
    },
}

# cases de la grille d'entrées : état → (fond, bordure, texte) ; « ciblée » = contour accent
ETATS_CASE = ("repos", "active", "change")
CASES = {
    SOMBRE: {"repos": ("#1d222a", "#2a303a", "#a1aab8"),
             "active": ("#1c3a29", "#3fb950", "#9be3ad"),       # hors repos (allumée)
             "change": ("#3a2d0c", "#e3a008", "#f6c85f")},      # vient de changer
    CLAIR: {"repos": ("#e9ecf0", "#cdd2da", "#4a5260"),
            "active": ("#d9f0e1", "#1a7f37", "#14532d"),
            "change": ("#fbeccd", "#a15c00", "#5c3500")},
}

# textes : (taille en px, graisse)
POLICE, POLICE_MONO = "Ubuntu", "Ubuntu Mono"
TEXTES = {
    "titre_page": (20, 600), "titre_section": (15, 600), "texte": (14, 400),
    "bouton": (13, 400), "secondaire": (12, 400), "groupe": (11, 400),
    "mono": (12, 400), "chiffres_afficheur": (24, 700),
}

# espacements et formes (px)
ESPACES = {
    "unite": 4, "marge_panneau": 16, "entre_blocs": 12, "entre_sections": 16,
    "grille": 8, "rayon": 3, "rayon_bouton": 4, "barre_selection": 3, "focus": 2,
    "bouton": 30, "bouton_compact": 24, "champ": 28, "recherche": 34,
    "ligne_tableau": 30, "ligne_liste": 44, "barre_haute": 48, "barre_page": 44,
    "pied": 30, "rail": 80, "assistant": 340, "assistant_replie": 40,
    "assistant_dialogue": 270, "entete_etapes": 58, "ligne_resultat": 35,
    "case_largeur": 30, "case_hauteur": 28,
    "afficheur": 170, "pastille": 10,
    "liste_gauche": 14, "liste_marge": 8, "groupe_dessus": 12, "groupe_dessous": 5,
}


def valeurs(theme):
    """Tous les jetons d'un thème à plat, pour le gabarit de la feuille de style :
    couleurs, puis bouton_<rôle>_<état>_<fond|bordure|texte>, case_<état>_<…>, et les
    tailles en px (texte_<nom>, <espace>)."""
    v = dict(COULEURS[theme])
    for (role, etat), triple in BOUTONS[theme].items():
        for partie, couleur in zip(("fond", "bordure", "texte"), triple):
            v[f"bouton_{role}_{etat}_{partie}"] = couleur
    for etat, triple in CASES[theme].items():
        for partie, couleur in zip(("fond", "bordure", "texte"), triple):
            v[f"case_{etat}_{partie}"] = couleur
    for nom, (taille, graisse) in TEXTES.items():
        v[f"taille_{nom}"] = f"{taille}px"
        v[f"graisse_{nom}"] = str(graisse)
    for nom, px in ESPACES.items():
        v[f"px_{nom}"] = f"{px}px"
    v["police"], v["police_mono"] = POLICE, POLICE_MONO
    return v


# ---------------------------------------------------------------- contraste (WCAG 2)
def _luminance(couleur):
    def canal(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(couleur[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a, b):
    """Rapport de contraste entre deux couleurs « #rrggbb » (1 à 21)."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)
