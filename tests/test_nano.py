"""Arduino Nano au programme générique Pepit : protocole, sondage des ports, carte ouverte
face à un faux Nano (pseudo-terminal), encodeur à commandes, texte de l'écran LCD,
assistant."""

import errno
import os
import select
import threading
import time
import unittest

from pepit.hw import nano
from pepit.hw.cards import PEPIT_NANO, classify
from pepit.hw.device import Card
from pepit.hw.hidraw import HidInfo
from pepit.logic import assign, config
from pepit.logic.catalogue import COMMANDE, Catalogue, Element
from pepit.logic.controls import Encoder
from pepit.logic.engine import Engine
from pepit.logic.lcd_text import LcdText
from pepit.logic.learn import Detection


def lire(fd, delai=2.0, jusque=b"\n"):
    fin, buf = time.monotonic() + delai, b""
    while jusque not in buf and time.monotonic() < fin:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            buf += os.read(fd, 256)
    return buf


class TestProtocole(unittest.TestCase):
    def test_accueil(self):
        a = nano.lire_accueil("PEPIT NANO 1 entrees=2-12,14-17 ecran=i2c:27\r")
        self.assertEqual(a["version"], "1")
        self.assertEqual(a["entrees"], list(range(2, 13)) + [14, 15, 16, 17])
        self.assertEqual(a["ecran"], "i2c:27")
        self.assertIsNone(nano.lire_accueil("PEPIT RADAR 2"))      # le radar : pas un Nano
        self.assertIsNone(nano.lire_accueil("bonjour"))
        self.assertEqual(a["carte"], "nano")

    def test_d1_mini(self):
        a = nano.lire_accueil("PEPIT NANO 1 entrees=0,2,12-14 ecran=i2c:27 carte=d1mini")
        self.assertEqual(a["entrees"], [0, 2, 12, 13, 14])
        self.assertEqual(a["carte"], "d1mini")
        self.assertEqual(nano.carte_de(nano.NOMS["d1mini"]), "d1mini")
        self.assertEqual(nano.carte_de("Pepit Nano"), "nano")
        self.assertEqual(nano.nom_broche(14, "d1mini"), "D5")
        self.assertEqual(nano.nom_broche(14), "A0")
        from pepit.hw.cards import PEPIT_NANO
        from pepit.hw.hidraw import HidInfo
        from pepit.hw.manager import Detected
        d = Detected(HidInfo("/dev/ttyUSB0", "Pepit D1 mini", "PEPIT-GENERIQUE", "Pepit", "1-14",
                             "1a86:7523"), PEPIT_NANO)
        self.assertEqual(d.label, "Wemos D1 mini (programme générique Pepit)")

    def test_etat(self):
        self.assertEqual(nano.lire_etat("E 0000C")[:5], [0, 0, 1, 1, 0])
        self.assertEqual(len(nano.lire_etat("E 0")), nano.ENTREES)
        self.assertEqual(nano.lire_etat("E 80000")[19], 1)            # A5
        self.assertIsNone(nano.lire_etat("E xyz"))
        self.assertIsNone(nano.lire_etat("T0 truc"))

    def test_trame_ligne(self):
        self.assertEqual(nano.trame_ligne(1, "118.000↔ 127.715"), b"T1 118.000\x00 127.715\n")
        self.assertEqual(nano.trame_ligne(0, "Cap 45°"), b"T0 Cap 45\xdf" + b" " * 9 + b"\n")
        self.assertEqual(nano.trame_ligne(0, "Été"), b"T0 ?t?" + b" " * 13 + b"\n")
        self.assertEqual(len(nano.trame_ligne(0, "x" * 40)), 3 + 16 + 1)   # coupée à 16

    def test_type(self):
        self.assertIs(classify("PEPIT-NANO"), PEPIT_NANO)
        self.assertIs(classify("PEPIT-GENERIQUE"), PEPIT_NANO)
        # ancien nom dans un profil : la carte détectée (PEPIT-GENERIQUE) lui correspond
        c = config.parse({"cards": {"nano": {"product": "PEPIT-NANO"}}, "instruments": {
            "r": {"card": "nano", "controls": {"e": {"type": "lcd_text", "lignes": ["x"]}}}}})
        self.assertEqual(assign.carte_du_profil(c, "PEPIT-GENERIQUE", "1-3"), "nano")
        self.assertEqual(PEPIT_NANO.encoder_transitions, 4)


class FauxNano:
    """Le côté « Arduino » d'un pseudo-terminal."""

    def __init__(self):
        self.fd, self._esclave = os.openpty()
        self.chemin = os.ttyname(self._esclave)

    def ecrire(self, texte):
        os.write(self.fd, texte.encode("latin-1"))

    def fermer(self):
        os.close(self.fd)
        os.close(self._esclave)


class TestSondage(unittest.TestCase):
    def test_presentation_lue(self):
        n = FauxNano()
        try:
            threading.Timer(0.2, n.ecrire, ["bruit du chargeur\nPEPIT NANO 1 entrees=2-12 ecran=aucun\n"]).start()
            accueil = nano.sonder(n.chemin, attente=2)
            self.assertEqual(accueil["entrees"], list(range(2, 13)))
        finally:
            n.fermer()

    def test_rien_puis_question(self):
        n = FauxNano()
        try:
            self.assertIsNone(nano.sonder(n.chemin, attente=0.4))
            self.assertEqual(lire(n.fd, 0.5), b"?\n?\n")    # demandé deux fois, rien d'autre
        finally:
            n.fermer()

    def test_port_occupe(self):
        n = FauxNano()
        port = nano.NanoPort(n.chemin)                    # ouvert en exclusivité
        try:
            with self.assertRaises(OSError) as e:
                nano.sonder(n.chemin, attente=0.2)
            self.assertEqual(e.exception.errno, errno.EBUSY)
        finally:
            port.close()
            n.fermer()


class Usb:
    def __init__(self, vid_pid, port, noeud):
        self.vid_pid, self.port, self.serial = vid_pid, port, ""
        self.nodes = [type("N", (), {"kind": "serie", "path": noeud})()]


class TestSondeur(unittest.TestCase):
    def test_une_fois_par_branchement(self):
        branches = [Usb("1a86:7523", "1-3", "/dev/ttyUSB0"), Usb("1a86:7523", "1-4", "/dev/ttyUSB1"),
                    Usb("046d:c52b", "1-5", "/dev/ttyUSB2")]            # pas une puce d'Arduino
        essais = []

        def sonde(noeud):
            essais.append(noeud)
            return {"version": "1", "entrees": [2], "ecran": "aucun"} if noeud.endswith("0") else None

        s = nano.Sondeur(lambda: branches, sonde)
        nouveaux = []
        s.sur_nouveau = lambda: nouveaux.append(1)
        self.assertEqual(s.trouves(), [])                 # le sondage prend du temps
        s.attendre(2)
        self.assertEqual([n for _d, n, _a in s.trouves()], ["/dev/ttyUSB0"])
        self.assertEqual(nouveaux, [1])
        s.trouves()
        s.attendre(1)
        self.assertEqual(sorted(essais), ["/dev/ttyUSB0", "/dev/ttyUSB1"])   # une fois chacun
        del branches[0]                                    # débranché…
        self.assertEqual(s.trouves(), [])
        branches.insert(0, Usb("1a86:7523", "1-3", "/dev/ttyUSB0"))         # … et rebranché
        s.trouves()
        s.attendre(2)
        self.assertEqual(essais.count("/dev/ttyUSB0"), 2)

    def test_muette_ressondee_une_fois(self):
        """Une carte qui ne répond pas (elle démarrait) est sondée une seconde fois, pas
        davantage ; « Rechercher les cartes » la ressonde à la demande."""
        essais = []

        def sonde(noeud):
            essais.append(noeud)
            return None

        ancien, nano.DELAI_NOUVEL_ESSAI = nano.DELAI_NOUVEL_ESSAI, 0
        try:
            s = nano.Sondeur(lambda: [Usb("1a86:7523", "1-14", "/dev/ttyUSB0")], sonde)
            for _ in range(4):
                s.trouves()
                s.attendre(1)
            self.assertEqual(len(essais), 2)
            s.resonder()
            s.trouves()
            s.attendre(1)
            self.assertEqual(len(essais), 3)
        finally:
            nano.DELAI_NOUVEL_ESSAI = ancien

    def test_acces_refuse_reessaye(self):
        essais = []

        def sonde(noeud):
            essais.append(noeud)
            raise PermissionError(errno.EACCES, "refusé")

        s = nano.Sondeur(lambda: [Usb("1a86:7523", "1-3", "/dev/ttyUSB0")], sonde)
        for _ in range(2):
            s.trouves()
            s.attendre(1)
        self.assertEqual(len(essais), 2)                  # pas oublié : l'accès viendra


    def test_occupe_reessaye(self):
        """Port pris par un téléversement : sondé de nouveau ensuite (pas classé « pas un
        Nano » jusqu'au prochain branchement)."""
        essais = []

        def sonde(noeud):
            essais.append(noeud)
            raise OSError(errno.EBUSY, "occupé")

        s = nano.Sondeur(lambda: [Usb("1a86:7523", "1-3", "/dev/ttyUSB0")], sonde)
        for _ in range(2):
            s.trouves()
            s.attendre(1)
        self.assertEqual(len(essais), 2)

    def test_ouvert_par_un_autre_programme(self):
        import subprocess
        n = FauxNano()
        with open(n.chemin, "rb") as f:
            autre = subprocess.Popen(["sleep", "10"], stdin=f)
        try:
            self.assertTrue(nano.port_occupe(n.chemin))
            with self.assertRaises(OSError) as e:
                nano.sonder(n.chemin, attente=0.2)
            self.assertEqual(e.exception.errno, errno.EBUSY)
        finally:
            autre.kill()
            autre.wait()
            n.fermer()
        self.assertFalse(nano.port_occupe("/dev/null-inexistant"))


class TestCarte(unittest.TestCase):
    def test_carte_muette_interrogee(self):
        """D1 mini : ouvrir le port ne la redémarre pas, elle ne se présente pas d'elle-même ;
        la carte ouverte le lui demande, puis refait « ready » avec sa présentation."""
        n = FauxNano()
        info = HidInfo(n.chemin, "Pepit D1 mini", "PEPIT-GENERIQUE", "Pepit", "1-14", "1a86:7523")
        carte = Card(info, PEPIT_NANO, state_events=True).start()
        try:
            n.ecrire("E 00000\n")
            self._evenements(carte, lambda evs: any(e.kind == "ready" for e in evs))
            self.assertIsNone(carte.nano)
            self.assertIn(b"?\n", lire(n.fd, 3.5))
            n.ecrire("PEPIT NANO 1 entrees=0,2,12-14 ecran=aucun carte=d1mini\nE 00000\n")
            self._evenements(carte, lambda evs: any(e.kind == "ready" for e in evs))
            self.assertEqual(carte.nano["carte"], "d1mini")
        finally:
            carte.stop()
            n.fermer()

    def test_entrees_ecran_redemarrage(self):
        n = FauxNano()
        info = HidInfo(n.chemin, "Pepit Nano", "PEPIT-GENERIQUE", "Pepit", "1-3", "1a86:7523")
        carte = Card(info, PEPIT_NANO, debounce=0.01, state_events=True).start()
        try:
            n.ecrire("PEPIT NANO 1 entrees=2-12 ecran=i2c:27\nE 0000C\n")
            evs = self._evenements(carte, lambda evs: any(e.kind == "ready" for e in evs))
            etats = [e.value for e in evs if e.kind == "state"]
            self.assertEqual(etats[-1][:5], [0, 0, 1, 1, 0])
            self.assertEqual(carte.nano["ecran"], "i2c:27")
            n.ecrire("E 0000C\n")                          # répété chaque seconde : rien de neuf
            n.ecrire("E 00008\n")                          # D2 relâchée
            evs = self._evenements(carte, lambda evs: any(e.kind == "input" for e in evs))
            self.assertIn((2, 0), [(e.index, e.value) for e in evs if e.kind == "input"])
            self.assertEqual(len([e for e in evs if e.kind == "state"]), 1)
            carte.write(nano.trame_ligne(0, "COM1"))
            self.assertEqual(lire(n.fd), b"T0 COM1" + b" " * 12 + b"\n")
            n.ecrire("PEPIT NANO 1 entrees=2-12 ecran=i2c:27\nE 00008\n")   # elle a redémarré
            evs = self._evenements(carte, lambda evs: any(e.kind == "ready" for e in evs))
            self.assertTrue(any(e.kind == "ready" for e in evs))
        finally:
            carte.stop()
            n.fermer()

    def test_encodeur_reconnu_par_l_assistant(self):
        """Trois crans de KY-040 arrivés d'un bloc : chaque état compte, l'assistant
        reconnaît un encodeur sur D2 et D3."""
        from pepit.logic.learn import Learner
        n = FauxNano()
        info = HidInfo(n.chemin, "Pepit Nano", "PEPIT-GENERIQUE", "Pepit", "1-3", "1a86:7523")
        carte = Card(info, PEPIT_NANO, state_events=True).start()
        try:
            n.ecrire("PEPIT NANO 1 entrees=2-12 ecran=aucun\nE 00000\n")
            self._evenements(carte, lambda evs: any(e.kind == "ready" for e in evs))
            n.ecrire("E 00004\nE 0000C\nE 00008\nE 00000\n" * 3)       # D2, D3 en quadrature
            evs = self._evenements(carte, lambda evs: sum(e.kind == "input" for e in evs) >= 12)
            appris = Learner([0] * 72)
            for e in evs:
                if e.kind == "input":
                    appris.feed(e.index, e.value, e.t)
            d = appris.result()
            self.assertEqual((d.kind, sorted(d.inputs)), ("encodeur", [2, 3]))
        finally:
            carte.stop()
            n.fermer()

    def _evenements(self, carte, assez, delai=2.0):
        evs, fin = [], time.monotonic() + delai
        while time.monotonic() < fin and not assez(evs):
            try:
                evs.append(carte.events.get(timeout=0.05))
            except Exception:
                pass
        return evs


GRAY = [(0, 0), (1, 0), (1, 1), (0, 1)]   # un cycle complet (sens horaire de Pepit) : un cran de KY-040


def tourner(enc, crans, t=0.0):
    """Fait faire `crans` crans (signés) à l'encodeur, état par état."""
    etats = [(0, 0)] + (GRAY[1:] + [GRAY[0]]) * abs(crans) if crans > 0 else \
        [(0, 0)] + (list(reversed(GRAY[1:])) + [GRAY[0]]) * abs(crans)
    for a, b in etats:
        active = [0] * 30
        active[enc.indexes[0]], active[enc.indexes[1]] = a, b
        enc.update(active, t)
        t += 0.01


class TestEncodeur(unittest.TestCase):
    def test_quatre_changements_par_cran(self):
        e = Encoder("f", [2, 3], min=0, max=100, transitions=4, accel=False)
        tourner(e, 3)
        self.assertEqual(e.value, 3)
        tourner(e, -1)
        self.assertEqual(e.value, 2)
        self.assertEqual(Encoder("g", [2, 3], max=100).transitions, 1)       # MCP : inchangé

    def test_commandes(self):
        e = Encoder("f", [2, 3], transitions=4, command_up="x/up", command_down="x/down")
        e.sim_connected = True
        tourner(e, 2)
        tourner(e, -1)
        self.assertEqual(e.take_sim_actions(), [("cmd", "x/up"), ("cmd", "x/up"), ("cmd", "x/down")])
        with self.assertRaises(ValueError):
            Encoder("f", [2, 3], command_up="x/up")
        with self.assertRaises(ValueError):
            Encoder("f", [2, 3], transitions=3)


class TestEcranDirect(unittest.TestCase):
    def test_broches(self):
        self.assertEqual(nano.numero_broche("D5", "d1mini"), 14)
        self.assertEqual(nano.numero_broche("d0", "d1mini"), 16)
        self.assertEqual(nano.numero_broche("A3"), 17)
        self.assertEqual(nano.numero_broche("GPIO12", "d1mini"), 12)
        with self.assertRaises(ValueError):
            nano.numero_broche("A0", "d1mini")
        with self.assertRaises(ValueError):
            nano.numero_broche("D14")

    def test_trame(self):
        self.assertEqual(nano.trame_ecran(nano.ECRAN_DEFAUT["nano"]), b"L 12 11 14 15 16 17\n")
        mauvais = dict(nano.ECRAN_DEFAUT["d1mini"], rs="D1")          # E et RS sur D1
        with self.assertRaises(ValueError):
            nano.trame_ecran(mauvais, "d1mini")
        with self.assertRaises(ValueError):                           # GPIO3 : le port série
            nano.trame_ecran(dict(nano.ECRAN_DEFAUT["d1mini"], rs="GPIO3"), "d1mini")
        self.assertIsNotNone(nano.verifier_ecran({"rs": "D2"}))
        self.assertIsNotNone(nano.verifier_ecran(dict(nano.ECRAN_DEFAUT["nano"], e="X9")))
        self.assertEqual(nano.trame_ecran(nano.ST7920_DEFAUT["d1mini"], "d1mini"), b"S 0 4 5\n")
        self.assertIsNotNone(nano.verifier_ecran({"type": "st7920", "rs": "D3", "e": "D1"}))
        self.assertIsNotNone(nano.verifier_ecran({"type": "sh1106", "rs": "D3"}))

    def test_fichier(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            chemin = os.path.join(d, "nano.yaml")
            self.assertEqual(nano.charger_ecrans(chemin), {})
            nano.enregistrer_ecran("1-14", nano.ECRAN_DEFAUT["d1mini"], chemin)
            self.assertEqual(nano.charger_ecrans(chemin), {"1-14": nano.ECRAN_DEFAUT["d1mini"]})
            nano.enregistrer_ecran("1-15", nano.ST7920_DEFAUT["d1mini"], chemin)
            self.assertEqual(nano.charger_ecrans(chemin)["1-15"], nano.ST7920_DEFAUT["d1mini"])
            nano.enregistrer_ecran("1-15", None, chemin)
            nano.enregistrer_ecran("1-14", None, chemin)
            self.assertEqual(nano.charger_ecrans(chemin), {})


class TestEcran(unittest.TestCase):
    def ecran(self):
        return LcdText("ecran", ["Active   Standby", "{a:7.3f}↔ {s:7.3f}"],
                       valeurs={"a": "x/actif", "s": "x/attente"}, echelles={"a": 0.001, "s": 0.001})

    def test_tirets_puis_valeurs(self):
        e = self.ecran()
        e.poll(0)
        self.assertEqual(e.texte[1], "-------↔ -------")
        self.assertEqual([k for k, _f in e.take_frames()], [("ligne", 0), ("ligne", 1)])
        e.sim_connected = True
        e.on_sim("x/actif", 118000, 0)
        e.on_sim("x/attente", 127715, 0)
        e.poll(1)
        self.assertEqual(e.texte[1], "118.000↔ 127.715")
        self.assertEqual(e.take_frames(), [(("ligne", 1), b"T1 118.000\x00 127.715\n")])
        e.poll(2)
        self.assertEqual(e.take_frames(), [])                 # rien de changé : rien d'envoyé
        e.restart(cold=True)
        e.poll(3)
        self.assertEqual(len(e.take_frames()), 2)             # la carte a redémarré

    def test_erreurs(self):
        with self.assertRaises(ValueError):
            LcdText("e", ["{inconnu}"], valeurs={})
        with self.assertRaises(ValueError):
            LcdText("e", [])


class Concentrateur:
    def refresh(self):
        return []

    def close(self):
        pass


class TestMoteur(unittest.TestCase):
    def test_profil_nano(self):
        data = {"cards": {"nano": {"product": "PEPIT-NANO", "usb_port": "1-3"}},
                "instruments": {"radio": {"card": "nano", "controls": {
                    "ecran": {"type": "lcd_text", "lignes": ["COM1 {a:7.3f}"],
                              "valeurs": {"a": "x/actif"}, "echelles": {"a": 0.001}},
                    "khz": {"type": "encoder", "inputs": [2, 3], "transitions": 4,
                            "command_up": "x/up", "command_down": "x/down"},
                    "echange": {"type": "commands", "inputs": {4: "x/flip"}}}}}}
        moteur = Engine(config.parse(data), Concentrateur())
        moteur.sim_step({}, True, 0)
        moteur.sim_step({"x/actif": 121500}, True, 0)
        moteur.poll(0)
        self.assertEqual(list(moteur._pending["nano"].values()), [b"T0 COM1 121.500    \n"])
        enc = moteur.cockpit.instruments["radio"].controls["khz"]
        for t, (a, b) in enumerate(GRAY + [GRAY[0]]):          # repos, puis un cran
            etat = [0] * 72
            etat[2], etat[3] = a, b
            moteur.feed("nano", etat, 1 + t * 0.01, 1)
        self.assertEqual(moteur.sim_step({}, True, 2), [("cmd", "x/up")])
        moteur._pending["nano"].clear()
        moteur.resend_all("nano")                          # le Nano a redémarré
        moteur.poll(3)
        self.assertEqual(len(moteur._pending["nano"]), 1)

    def test_ecran_en_direct(self):
        """Écran sans module I2C : ses broches partent avant les lignes de texte."""
        data = {"cards": {"nano": {"product": "PEPIT-NANO",
                                   "ecran": dict(nano.ECRAN_DEFAUT["d1mini"])}},
                "instruments": {"radio": {"card": "nano", "controls": {
                    "ecran": {"type": "lcd_text", "lignes": ["COM1"]}}}}}
        moteur = Engine(config.parse(data), Concentrateur())

        class Carte:
            type = PEPIT_NANO
            info = HidInfo("/dev/ttyUSB0", "Pepit D1 mini", "PEPIT-GENERIQUE", "Pepit", "1-14",
                           "1a86:7523")
            nano = {"carte": "d1mini"}
        moteur.cards["nano"] = Carte()
        moteur.resend_all("nano")
        moteur.poll(0)
        self.assertEqual(list(moteur._pending["nano"].values()),
                         [b"L 4 5 14 12 13 16\n", b"T0 COM1            \n"])
        data["cards"]["nano"]["ecran"] = {"rs": "D2"}
        with self.assertRaises(config.ConfigError):
            config.parse(data)

    def test_exemple_reassignable(self):
        """Le profil d'exemple se charge ; ses encodeurs et son bouton sont dans le fichier
        de l'assistant, qui peut donc les remplacer pour un autre câblage."""
        ici = os.path.dirname(os.path.abspath(__file__))
        dossier = os.path.join(ici, "..", "config", "avions", "exemple-nano")
        c = config.load(dossier)
        utilisees = assign.entrees_utilisees(c, "nano")
        self.assertEqual(sorted(utilisees), [2, 3, 4, 5, 6, 7])
        self.assertTrue(all(qui.startswith("assignations_") for qui in utilisees.values()))

    def test_ecran_sur_une_autre_carte(self):
        data = {"cards": {"t": {"product": "IOCard-MCP"}},
                "instruments": {"p": {"card": "t", "controls": {
                    "e": {"type": "lcd_text", "lignes": ["x"]}}}}}
        with self.assertRaisesRegex(config.ConfigError, "PEPIT-GENERIQUE"):
            config.parse(data)


class TestAssistant(unittest.TestCase):
    def test_encodeur_a_commandes(self):
        cat = Catalogue.construire(None, commandes=[{"name": "sim/radios/stby_com1_fine_up_833"},
                                                    {"name": "sim/radios/stby_com1_fine_down_833"}])
        down = Element(COMMANDE, "sim/radios/stby_com1_fine_down_833")
        self.assertEqual(cat.paire_encodeur(down.name),
                         ("sim/radios/stby_com1_fine_up_833", "sim/radios/stby_com1_fine_down_833"))
        nom, spec = assign.construire(Detection("encodeur", [2, 3]), down,
                                      {"commande_plus": "sim/radios/stby_com1_fine_up_833",
                                       "commande_moins": "sim/radios/stby_com1_fine_down_833",
                                       "transitions": 4})
        self.assertEqual(spec, {"type": "encoder", "inputs": [2, 3], "transitions": 4,
                                "command_up": "sim/radios/stby_com1_fine_up_833",
                                "command_down": "sim/radios/stby_com1_fine_down_833"})
        Encoder(nom, **{k: v for k, v in spec.items() if k != "type"})   # Pepit l'accepte
        with self.assertRaises(assign.AssignError):
            assign.construire(Detection("encodeur", [2, 3]), down, {})       # sens inverse manquant


if __name__ == "__main__":
    unittest.main()
