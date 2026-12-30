#!/bin/bash
# Installe Pepit pour l'utilisateur courant, sans git et sans sudo. Lisez-le avant de le
# lancer :
#
#   bash installer-pepit.sh                      dernière version publiée sur GitHub
#   bash installer-pepit.sh --archive FICHIER    une archive pepit-X.Y.Z.tar.gz déjà là
#
# Ce que fait ce script, et rien d'autre :
#   1. vérifie que Python 3.11 ou plus récent est là, avec son module venv ;
#   2. télécharge l'archive de la dernière version publiée (github.com/pierrezNet/pepit)
#      et vérifie son empreinte SHA-256 ;
#   3. l'extrait dans ~/.local/share/pepit/versions/X.Y.Z/ et crée l'environnement Python
#      ~/.local/share/pepit/venv (PySide6, PyYAML, esptool, anthropic : téléchargés par pip) ;
#   4. crée les lanceurs pepit, pepit-app, pepit-cartes, pepit-simulateur,
#      pepit-peripheriques dans ~/.local/bin et l'icône « Pepit » du menu d'Ubuntu.
# Vos réglages iront dans ~/Pepit (créé au premier lancement). Relancer ce script installe
# la dernière version ; Pepit sait aussi se mettre à jour lui-même.
# Désinstaller : rm -r ~/.local/share/pepit ~/.local/bin/pepit* \
#                      ~/.local/share/applications/pepit*.desktop   (~/Pepit est gardé)
set -euo pipefail

RACINE="${PEPIT_INSTALLATION:-$HOME/.local/share/pepit}"
ARCHIVE=""
if [ "${1:-}" = "--archive" ]; then
    ARCHIVE="$(realpath "${2:?--archive FICHIER}")"
fi

# 1. Python et venv
if ! command -v python3 >/dev/null; then
    echo "Python 3 est introuvable : sudo apt install python3 python3-venv" >&2
    exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    echo "Pepit demande Python 3.11 ou plus récent ($(python3 --version) trouvé)." >&2
    exit 1
fi
if ! python3 -c 'import ensurepip, venv' 2>/dev/null; then
    echo "Le module venv de Python manque : sudo apt install python3-venv" >&2
    echo "puis relancez : bash $0" >&2
    exit 1
fi

# 2 et 3. Télécharger, vérifier, extraire (Python seul : ni curl ni wget nécessaires)
mkdir -p "$RACINE/versions"
DOSSIER="$(ARCHIVE="$ARCHIVE" RACINE="$RACINE" python3 - <<'PY'
import hashlib, json, os, pathlib, shutil, sys, tarfile, tempfile, urllib.request

racine = pathlib.Path(os.environ["RACINE"])
archive = os.environ["ARCHIVE"]
agent = {"User-Agent": "Pepit-installation"}
with tempfile.TemporaryDirectory() as d:
    if not archive:
        req = urllib.request.Request(
            "https://api.github.com/repos/pierrezNet/pepit/releases/latest",
            headers=dict(agent, Accept="application/vnd.github+json"))
        with urllib.request.urlopen(req, timeout=15) as r:
            pub = json.load(r)
        version = pub["tag_name"].lstrip("v")
        asset = next(a for a in pub["assets"] if a["name"] == f"pepit-{version}.tar.gz")
        print(f"Pepit {version} : téléchargement…", file=sys.stderr)
        archive = os.path.join(d, "pepit.tar.gz")
        h = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(
                asset["browser_download_url"], headers=agent), timeout=120) as r, \
                open(archive, "wb") as f:
            while bloc := r.read(1 << 16):
                f.write(bloc)
                h.update(bloc)
        attendue = (asset.get("digest") or "").removeprefix("sha256:")
        if attendue and h.hexdigest() != attendue:
            sys.exit("archive abîmée : son empreinte SHA-256 ne correspond pas")
    tmp = pathlib.Path(tempfile.mkdtemp(dir=racine / "versions", prefix=".extraction-"))
    try:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(tmp, filter="data")
        (dossier,) = list(tmp.iterdir())
        version = dossier.name.removeprefix("pepit-")
        cible = racine / "versions" / version
        if cible.exists():
            shutil.rmtree(cible)
        dossier.rename(cible)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
print(cible)
PY
)"

if [ ! -x "$RACINE/venv/bin/python" ]; then
    echo "Environnement Python : $RACINE/venv"
    python3 -m venv "$RACINE/venv"
fi
"$RACINE/venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip

# 4. Dépendances, lanceurs, menu : fait par la version installée elle-même
PYTHONPATH="$DOSSIER" "$RACINE/venv/bin/python" -m pepit.maj finir "$DOSSIER"

cat <<FIN

Pepit est installé. Il est dans le menu d'Ubuntu (icône « Pepit » ; clic droit : les trois
pages), et en ligne de commande : pepit-cartes, pepit-simulateur, pepit-peripheriques (si
~/.local/bin n'est pas encore dans votre PATH, fermez puis rouvrez votre session).

Deux étapes facultatives, avec sudo, une seule fois :
  - l'accès aux cartes sans mot de passe (bouton « Autoriser » de la page Périphériques) :
      sudo $RACINE/courante/bin/pepit-installer
  - programmer un Arduino Nano depuis Pepit :
      sudo apt install avrdude

Vos réglages (profils d'avions, réglages des cartes) seront dans ~/Pepit.
FIN
