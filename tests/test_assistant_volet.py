"""Le volet de l'assistant (0.9, étape 8) : le contrat (logic/assistant), le fournisseur
d'exemples, le panneau qui l'affiche, et la suggestion dans l'assistant d'assignation."""

import gc
import os
import shutil
import tempfile
import unittest

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtWidgets import QApplication

from pepit.logic import assistant, diff
from pepit.logic.assistant import (ASSISTANT, UTILISATEUR, Contexte, Factice, Message,
                                   Proposition, PropositionPerimee, Repere)
from pepit.logic.catalogue import COMMANDE, FONCTION, Element

APP = QApplication.instance() or QApplication([])
_REGLAGES = tempfile.mkdtemp()


def setUpModule():
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, _REGLAGES)


def tearDownModule():
    shutil.rmtree(_REGLAGES, ignore_errors=True)


def detruire(w):
    w.close()
    w.deleteLater()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)


class TestMessages(unittest.TestCase):
    def test_reperes(self):
        m = Message.de(ASSISTANT, "L'entrée [[13|entree_13]] s'allume, [[gauche|manettes.gauche]].")
        self.assertEqual(m.morceaux, ("L'entrée ", Repere("13", "entree_13"), " s'allume, ",
                                      Repere("gauche", "manettes.gauche"), "."))
        self.assertEqual(m.texte(), "L'entrée 13 s'allume, gauche.")
        self.assertEqual([r.cible for r in m.reperes()], ["entree_13", "manettes.gauche"])

    def test_sans_repere(self):
        self.assertEqual(assistant.morceaux("rien [ici]"), ("rien [ici]",))
        self.assertEqual(assistant.morceaux(""), ())


    def test_traductions_gardent_les_cibles(self):
        """Traduit, « [[13|entree_13]] » peut changer de mot, pas de cible : sinon le clic
        ne surlignerait rien."""
        from pepit import langues
        chemin = os.path.join(os.path.dirname(langues.__file__), "en.po")
        with open(chemin, encoding="utf-8") as fh:
            entrees = langues.entrees_po(fh.read())
        cibles = lambda t: sorted(r.cible for r in assistant.morceaux(t)
                                  if isinstance(r, Repere))
        vues = 0
        for e in entrees:
            if "[[" in e["msgid"] and e.get("msgstr"):
                vues += 1
                self.assertEqual(cibles(e["msgstr"]), cibles(e["msgid"]), e["msgid"])
        self.assertGreater(vues, 0)


class TestProposition(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dossier)
        self.fichier = os.path.join(self.dossier, "manettes.yaml")
        with open(self.fichier, "w", encoding="utf-8") as f:
            f.write("off: 0.8\n")

    def lire(self):
        with open(self.fichier, encoding="utf-8") as f:
            return f.read()

    def test_rien_sans_appliquer(self):
        p = Proposition(self.fichier, "off: 0.8\n", "off: 0.85\n")
        self.assertEqual(p.lignes(), [(diff.RETRAIT, "off: 0.8"), (diff.AJOUT, "off: 0.85")])
        p.refuser()
        self.assertEqual((p.etat, self.lire()), (assistant.REFUSEE, "off: 0.8\n"))
        with self.assertRaises(ValueError):
            p.appliquer()

    def test_appliquer(self):
        p = Proposition(self.fichier, "off: 0.8\n", "off: 0.85\n")
        p.appliquer()
        self.assertEqual((p.etat, self.lire()), (assistant.APPLIQUEE, "off: 0.85\n"))
        with self.assertRaises(ValueError):          # une seule fois
            p.appliquer()

    def test_fichier_change_entre_temps(self):
        p = Proposition(self.fichier, "off: 0.8\n", "off: 0.85\n", "bae146-jf/manettes.yaml")
        with open(self.fichier, "w", encoding="utf-8") as f:
            f.write("off: 0.9\n")                   # modifié à la main depuis
        with self.assertRaises(PropositionPerimee) as e:
            p.appliquer()
        self.assertIn("bae146-jf/manettes.yaml", str(e.exception))
        self.assertEqual((p.etat, self.lire()), (assistant.PROPOSEE, "off: 0.9\n"))

    def test_nouveau_fichier(self):
        neuf = os.path.join(self.dossier, "sous", "neuf.yaml")
        p = Proposition(neuf, None, "a: 1\n")
        p.appliquer()
        with open(neuf, encoding="utf-8") as f:
            self.assertEqual(f.read(), "a: 1\n")


class TestFactice(unittest.TestCase):
    def test_propositions_sur_des_copies(self):
        f = Factice()
        dossier = f.dossier
        for page in ("simulateur", "cartes"):
            reponse = f.repondre("?", Contexte(page=page))
            self.assertIsInstance(reponse[0], Message)
            p = reponse[1]
            self.assertTrue(p.fichier.startswith(dossier + os.sep))
            p.appliquer()
        self.assertEqual(f.repondre("?", Contexte(page="peripheriques"))[0].qui, ASSISTANT)
        del f, p, reponse
        gc.collect()
        self.assertFalse(os.path.exists(dossier))   # effacé avec le fournisseur

    def test_dossier_donne_garde(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        f = Factice(d)
        f.repondre("?", Contexte(page="simulateur"))
        del f
        gc.collect()
        self.assertTrue(os.path.exists(os.path.join(d, "manettes.yaml")))

    def test_suggestion(self):
        elements = [Element(COMMANDE, "sim/lights/beacon_lights_toggle"),
                    Element(FONCTION, "landinglightleft")]
        msg, sug = Factice().suggerer("poussoir sur l'entrée 6", elements)
        self.assertIn("poussoir sur l'entrée 6", msg.texte())
        self.assertEqual([c.nom for c in sug.choix], ["landinglightleft"])
        self.assertEqual(Factice().suggerer("x", elements[:1]), [])

    def test_variable_d_environnement(self):
        self.assertIsNone(assistant.depuis_l_environnement({}))
        self.assertIsNone(assistant.depuis_l_environnement({"PEPIT_ASSISTANT": "claude"}))
        self.assertIsInstance(assistant.depuis_l_environnement({"PEPIT_ASSISTANT": " Factice "}),
                              Factice)


class TestPanneau(unittest.TestCase):
    def panneau(self, fournisseur=None, page="simulateur"):
        from pepit.gui.coque import PanneauAssistant
        p = PanneauAssistant()
        self.addCleanup(detruire, p)
        p.brancher(fournisseur, lambda: Contexte(page=page))
        return p

    def test_sans_fournisseur(self):
        p = self.panneau()
        self.assertTrue(p.bas.isHidden())
        self.assertIn("/utilisation/ia/", p.deja.text())
        self.assertFalse(p.regler.isHidden())
        vus = []
        p.reglages.connect(lambda: vus.append(1))
        p.regler.click()
        self.assertEqual(vus, [1])
        self.assertEqual(p.elements(), [])

    def test_question_et_proposition(self):
        from pepit.gui.coque import BulleMessage, CarteProposition
        f = Factice()
        p = self.panneau(f)
        self.assertTrue(p.regler.isHidden())
        self.assertTrue(p.compte.isHidden())                    # rien à payer
        self.assertFalse(p.bas.isHidden())
        self.assertEqual(p.option.text(), "exemples")
        self.assertEqual(len(p.elements()), 1)                  # l'accueil
        p.question.setText("La manette coupe trop tôt")
        p.envoyer.click()
        self.assertEqual(p.question.text(), "")
        types = [type(w) for w in p.elements()]
        self.assertEqual(types, [BulleMessage, BulleMessage, BulleMessage, CarteProposition])
        self.assertEqual(p.elements()[1].message.qui, UTILISATEUR)
        # un repère cliqué : le panneau le transmet (la page le surligne)
        vus = []
        p.repere.connect(vus.append)
        p.elements()[2].label.linkActivated.emit("manettes.gauche")
        self.assertEqual(vus, ["manettes.gauche"])
        self.assertIn('href="manettes.gauche"', p.elements()[2].label.text())
        # Appliquer : la copie est écrite, les boutons disparaissent
        carte = p.elements()[3]
        ecrites = []
        p.appliquee.connect(ecrites.append)
        self.assertEqual(carte.vue.lignes(), carte.proposition.lignes())
        carte.appliquer.click()
        self.assertEqual(ecrites, [carte.proposition])
        self.assertTrue(carte.appliquer.isHidden())
        self.assertEqual(carte.etat.property("role"), "ok")
        with open(carte.proposition.fichier, encoding="utf-8") as fh:
            self.assertIn("0.85", fh.read())

    def test_refuser_et_perimee(self):
        f = Factice()
        p = self.panneau(f, page="cartes")
        p.question.setText("?")
        p.envoyer.click()
        carte = p.elements()[-1]
        carte.refuser.click()
        self.assertEqual(carte.proposition.etat, assistant.REFUSEE)
        self.assertEqual(carte.etat.property("role"), "discret")
        p.question.setText("?")
        p.envoyer.click()
        carte = p.elements()[-1]
        with open(carte.proposition.fichier, "w", encoding="utf-8") as fh:
            fh.write("autre chose\n")
        carte.appliquer.click()
        self.assertEqual(carte.etat.property("role"), "alerte")
        self.assertEqual(carte.proposition.etat, assistant.PROPOSEE)

    def test_carte_a_sa_hauteur(self):
        """Un diff court : la carte garde sa hauteur, la place libre reste en bas du fil
        (VueDiff ne se croit plus extensible)."""
        from pepit.gui.coque import CarteProposition
        p = self.panneau(Factice(), page="cartes")
        p.resize(340, 700)
        p.show()
        p.question.setText("?")
        p.envoyer.click()
        APP.processEvents()
        carte = p.findChild(CarteProposition)
        self.assertEqual(carte.height(), carte.sizeHint().height())

    def test_rebrancher_vide_le_fil(self):
        p = self.panneau(Factice())
        p.brancher(None)
        self.assertEqual(p.elements(), [])
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertTrue(p.bas.isHidden())


class TestSuggestionDansLAssignation(unittest.TestCase):
    """Étape 2 de l'assistant d'assignation : le volet suggère, « Choisir » choisit."""

    def test_choisir(self):
        from unittest import mock
        import yaml
        from pepit.gui.assistant import AssignDialog
        from pepit.gui.coque import CarteSuggestion
        from tests.test_assistant_fenetre import Contexte as Ctx, FausseVue, attendre
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier)
        with open(os.path.join(dossier, "sim.yaml"), "w") as fh:
            yaml.safe_dump({"sim": {"type": "xplane", "adresse": "127.0.0.1", "port": 49000}}, fh)
        with open(os.path.join(dossier, "materiel.yaml"), "w") as fh:
            yaml.safe_dump({"cartes": {"io32": {"produit": "USB32I04AD"}}}, fh)
        patch = mock.patch("pepit.sim.xplane_catalog.lister", return_value=([], []))
        patch.start()
        self.addCleanup(patch.stop)
        ctx, vue = Ctx(dossier), FausseVue()
        ctx.fournisseur = Factice
        d = AssignDialog(vue, ctx)
        self.addCleanup(detruire, d)
        self.assertTrue(attendre(lambda: d.catalogue is not None))
        vue.input_seen.emit(5, 1, 1.0)
        vue.input_seen.emit(5, 0, 1.2)
        self.assertIsNone(d.volet.panneau.findChild(CarteSuggestion))   # pas à l'étape 1
        d.suivant.click()
        cartes = d.volet.panneau.findChildren(CarteSuggestion)
        self.assertEqual(len(cartes), 1)
        nom = cartes[0].suggestion.choix[0].nom
        cartes[0].boutons[0].click()
        self.assertEqual(d.cible.name, nom)
        self.assertTrue(d.suivant.isEnabled())
        # même commande reconnue : une seule suggestion
        d._suggerer()
        self.assertEqual(len(d.volet.panneau.findChildren(CarteSuggestion)), 1)


if __name__ == "__main__":
    unittest.main()
