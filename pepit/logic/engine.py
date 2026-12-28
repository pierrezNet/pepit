"""Moteur : relie les cartes physiques aux instruments décrits dans la configuration.

Le cœur (`feed`, `poll`, `outputs`) n'accède pas au matériel : on peut le nourrir avec
une capture. `connect` / `step` gèrent les vraies cartes.

Sorties : une commande liée à un afficheur (`afficheur:`) ou à un voyant (`voyant:`) met à
jour l'état de sortie de sa carte ; les trames sont ensuite envoyées une à une, espacées
d'au moins WRITE_GAP (le MCP ignore les trames trop rapprochées). Une commande peut aussi
produire elle-même ses trames (`take_frames`, ex. l'indicateur DME).

Bus de jauges FDBUS : la carte initialise le bus d'elle-même (hw/device.py) ; le moteur
transmet la liste des modules trouvés aux jauges de la carte (`attach`), qui produisent
ensuite leurs trames de position. Une seule appli doit piloter le bus : fermer le banc
de test avant de lancer le panneau.
"""

import os
import queue
import time
from dataclasses import dataclass

from ..hw import mcp, nano, radio_airbus, usbfmc
from ..hw.cards import classify
from ..hw.hub import DeviceHub
from .. import langues
from ..langues import N_, tr

WRITE_GAP = 0.06
WRITE_GAPS = {"fdbus": 0.01,      # le bus de jauges accepte des trames rapprochées
              "nano_lcd": 0.01}  # Nano : une ligne d'écran, ~2 ms à 115200 bauds


@dataclass
class Change:
    instrument: str
    control: str
    value: object
    t: float


class Engine:
    def __init__(self, cockpit, hub=None):
        self.cockpit = cockpit
        # cartes partagées avec le banc : le concentrateur les ouvre, on s'y abonne
        self._own_hub = hub is None
        self.hub = hub if hub is not None else DeviceHub()
        self.cards = {}            # id -> Card (connectées)
        self._queues = {}          # id -> file d'événements de l'abonnement
        self.servers = {}          # port -> serveur IOCP, partagé par les cartes réseau de ce port
        self._iocp_port = {}       # id de carte IOCP -> port
        self.links = {}            # id de carte série -> hw.serial_link.SerialLink
        self.iocp_links = {}       # id de carte IOCP par USB -> hw.iocp_serie.IocpSerie
        self.pages = {}            # id de carte WEB -> hw.page_web.PageWeb (tablette)
        self._serial_retry = {}    # id de carte série -> heure du prochain essai (carte muette)
        self.radar = None          # radar météo d'X-Plane (sim/xplane_radar), à la demande
        # état de chaque carte, en français (journal, comparaisons, rapport de diagnostic) ;
        # etat_affiche() le traduit pour l'interface
        self.status = {cid: "non trouvée" for cid in cockpit.cards}
        self._affiches = {}        # état en français -> le même, traduit
        # état des sorties par carte (seul le protocole MCP est géré pour l'instant)
        makers = {"mcp": mcp.McpOutputs, "radio_airbus": radio_airbus.RadioOutputs,
                  "usbfmc": usbfmc.FmcOutputs}
        self.outputs = {cid: makers[classify(spec.product).out_protocol]()
                        for cid, spec in cockpit.cards.items()
                        if classify(spec.product).out_protocol in makers}
        self._pending = {cid: {} for cid in cockpit.cards}  # clé de trame -> trame, dans l'ordre
        self._last_write = {}
        self._gap = {cid: WRITE_GAPS.get(classify(spec.product).out_protocol, WRITE_GAP)
                     for cid, spec in cockpit.cards.items()}
        # simulateur : connecteur créé à la demande (connect_sim), abonnements par commande
        self.sim = None
        self.sim_connected = False
        self.web = None                   # API web d'X-Plane (datarefs texte des plugins)
        self._sim_listeners = {}          # dataref -> [commandes]
        self._web_refs = set()            # datarefs lus par l'API web plutôt que par l'UDP
        for inst in cockpit.instruments.values():
            for ctrl in inst.controls.values():
                for ref in ctrl.sim_datarefs():
                    self._sim_listeners.setdefault(ref, []).append(ctrl)
                for ref in ctrl.web_datarefs():
                    self._sim_listeners.setdefault(ref, []).append(ctrl)
                    self._web_refs.add(ref)

    # ------------------------------------------------------------ cœur, sans matériel
    def feed(self, card_id, raw_inputs, t, active_level):
        """Nouvel état brut des entrées d'une carte."""
        active = [int(v == active_level) for v in raw_inputs]
        ctrls = [c for inst in self.cockpit.instruments.values() if inst.card == card_id
                 for c in inst.controls.values()]
        # la commande des modes d'abord : un appui qui change de mode n'agit pas, en plus,
        # dans le nouveau mode (la commande qui s'y réveille reprend l'état présent)
        ctrls.sort(key=lambda c: c.type != "modes")
        for ctrl in ctrls:
            if not ctrl.en_service():
                ctrl._dort = True                       # autre mode : rien ne lui parvient
                continue
            if getattr(ctrl, "_dort", False):
                ctrl._dort = False
                ctrl.resync(active, t)
                continue
            ctrl.update(active, t)

    def key(self, card_id, code, t):
        """Touche reçue d'un clavier (testable sans matériel)."""
        for inst in self.cockpit.instruments.values():
            if inst.card == card_id:
                for ctrl in inst.controls.values():
                    if hasattr(ctrl, "on_key"):
                        ctrl.on_key(code, t)

    def axis(self, card_id, index, value, t):
        """Nouvelle position (0..1) d'un axe d'une carte (testable sans matériel)."""
        for inst in self.cockpit.instruments.values():
            if inst.card == card_id:
                for ctrl in inst.controls.values():
                    if hasattr(ctrl, "on_axis"):
                        ctrl.on_axis(index, value, t)

    def poll(self, t):
        changes = []
        for inst in self.cockpit.instruments.values():
            for name, ctrl in inst.controls.items():
                v = ctrl.poll(t)
                if v is not None:
                    changes.append(Change(inst.id, name, v, t))
                    self._apply_output(inst.card, ctrl, v)
                take = getattr(ctrl, "take_frames", None)   # commandes qui produisent leurs trames (DME)
                if take is not None:
                    pending = self._pending[inst.card]
                    for key, frame in take():
                        pending.pop(key, None)              # une trame plus récente passe en dernier
                        pending[key] = frame
        return changes

    def _apply_output(self, card_id, ctrl, value):
        out = self.outputs.get(card_id)
        if isinstance(out, radio_airbus.RadioOutputs) and hasattr(ctrl, "radio_display"):
            texts, leds = ctrl.radio_display()
            for name, text in texts.items():
                out.set_display(name, text)
            for name in radio_airbus.LEDS:
                out.set_led(name, bool(leds.get(name)))
            self._pending[card_id].update({"display": out.display_frame(), "leds": out.led_frame()})
            return
        if out is not None and hasattr(ctrl, "led_states"):    # commande qui gère plusieurs voyants
            for name, on in ctrl.led_states().items():
                out.set_led(name, on)
            self._pending[card_id]["leds"] = out.led_frame()
            return
        if out is None or (ctrl.display is None and ctrl.led is None):
            return
        if ctrl.display is not None:
            shown, dot = ctrl.shown(value)
            out.set_display(ctrl.display, shown, blank_leading=not ctrl.leading_zeros)
            if ctrl.display in mcp.DOTS:
                out.set_dot(ctrl.display, dot)
            p0, p1 = out.display_frames()
            self._pending[card_id].update({"page0": p0, "page1": p1})
        if ctrl.led is not None:
            out.set_led(ctrl.led, bool(value))
            self._pending[card_id]["leds"] = out.led_frame()

    def take_frame(self, card_id, now):
        """Prochaine trame à écrire sur la carte, ou None (rien à faire / trop tôt)."""
        pending = self._pending.get(card_id)
        if not pending or now - self._last_write.get(card_id, -1e9) < self._gap.get(card_id, WRITE_GAP):
            return None
        key = next(iter(pending))
        self._last_write[card_id] = now
        return pending.pop(key)

    def resend_all(self, card_id):
        """Remet toutes les sorties d'une carte en file (ex. après (re)connexion)."""
        self._pending[card_id].clear()                      # trames périmées
        accueil = getattr(self.cards.get(card_id), "nano", None) or {}
        for inst in self.cockpit.instruments.values():
            if inst.card == card_id:
                for ctrl in inst.controls.values():
                    if ctrl.type == "modes":                # LED : les broches selon la carte
                        ctrl.carte = accueil.get("carte") if accueil else None
                    if hasattr(ctrl, "restart"):
                        ctrl.restart(cold=True)             # le DME refait sa mise sous tension
        out = self.outputs.get(card_id)
        spec = self.cockpit.cards.get(card_id)
        card = self.cards.get(card_id)
        ecran = None
        if card is not None and card.type.protocol == "pepit_nano":
            ecran = (spec.ecran if spec is not None and spec.ecran else
                     nano.charger_ecrans().get(card.info.usb_port))
        accueil = getattr(card, "nano", None)
        if ecran and accueil:
            # Nano Pepit à écran en direct : ses broches d'abord, avant les lignes de texte
            # (pas avant sa présentation : les noms des broches dépendent de la carte, et
            # elle refait « ready » en se présentant)
            carte = accueil.get("carte", "nano")
            try:
                self._pending[card_id]["ecran"] = nano.trame_ecran(ecran, carte)
            except ValueError as e:
                self._etat(card_id, N_("connectée, écran impossible : {erreur}"), erreur=e)
        if isinstance(out, radio_airbus.RadioOutputs):
            self._pending[card_id].update({"display": out.display_frame(), "leds": out.led_frame()})
        elif isinstance(out, usbfmc.FmcOutputs):
            self._pending[card_id]["leds"] = out.led_frame()
        elif out is not None:
            p0, p1 = out.display_frames()
            self._pending[card_id].update({"page0": p0, "page1": p1, "leds": out.led_frame()})

    def bus_ready(self, card_id, modules):
        """Bus FDBUS initialisé : modules trouvés → jauges de la carte."""
        for inst in self.cockpit.instruments.values():
            if inst.card == card_id:
                for ctrl in inst.controls.values():
                    if hasattr(ctrl, "attach"):
                        ctrl.attach(modules)
        found = ", ".join(str(m.address) for m in modules)
        if found:
            self._etat(card_id, N_("connectée, modules {modules}"), modules=found)
        else:
            self._etat(card_id, N_("connectée, modules aucun"))

    def bus_failed(self, card_id, reason):
        for inst in self.cockpit.instruments.values():
            if inst.card == card_id:
                for ctrl in inst.controls.values():
                    if hasattr(ctrl, "bus_failed"):
                        ctrl.bus_failed(reason)
        self._etat(card_id, N_("connectée, initialisation du bus échouée : {raison}"),
                   raison=reason)

    def _controls(self):
        for inst in self.cockpit.instruments.values():
            yield from inst.controls.values()

    def sim_step(self, changed, connected, now):
        """Cœur de la liaison simulateur (testable sans réseau) : nouvelles valeurs, état
        de la connexion. Retourne les actions à transmettre."""
        if connected != self.sim_connected:
            self.sim_connected = connected
            for ctrl in self._controls():
                ctrl.sim_connected = connected
                if ctrl.display is not None:
                    ctrl._changed = True          # réafficher (blank_unless dépend de la liaison)
            if connected:
                for ctrl in self._controls():
                    ctrl.sim_sync()               # pousse la position des interrupteurs
        for ref, value in changed.items():
            for ctrl in self._sim_listeners.get(ref, ()):
                ctrl.on_sim(ref, value, now)
        actions = []
        for ctrl in self._controls():
            actions += ctrl.take_sim_actions()
        return actions

    def realigner(self):
        """« Réaligner le cockpit » : renvoyer au simulateur la position de tout le matériel
        (interrupteurs, leviers…), comme à la connexion. Les actions partent au prochain
        tour. Retourne False si le simulateur n'est pas là."""
        if not self.sim_connected:
            return False
        for ctrl in self._controls():
            ctrl.sim_sync()
        return True

    def connect_sim(self):
        """Ouvre la liaison X-Plane si la configuration en déclare une."""
        if self.cockpit.sim and self.sim is None:
            from ..sim.xplane import XPlane
            self.sim = XPlane(self.cockpit.sim["host"], self.cockpit.sim["port"])
            for ref in self._sim_listeners:
                if ref not in self._web_refs:
                    self.sim.subscribe(ref)
            if self._web_refs:
                from ..sim.xplane_web import XPlaneWeb
                self.web = XPlaneWeb(self.cockpit.sim["host"], self.cockpit.sim["web_port"])
                for ref in sorted(self._web_refs):
                    self.web.subscribe(ref)
                self.web.start()
            for i in range(8):                       # code OACI de l'avion chargé
                self.sim.subscribe(f"sim/aircraft/view/acf_ICAO[{i}]")
            radars = [c for c in self._controls() if getattr(c, "needs_radar", False)]
            if radars and self.radar is None:        # radar météo : flux RADR d'X-Plane
                from ..sim.xplane_radar import XPlaneRadar
                self.radar = XPlaneRadar(self.cockpit.sim["host"], self.cockpit.sim["port"],
                                         max(c.points for c in radars)).start()
                for c in radars:
                    c.attach_radar(self.radar)

    def changer_adresse(self, host, port):
        """X-Plane trouvé ailleurs (balise, réglage) : rouvre la liaison vers cette adresse,
        sans toucher aux cartes. Rend True si l'adresse a changé."""
        sim = self.cockpit.sim
        if not sim or (sim["host"], sim["port"]) == (host, port):
            return False
        sim["host"], sim["port"] = host, port
        for attr in ("radar", "sim", "web"):
            link = getattr(self, attr)
            if link is not None:
                link.close()
                setattr(self, attr, None)
        for c in self._controls():
            if getattr(c, "needs_radar", False):
                c.attach_radar(None)
        self.connect_sim()
        return True

    # ------------------------------------------------------------ état des cartes
    def _etat(self, cid, texte, **champs):
        """État d'une carte : `texte` (marqué N_) en français dans status, traduit pour
        l'interface (etat_affiche)."""
        self.status[cid] = francais = texte.format(**champs)
        self._affiches[francais] = langues.tr(texte).format(**champs)

    def _etat_perdue(self, cid, link):
        if link.error:
            self._etat(cid, N_("perdue : {erreur}"), erreur=link.error)
        else:
            self._etat(cid, N_("perdue : arrêt"))

    def _etat_variables(self, cid, link):
        wanted = ", ".join(str(v) for v in sorted(link.wanted))
        if wanted:
            self._etat(cid, N_("connectée ({chemin}, variables {variables})"), chemin=link.path,
                       variables=wanted)
        else:
            self._etat(cid, N_("connectée ({chemin}, variables aucune)"), chemin=link.path)

    def etat_affiche(self, statut):
        """Un état de status, dans la langue de l'interface."""
        return self._affiches.get(statut) or langues.tr(statut)

    @property
    def aircraft(self):
        """Code OACI de l'avion chargé dans X-Plane (« B738 »), ou chaîne vide."""
        if self.sim is None:
            return ""
        codes = [int(self.sim.values.get(f"sim/aircraft/view/acf_ICAO[{i}]", 0)) for i in range(8)]
        return "".join(chr(c) for c in codes if 32 < c < 127)

    # ------------------------------------------------------------ matériel
    def connect(self):
        """Ouvre les cartes déclarées (et la liaison X-Plane). Retourne {id: statut}."""
        self.connect_sim()
        present = self.hub.refresh()
        taken = set()
        for cid, spec in self.cockpit.cards.items():
            if classify(spec.product).protocol == "iocp":
                self._serve_iocp(cid, spec)
                continue
            if classify(spec.product).protocol == "serie":
                self._open_serial(cid, spec)
                continue
            if classify(spec.product).protocol == "iocp_serie":
                self._open_iocp_serie(cid, spec)
                continue
            if classify(spec.product).protocol == "web":
                self._serve_page(cid, spec)
                continue
            if classify(spec.product).protocol == "ecran_reseau":
                self._serve_ecran(cid, spec)
                continue
            if classify(spec.product).protocol == "ecran":     # dessiné par la page Simulateur
                self._etat(cid, N_("connectée (écran du PC, réglé dans la vue de"
                                   " l'instrument)"))
                continue
            if cid in self.cards:
                continue
            match = next((d for d in present
                          if d.info.product == spec.product
                          and (spec.usb_port is None or d.info.usb_port == spec.usb_port)
                          and (spec.usb is None or d.info.vid_pid == spec.usb)
                          and d.info.path not in taken), None)
            if match is None:
                self._etat(cid, N_("non trouvée"))
                continue
            taken.add(match.info.path)
            try:
                card = self.hub.open(match)
            except OSError as e:
                self._etat(cid, N_("erreur : {erreur}"), erreur=e)
                continue
            self.cards[cid] = card
            self._queues[cid] = card.listen()
            self.hub.claim(card, "cockpit")
            self.resend_all(cid)
            self._etat(cid, N_("connectée ({chemin}, port {prise})"), chemin=match.info.path,
                       prise=match.info.usb_port)
        return dict(self.status)

    def _serve_page(self, cid, spec):
        """Écran en réseau : on sert la page ; la tablette vient chercher l'image, que la
        page Simulateur dessine et publie (web_page)."""
        from ..hw.page_web import DEFAULT_PORT, PageWeb
        page = self.pages.get(cid)
        if page is None:
            port = DEFAULT_PORT if spec.tcp_port is None else spec.tcp_port
            try:
                page = self.pages[cid] = PageWeb(port).start()
            except OSError as e:
                self._etat(cid, N_("erreur : port {port} indisponible ({erreur})"), port=port,
                           erreur=e)
                return
        vus = page.clients()
        if vus:
            ip, taille = vus[-1]
            if taille:
                self._etat(cid, N_("connectée (tablette {ip}, écran {largeur} × {hauteur})"),
                           ip=ip, largeur=taille[0], hauteur=taille[1])
            else:
                self._etat(cid, N_("connectée (tablette {ip})"), ip=ip)
        else:
            self._etat(cid, N_("en attente de la tablette : ouvrir {adresse}"),
                       adresse=page.adresse())

    def _serve_ecran(self, cid, spec):
        """Carte écran ESP32 : on ouvre le serveur, la carte se connecte quand elle veut ; la
        page Simulateur dessine et publie l'image (web_page)."""
        from ..hw.ecran_reseau import DEFAULT_PORT, EcranReseau
        page = self.pages.get(cid)
        if page is None:
            port = DEFAULT_PORT if spec.tcp_port is None else spec.tcp_port
            try:
                page = self.pages[cid] = EcranReseau(port, **(spec.ecran or {})).start()
            except OSError as e:
                self._etat(cid, N_("erreur : port {port} indisponible ({erreur})"), port=port,
                           erreur=e)
                return
        vus = page.clients()
        if vus:
            ip, (largeur, hauteur) = vus[0]
            self._etat(cid, N_("connectée (carte {ip}, écran {largeur} × {hauteur})"), ip=ip,
                       largeur=largeur, hauteur=hauteur)
        else:
            self._etat(cid, N_("en attente de la carte (écran wifi, port {port})"),
                       port=page.port)

    # ------------------------------------------------------------ cartes hors USB HID
    LIAISONS = {"serie": N_("port série"), "iocp_serie": N_("IOCP par le câble USB"),
                "iocp": N_("IOCP en wifi"), "web": N_("tablette (réseau)"),
                "ecran": N_("écran du PC"), "ecran_reseau": N_("écran en wifi (ESP32)")}

    def relais(self):
        """Les cartes du profil que le cockpit relie lui-même (port série, IOCP, tablette,
        écran du PC) : la page Cartes ne peut pas les ouvrir, elle les montre ainsi.
        [{id, produit, liaison, etat, etat_affiche, details: [texte], instruments: [libellé],
        renvoyable}]"""
        out = []
        for cid, spec in self.cockpit.cards.items():
            proto = classify(spec.product).protocol
            if proto not in self.LIAISONS:
                continue
            details = []
            link = self.links.get(cid) or self.iocp_links.get(cid)
            if link is not None:
                details.append(tr("port {port}").format(port=getattr(link, "path", "?")))
                if getattr(link, "banner", ""):
                    details.append(tr("présentation : {presentation}").format(
                        presentation=link.banner))
                if hasattr(link, "envoyees"):
                    details.append(tr("trames envoyées {envoyees}, perdues {perdues}").format(
                        envoyees=link.envoyees, perdues=link.perdues))
                if getattr(link, "wanted", None):
                    details.append(tr("variables : {variables}").format(
                        variables=", ".join(sorted(map(str, link.wanted)))))
            if cid in self._iocp_port:
                port = self._iocp_port[cid]
                server = self.servers.get(port)
                details.append(tr("port TCP {port}").format(port=port))
                for ip, voulues in (server.client_list() if server else []):
                    details.append(tr("carte {ip}, variables : {variables}").format(
                        ip=ip, variables=", ".join(sorted(map(str, voulues))) or tr("aucune")))
            page = self.pages.get(cid)
            if page is not None:
                details.append(tr("adresse : {adresse}").format(adresse=page.adresse()))
            out.append({"id": cid, "produit": spec.product, "liaison": langues.tr(self.LIAISONS[proto]),
                        "etat": self.status.get(cid, ""),
                        "etat_affiche": self.etat_affiche(self.status.get(cid, "")),
                        "details": details,
                        "instruments": [i.label for i in self.cockpit.instruments.values()
                                        if i.card == cid],
                        "renvoyable": proto in ("serie", "iocp", "iocp_serie")})
        return out

    def renvoyer(self, cid):
        """Tout renvoyer à la carte `cid` (essai depuis la page Cartes) : l'image du radar,
        les valeurs d'un afficheur IOCP. Rend vrai si la carte est reliée."""
        link = self.links.get(cid)
        if link is not None and link.ready:
            link.restarted = True               # push_serial refait tout l'affichage
            return True
        cible = self.iocp_links.get(cid)
        if cible is None and cid in self._iocp_port:
            cible = self.servers.get(self._iocp_port[cid])
        if cible is not None:
            cible.renvoyer()
            return True
        return False

    def web_page(self, cid):
        """Page servie à la tablette (hw.page_web), ou liaison de la carte écran
        (hw.ecran_reseau), de la carte `cid` (None tant qu'elle n'est pas ouverte)."""
        return self.pages.get(cid)

    def _serve_iocp(self, cid, spec):
        """Carte réseau IOCP : on ouvre le serveur ; la carte se connecte quand elle veut."""
        from ..hw.iocp import DEFAULT_PORT, IocpServer
        port = DEFAULT_PORT if spec.tcp_port is None else spec.tcp_port
        server = self.servers.get(port)          # plusieurs cartes peuvent partager un port :
        if server is None:                       # chacune reçoit les variables qu'elle demande
            try:
                server = self.servers[port] = IocpServer(port).start()
            except OSError as e:
                self._etat(cid, N_("erreur : port {port} indisponible ({erreur})"), port=port,
                           erreur=e)
                return
        if cid not in self._iocp_port:
            self._iocp_port[cid] = port
            for ctrl in self._card_controls(cid):          # tout renvoyer au démarrage
                if hasattr(ctrl, "take_values"):
                    server.set_values(dict(ctrl.values))
        clients = server.clients_for(self._card_variables(cid))
        if clients:
            self._etat(cid, N_("connectée (port {port}, carte {cartes})"), port=port,
                       cartes=", ".join(clients))
        else:
            self._etat(cid, N_("en attente de la carte (serveur IOCP, port {port})"), port=port)

    def _card_variables(self, card_id):
        return {v for ctrl in self._card_controls(card_id) for v in getattr(ctrl, "variables", ())}

    def network_devices(self):
        """Cartes wifi connectées aux serveurs IOCP, avec les cartes du profil qu'elles
        servent. Retourne (liste de network.NetDevice, ports des serveurs ouverts)."""
        from ..hw.network import NetDevice, arp_table
        arp, out = arp_table(), []
        for port, server in self.servers.items():
            for ip, wanted in server.client_list():
                cards = tuple(cid for cid, p in self._iocp_port.items()
                              if p == port and wanted & self._card_variables(cid))
                out.append(NetDevice(ip, arp.get(ip, ""), port, tuple(sorted(wanted)), cards))
        return out, sorted(self.servers)

    def _open_serial(self, cid, spec):
        """Carte série : retrouvée par le VID:PID de sa puce USB (et sa prise), puis ouverte."""
        link = self.links.get(cid)
        if link is not None:
            if link.alive or (link.ready and not link.error):
                if link.ready:
                    self._etat(cid, N_("connectée ({chemin}, {presentation})"),
                               chemin=link.path, presentation=link.banner)
                else:
                    self._etat(cid, N_("en attente de la carte ({chemin})"), chemin=link.path)
                return
            self._etat_perdue(cid, link)
            link.stop()
            del self.links[cid]
            # pas de nouvel essai avant 30 s : ouvrir le port redémarre la carte, et ce
            # n'est peut-être pas la bonne (une autre puce USB du même modèle)
            self._serial_retry[cid] = time.monotonic() + 30
            return
        if time.monotonic() < self._serial_retry.get(cid, 0):
            return
        from ..hw.serial_link import SerialLink
        node = self._serial_node(spec)
        if node is None:
            self._etat(cid, N_("non trouvée"))
            return
        if node in getattr(self.hub, "reserves", ()):
            self._etat(cid, N_("en attente : carte en cours de programmation ({noeud})"),
                       noeud=node)
            return
        try:
            self.links[cid] = SerialLink(node, spec.vitesse).start()
        except OSError as e:
            self._etat(cid, N_("erreur : {erreur}"), erreur=e)
            return
        for ctrl in self._card_controls(cid):
            if hasattr(ctrl, "reset_display"):
                ctrl.reset_display()
        self._etat(cid, N_("en attente de la carte ({chemin})"), chemin=node)

    def _serial_node(self, spec):
        """Nœud série (/dev/ttyUSB0…) de la puce USB déclarée (VID:PID, et sa prise)."""
        from ..hw import usb
        return next((n.path for d in usb.scan() if d.vid_pid == spec.usb
                     and (spec.usb_port is None or d.port == spec.usb_port)
                     for n in d.nodes if n.kind == "serie"), None)

    def _open_iocp_serie(self, cid, spec):
        """Carte IOCP par le câble USB : port série ouvert ; la carte s'annonce (Inicio)."""
        link = self.iocp_links.get(cid)
        if link is not None:
            if link.alive:
                if link.ready:
                    self._etat_variables(cid, link)
                else:
                    self._etat(cid, N_("en attente de la carte ({chemin})"), chemin=link.path)
                return
            self._etat_perdue(cid, link)
            link.stop()
            del self.iocp_links[cid]
            self._serial_retry[cid] = time.monotonic() + 10   # ouvrir le port la redémarre
            return
        if time.monotonic() < self._serial_retry.get(cid, 0):
            return
        from ..hw.iocp_serie import IocpSerie
        node = self._serial_node(spec)
        if node is None:
            self._etat(cid, N_("non trouvée"))
            return
        if node in getattr(self.hub, "reserves", ()):
            self._etat(cid, N_("en attente : carte en cours de programmation ({noeud})"),
                       noeud=node)
            return
        try:
            link = self.iocp_links[cid] = IocpSerie(node, spec.vitesse).start()
        except (OSError, ValueError) as e:
            self._etat(cid, N_("erreur : {erreur}"), erreur=e)
            return
        for ctrl in self._card_controls(cid):              # tout envoyer dès qu'elle s'annonce
            if hasattr(ctrl, "take_values"):
                link.set_values(dict(ctrl.values))
        self._etat(cid, N_("en attente de la carte ({chemin})"), chemin=node)

    def iocp_inputs(self, card_id, inputs, t):
        """Entrées reçues d'une carte IOCP ([(variable, valeur)]) → ses commandes
        (testable sans matériel)."""
        controls = [c for c in self._card_controls(card_id) if hasattr(c, "on_iocp")]
        for var, value in inputs:
            for ctrl in controls:
                ctrl.on_iocp(var, value, t)

    def _read_iocp(self, now):
        for port, server in self.servers.items():
            inputs = server.poll_inputs()
            if inputs:                           # un port partagé : chaque carte ne garde que
                for cid, p in self._iocp_port.items():    # ses variables
                    if p == port:
                        self.iocp_inputs(cid, inputs, now)
        for cid, link in self.iocp_links.items():
            inputs = link.poll_inputs()
            if inputs:
                self.iocp_inputs(cid, inputs, now)
            if link.restarted:
                link.restarted = False
                self._etat_variables(cid, link)

    def push_serial(self):
        """Trames des commandes des cartes série → leur liaison ; tout renvoyer si la carte
        vient de (re)démarrer."""
        for cid, link in self.links.items():
            controls = list(self._card_controls(cid))
            if link.restarted:
                link.restarted = False
                self._etat(cid, N_("connectée ({chemin}, {presentation})"), chemin=link.path,
                           presentation=link.banner)
                for ctrl in controls:
                    if hasattr(ctrl, "reset_display"):
                        ctrl.reset_display()
            for ctrl in controls:
                take = getattr(ctrl, "take_serial", None)
                if take is None:
                    continue
                frames = take()
                if link.ready:
                    for f in frames:
                        link.send(f)
        for inst in self.cockpit.instruments.values():     # carte absente : trames perdues
            if inst.card not in self.links:                 # (tout est renvoyé quand elle
                for ctrl in inst.controls.values():         # arrive), plutôt qu'entassées
                    take = getattr(ctrl, "take_serial", None)
                    if take is not None:
                        take()

    def _card_controls(self, card_id):
        for inst in self.cockpit.instruments.values():
            if inst.card == card_id:
                yield from inst.controls.values()

    def push_iocp(self):
        """Valeurs changées des commandes IOCP → serveur (wifi) ou liaison (USB) de leur carte."""
        cibles = [(cid, self.servers[port]) for cid, port in self._iocp_port.items()]
        cibles += list(self.iocp_links.items())
        for cid, server in cibles:
            for ctrl in self._card_controls(cid):
                take = getattr(ctrl, "take_values", None)
                if take is not None:
                    values = take()
                    if values:
                        server.set_values(values)

    def step(self):
        """À appeler régulièrement : consomme les événements, écrit les sorties, retourne les changements."""
        for cid, card in list(self.cards.items()):
            while True:
                try:
                    ev = self._queues[cid].get_nowait()
                except queue.Empty:
                    break
                if ev.kind == "key":                  # clavier (CDU) : une touche par événement
                    self.key(cid, ev.index, card.t0 + ev.t)
                elif ev.kind == "state":
                    # horloge absolue : plusieurs cartes, une seule base de temps
                    self.feed(cid, ev.value, card.t0 + ev.t, card.type.active_level)
                elif ev.kind == "axis":               # axe (manette des gaz…), 0..1
                    self.axis(cid, ev.index, ev.value, card.t0 + ev.t)
                elif ev.kind == "ready" and card.type.protocol == "fdbus":
                    self.bus_ready(cid, ev.value)
                elif ev.kind == "ready" and card.type.protocol == "pepit_nano":
                    self.resend_all(cid)              # Nano (re)démarré : écran à refaire
                elif ev.kind == "init_failed":
                    self.bus_failed(cid, ev.value)
                elif ev.kind == "error":
                    self._etat(cid, N_("perdue : {erreur}"), erreur=ev.value)
                    self._drop(cid)
                    break
        now = time.monotonic()
        if self.sim is not None:
            changed = self.sim.poll()
            if self.web is not None:
                changed.update(self.web.poll())
            for action in self.sim_step(changed, self.sim.connected, now):
                (self.sim.command if action[0] == "cmd" else self.sim.write)(*action[1:])
        if self.radar is not None:                 # flux d'X-Plane : seulement s'il sert
            self.radar.active = any(getattr(c, "wants_radar", False) for c in self._controls())
            self.radar.poll(now)
        self._read_iocp(now)                       # entrées des cartes IOCP → commandes
        changes = self.poll(now)
        self.push_iocp()
        self.push_serial()
        if self.sim is not None:                  # actions nées du poll (interrupteurs…)
            for action in self.sim_step({}, self.sim.connected, now):
                (self.sim.command if action[0] == "cmd" else self.sim.write)(*action[1:])
        for cid, card in self.cards.items():
            frame = self.take_frame(cid, now)
            if frame is not None:
                try:
                    card.write(frame)
                except OSError as e:
                    self._etat(cid, N_("erreur d'écriture : {erreur}"), erreur=e)
        return changes

    def carte_du_port(self, port):
        """(id de carte, présentation) de la carte du profil ouverte sur ce port série ou ce
        nœud USB ; None si aucune."""
        cible = os.path.realpath(port)
        for cid, link in self.links.items():
            if os.path.realpath(getattr(link, "path", "") or "") == cible:
                return cid, getattr(link, "banner", "") or ""
        for cid, card in self.cards.items():
            info = getattr(card, "info", None)
            if info is not None and os.path.realpath(info.path or "") == cible:
                return cid, ""
        return None

    def _drop(self, cid):
        """Se désabonne de la carte (le concentrateur la ferme s'il le faut)."""
        card = self.cards.pop(cid)
        card.unlisten(self._queues.pop(cid))
        self.hub.release(card, "cockpit")

    def close(self):
        for cid in list(self.cards):
            self._drop(cid)
        if self._own_hub:
            self.hub.close()
        for server in self.servers.values():
            server.stop()
        self.servers.clear()
        for link in self.links.values():
            link.stop()
        self.links.clear()
        for link in self.iocp_links.values():
            link.stop()
        self.iocp_links.clear()
        for page in self.pages.values():
            page.stop()
        self.pages.clear()
        if self.radar is not None:
            self.radar.close()
            self.radar = None
        self._iocp_port.clear()
        if self.sim is not None:
            self.sim.close()
            self.sim = None
        if self.web is not None:
            self.web.close()
            self.web = None
