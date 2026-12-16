"""Ce qui est propre aux cartes Pepit (Nano, D1 mini) : programme, console série, écran."""

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton,
                               QVBoxLayout, QWidget)

from ... import langues
from ...hw import nano
from ...langues import N_, tr
from ..journal import Journal


class VueNano:
    # ------------------------------------------------------------------ programme du Nano
    def _build_programme(self):
        box = QGroupBox(tr("Programme de la carte"))
        lay = QHBoxLayout(box)
        self.programme_etat = QLabel()
        self.programme_etat.setWordWrap(True)
        lay.addWidget(self.programme_etat, 1)
        bouton = QPushButton(tr("Programmer cette carte…"))
        bouton.setToolTip(tr("Téléverse le programme générique Pepit fourni avec cette version"))
        bouton.clicked.connect(self._programmer)
        lay.addWidget(bouton)
        self._programme_version()
        return box

    def _programme_version(self):
        from ...hw import programmer
        accueil = getattr(self.card, "nano", None) or {}
        carte, fournie = accueil.get("version"), programmer.version_fournie()
        if carte is None:
            texte = tr("Version du programme : en attente de la présentation de la carte.")
        elif programmer.plus_ancienne(carte, fournie):
            texte = tr("<b>Version {carte}</b> : Pepit fournit la version {fournie}."
                       " Mettez la carte à jour.").format(carte=carte, fournie=fournie)
        else:
            texte = tr("Version {carte} : à jour.").format(carte=carte)
        self.programme_etat.setText(texte)

    def _programmer(self):
        from ..programmer_dialog import ProgrammerDialog
        accueil = getattr(self.card, "nano", None) or {}
        dialogue = ProgrammerDialog(self.detected.info.path, self.hub, self.carte,
                                    accueil.get("version"), self,
                                    vid_pid=self.detected.info.vid_pid)
        dialogue.exec()

    # ------------------------------------------------------------------ console série
    def _build_console(self):
        """Lignes échangées avec la carte (programme générique), et une ligne à lui envoyer :
        pour comprendre ce qu'elle dit (« ? » : se présenter)."""
        box = QGroupBox(tr("Console série"))
        lay = QVBoxLayout(box)
        self.console = Journal(max_lignes=200, heure=True, en_bas=True, hauteur=140,
                               monospace=True)
        lay.addWidget(self.console)
        ligne = QHBoxLayout()
        self.console_etat = QCheckBox(tr("Montrer chaque « E » (état des entrées)"))
        self.console_etat.setToolTip(tr("Sans cette case, seuls les « E » qui changent"
                                        " s'affichent"))
        ligne.addWidget(self.console_etat)
        ligne.addStretch()
        lay.addLayout(ligne)
        envoi = QHBoxLayout()
        self.console_saisie = QLineEdit()
        self.console_saisie.setPlaceholderText(tr("ligne à envoyer (« ? » : se présenter)"))
        self.console_saisie.returnPressed.connect(self._console_envoyer)
        envoi.addWidget(self.console_saisie, 1)
        bouton = QPushButton(tr("Envoyer"))
        bouton.clicked.connect(self._console_envoyer)
        envoi.addWidget(bouton)
        lay.addLayout(envoi)
        self._console_dernier_e = None
        return box

    def _console_ajouter(self, texte):
        self.console.ajouter(texte)

    def _console_recue(self, ligne):
        if ligne.startswith("E ") and not self.console_etat.isChecked():
            if ligne == self._console_dernier_e:
                return                               # « E » répété chaque seconde
            self._console_dernier_e = ligne
        self._console_ajouter(f"← {ligne}")

    def _console_envoyer(self):
        texte = self.console_saisie.text()
        if not texte:
            return
        self._write(texte.encode("ascii", "replace") + b"\n")
        self._console_ajouter(f"→ {texte}")
        self.console_saisie.clear()

    # ------------------------------------------------------------------ écran du Nano
    # écrans pilotés en direct : broches nommées comme sur l'écran (et leur rôle)
    NOMS_BROCHES = {"hd44780": {"rs": "RS (4)", "e": "E (6)", "d4": "DB4 (11)", "d5": "DB5 (12)",
                                "d6": "DB6 (13)", "d7": "DB7 (14)"},
                    "st7920": {"rs": N_("RS (4) : sélection"), "rw": N_("R/W (5) : données"),
                               "e": N_("E (6) : horloge")}}

    def _build_ecran(self):
        """Écran d'un Nano Pepit : LCD 16 × 2 à module I2C (trouvé tout seul), LCD 16 × 2
        en direct (RS, E, DB4 à DB7) ou 12864 en série (RS, R/W, E ; PSB à la masse). Les
        broches choisies ici sont gardées dans config/nano.yaml pour cette prise USB."""
        box = QGroupBox(tr("Écran"))
        lay = QVBoxLayout(box)
        self.ecran_etat = QLabel()
        self.ecran_etat.setWordWrap(True)
        lay.addWidget(self.ecran_etat)
        port = self.detected.info.usb_port
        enregistre = nano.charger_ecrans().get(port)
        sorties = nano.SORTIES.get(self.carte, nano.SORTIES["nano"])
        ordre = (list(nano.BROCHES_D1MINI) if self.carte == "d1mini" else sorted(sorties))
        self.ecran_modes = {
            "i2c": QRadioButton(tr("LCD 16 × 2 à module I2C au dos (4 fils : trouvé tout seul)")),
            "hd44780": QRadioButton(tr("LCD 16 × 2 en direct, 16 broches (R/W à la masse)")),
            "st7920": QRadioButton(tr("Graphique 12864 (ST7920), 20 broches, en série"
                                      " (PSB à la masse)"))}
        groupe = QButtonGroup(box)
        self.ecran_choix, self.ecran_grilles = {}, {}
        for mode, bouton in self.ecran_modes.items():
            groupe.addButton(bouton)
            lay.addWidget(bouton)
            if mode == "i2c":
                continue
            defaut = (nano.ST7920_DEFAUT if mode == "st7920" else nano.ECRAN_DEFAUT)
            valeurs = (enregistre if enregistre and nano.type_ecran(enregistre) == mode
                       else defaut.get(self.carte, defaut["nano"]))
            cadre = QWidget()
            grille = QGridLayout(cadre)
            grille.setContentsMargins(24, 0, 0, 0)
            self.ecran_choix[mode] = {}
            for k, cle in enumerate(nano.TYPES_ECRAN[mode]):
                combo = QComboBox()
                for n in ordre:
                    if n in sorties:
                        combo.addItem(nano.nom_broche(n, self.carte), n)
                try:
                    combo.setCurrentIndex(combo.findData(nano.numero_broche(valeurs[cle],
                                                                            self.carte)))
                except (KeyError, ValueError):
                    pass
                grille.addWidget(QLabel(langues.tr(self.NOMS_BROCHES[mode][cle])), k // 3 * 2, k % 3)
                grille.addWidget(combo, k // 3 * 2 + 1, k % 3)
                self.ecran_choix[mode][cle] = combo
            lay.addWidget(cadre)
            self.ecran_grilles[mode] = cadre
            bouton.toggled.connect(lambda _on=False: self._ecran_mode())
        self.ecran_bouton = QPushButton(tr("Essayer et enregistrer"))
        self.ecran_bouton.setToolTip(tr("Envoie ce câblage à la carte, qui écrit un essai sur"
                                        " l'écran, et le garde pour la carte de la prise {port}"
                                        " (config/nano.yaml), pour tous les profils.")
                                     .format(port=port))
        self.ecran_bouton.clicked.connect(self._appliquer_ecran)
        lay.addWidget(self.ecran_bouton)
        sans_i2c = (getattr(self.card, "nano", None) or {}).get("ecran") == "aucun"
        mode = (nano.type_ecran(enregistre) if enregistre else
                "hd44780" if sans_i2c else "i2c")
        self.ecran_modes[mode].setChecked(True)
        self._ecran_mode()
        self._ecran_presentation()
        return box

    def _mode_ecran(self):
        return next(m for m, b in self.ecran_modes.items() if b.isChecked())

    def _ecran_presentation(self):
        accueil = getattr(self.card, "nano", None) or {}
        ecran = accueil.get("ecran", "")
        if ecran.startswith("i2c:"):
            texte = tr("Module I2C trouvé (adresse 0x{adresse}).").format(
                adresse=ecran[4:].upper())
        elif ecran in ("direct", "st7920"):
            texte = tr("Écran piloté en direct, broches reçues.")
        elif accueil:
            d1 = self.carte == "d1mini"
            texte = tr("Aucun module I2C trouvé (SDA sur {sda}, SCL sur {scl}). Choisissez le"
                       " type de l'écran et ses broches.").format(sda="D2" if d1 else "A4",
                                                                  scl="D1" if d1 else "A5")
        else:
            texte = tr("En attente de la présentation de la carte…")
        self.ecran_etat.setText(texte)

    def _ecran_mode(self):
        mode = self._mode_ecran()
        for m, cadre in self.ecran_grilles.items():
            cadre.setVisible(m == mode)

    def _appliquer_ecran(self):
        port = self.detected.info.usb_port
        mode = self._mode_ecran()
        if mode == "i2c":
            nano.enregistrer_ecran(port, None)
            self.ecran_etat.setText(tr("Module I2C : plus d'écran en direct pour cette carte."
                                       " Débranchez et rebranchez-la pour libérer les broches."))
            return
        spec = {cle: combo.currentText() for cle, combo in self.ecran_choix[mode].items()}
        if mode != "hd44780":
            spec["type"] = mode
        try:
            trame = nano.trame_ecran(spec, self.carte)
            nano.enregistrer_ecran(port, spec)
        except (ValueError, OSError) as e:
            self.ecran_etat.setText(tr("Impossible : {erreur}").format(erreur=e))
            return
        self._write(trame)
        essai = ["Pepit : ecran OK", " ".join(f"{k.upper()} {v}" for k, v in spec.items()
                                               if k != "type")[:16]]
        if mode == "st7920":
            essai += ["ligne 3", "ligne 4"]
        for n, texte in enumerate(essai):
            self._write(nano.trame_ligne(n, texte))
        self.ecran_etat.setText(tr("Envoyé… l'écran doit afficher « Pepit : ecran OK »."))
        self._log(tr("écran {mode} : {broches}").format(
            mode=mode, broches=", ".join(f"{k.upper()} {v}" for k, v in spec.items()
                                         if k != "type")))
