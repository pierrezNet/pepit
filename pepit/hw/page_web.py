"""Écran en réseau : une page web que Pepit sert sur le réseau local, affichée en plein
écran par une tablette (ou tout navigateur). Pepit y publie l'image d'un instrument
(PNG, dessinée par la page Simulateur) ; la page la remplace à chaque changement.

La page n'utilise que du JavaScript ancien (XMLHttpRequest, pas de websocket) : elle
marche sur une vieille tablette Android. Elle attend une nouvelle image par une requête
longue (`/version?apres=N` répond dès que l'image N+1 est publiée, ou au bout de
ATTENTE s), et donne la taille de son écran en pixels : l'image est dessinée à cette
taille, sans mise à l'échelle par le navigateur.

Sans Qt : testable seul. Lecture seule pour le réseau (rien n'est reçu de la tablette
que sa taille d'écran).
"""

import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DEFAULT_PORT = 8093          # 8086 : API web d'X-Plane, 8092 : IOCP
ATTENTE = 20.0               # s : durée d'une requête longue sans nouvelle image
VUE_RECENTE = 45.0           # s : une tablette vue depuis moins longtemps est « connectée »
TAILLE_MAX = 8000            # px : taille d'écran annoncée acceptée

PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<meta name="mobile-web-app-capable" content="yes">
<title>Pepit</title>
<style>
html, body { margin: 0; padding: 0; background: #000; width: 100%; height: 100%; overflow: hidden; }
img { position: absolute; left: 0; top: 0; width: 100%; height: 100%; }
#msg { position: absolute; left: 0; right: 0; top: 45%; color: #555; font: 16px sans-serif;
       text-align: center; }
</style></head>
<body>
<div id="msg">Pepit : en attente de l'image…</div>
<img id="a" style="visibility:hidden"><img id="b" style="visibility:hidden">
<script>
var version = -1, actuelle = 0;
var images = [document.getElementById('a'), document.getElementById('b')];
function taille() {
  var r = window.devicePixelRatio || 1;
  return Math.round(window.innerWidth * r) + 'x' + Math.round(window.innerHeight * r);
}
function plusTard() { setTimeout(attendre, 2000); }
function attendre() {
  var x = new XMLHttpRequest();
  x.open('GET', '/version?apres=' + version + '&ecran=' + taille() + '&t=' + new Date().getTime(), true);
  x.onreadystatechange = function () {
    if (x.readyState !== 4) return;
    if (x.status !== 200) { plusTard(); return; }
    var n = parseInt(x.responseText, 10);
    if (n !== version && n >= 0) charger(n); else attendre();
  };
  x.send();
}
function charger(n) {
  var autre = images[1 - actuelle];
  autre.onload = function () {
    autre.style.visibility = 'visible';
    images[actuelle].style.visibility = 'hidden';
    actuelle = 1 - actuelle;
    version = n;
    document.getElementById('msg').style.display = 'none';
    attendre();
  };
  autre.onerror = plusTard;
  autre.src = '/image?v=' + n;
}
document.body.onclick = function () {   // un toucher : plein écran, si le navigateur sait
  var e = document.documentElement;
  var f = e.requestFullscreen || e.webkitRequestFullscreen || e.webkitRequestFullScreen;
  if (f) f.call(e);
};
attendre();
</script>
</body></html>
"""


def adresse_locale():
    """Adresse du PC sur le réseau local (pour l'afficher) ; aucun paquet n'est envoyé."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class PageWeb:
    def __init__(self, port=DEFAULT_PORT, hote="0.0.0.0"):
        self.port = port
        self.hote = hote
        self.version = 0              # 0 : pas encore d'image
        self.image = b""
        self.taille = None            # (largeur, hauteur) en px annoncée par la tablette
        self.vus = {}                 # adresse -> (heure, taille)
        self._cond = threading.Condition()
        self._serveur = None

    # --- côté Pepit
    def publier(self, png):
        with self._cond:
            self.image = bytes(png)
            self.version += 1
            self._cond.notify_all()

    def clients(self, maintenant=None):
        """Tablettes vues récemment : [(adresse, (largeur, hauteur) ou None)]."""
        maintenant = time.monotonic() if maintenant is None else maintenant
        with self._cond:
            return sorted((ip, t) for ip, (vu, t) in self.vus.items()
                          if maintenant - vu < VUE_RECENTE)

    def adresse(self):
        return f"http://{adresse_locale()}:{self.port}/"

    def start(self):
        page = self

        class Requete(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def _repondre(self, corps, type_, code=200):
                self.send_response(code)
                self.send_header("Content-Type", type_)
                self.send_header("Content-Length", str(len(corps)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(corps)

            def do_GET(self):
                url = urlparse(self.path)
                q = parse_qs(url.query)
                if url.path == "/":
                    self._repondre(PAGE.encode(), "text/html; charset=utf-8")
                elif url.path == "/version":
                    taille = lire_taille(q.get("ecran", [""])[0])
                    try:
                        apres = int(q.get("apres", ["-1"])[0])
                    except ValueError:
                        apres = -1
                    self._repondre(str(page._attendre(self.client_address[0], taille, apres)).encode(),
                                   "text/plain")
                elif url.path == "/image":
                    with page._cond:
                        image = page.image
                    if image:
                        self._repondre(image, "image/png")
                    else:
                        self._repondre(b"pas d'image", "text/plain", 404)
                else:
                    self._repondre(b"inconnu", "text/plain", 404)

        self._serveur = ThreadingHTTPServer((self.hote, self.port), Requete)
        self._serveur.daemon_threads = True
        threading.Thread(target=self._serveur.serve_forever, name="page web", daemon=True).start()
        return self

    def _attendre(self, ip, taille, apres, attente=ATTENTE):
        with self._cond:
            self.vus[ip] = (time.monotonic(), taille)
            if taille is not None:
                self.taille = taille
            fin = time.monotonic() + attente
            # attend une image plus récente que celle de la tablette ; une tablette en avance
            # (Pepit redémarré, son compteur repart de 1) reçoit tout de suite l'image du jour
            while self.version == apres or self.version == 0:
                reste = fin - time.monotonic()
                if reste <= 0:
                    break
                self._cond.wait(reste)
            return self.version if self.version else -1

    def stop(self):
        if self._serveur is not None:
            self._serveur.shutdown()
            self._serveur.server_close()
            self._serveur = None
        with self._cond:
            self._cond.notify_all()


def lire_taille(texte):
    """« 800x1280 » → (800, 1280) ; None si illisible ou hors limites."""
    try:
        l, h = (int(x) for x in str(texte).lower().split("x"))
    except ValueError:
        return None
    if 0 < l <= TAILLE_MAX and 0 < h <= TAILLE_MAX:
        return l, h
    return None
