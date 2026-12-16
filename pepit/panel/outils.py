"""Petits outils communs aux widgets de la page Simulateur : styles, titres, section
virtuelle repliable, noms de commandes lisibles."""

from PySide6.QtWidgets import QGroupBox, QLabel, QVBoxLayout, QWidget

from ..langues import tr


LCD = ("background:#111; color:#ffb000; font-family:monospace; font-size:56px;"
       " font-weight:bold; padding:6px 18px; border:2px solid #444; border-radius:6px;")
POS_ON = "background:#2e9e44; color:white; font-weight:bold; padding:6px 14px; border-radius:4px;"
POS_OFF = "background:#3a3f47; color:#9aa; padding:6px 14px; border-radius:4px;"


def virtual_section(parent_layout):
    """Section « Commandes virtuelles » repliable, fermée par défaut ; retourne son layout."""
    box = QGroupBox(tr("Commandes virtuelles (remplacent le matériel)"))
    box.setCheckable(True)
    box.setChecked(False)
    outer = QVBoxLayout(box)
    inner = QWidget()
    inner.setVisible(False)
    box.toggled.connect(inner.setVisible)
    outer.addWidget(inner)
    parent_layout.addWidget(box)
    return QVBoxLayout(inner)


def readable(command):
    """« laminar/B738/autopilot/lvl_chg_press » → « LVL CHG » ; plusieurs commandes
    (une liste) → « LANDING 01 LIGHT ON + LANDING 02 LIGHT ON »."""
    if isinstance(command, (list, tuple)):
        return " + ".join(readable(c) for c in command if c)
    name = command.rsplit("/", 1)[-1]
    for suffix in ("_press", "_toggle"):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
    return name.replace("_", " ").upper()


def _titled(widget, ctrl):
    lay = QVBoxLayout(widget)
    title = QLabel(f"<b>{ctrl.name}</b> <span style='color:#888'>— {ctrl.describe()}</span>")
    title.setWordWrap(True)
    lay.addWidget(title)
    return lay
