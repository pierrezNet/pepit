"""Briques de l'interface 0.9 (gui/briques.py) : pastilles, lignes de liste, cases,
afficheurs, avant/après, section repliable — dans les deux thèmes."""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QModelIndex, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import (QApplication, QLabel, QListWidget, QListWidgetItem,  # noqa: E402
                               QStyleOptionViewItem)

from pepit.gui import briques, jetons, theme  # noqa: E402
from pepit.logic import diff  # noqa: E402

APP = QApplication.instance() or QApplication([])


def jeton(t, nom):
    return QColor(jetons.COULEURS[t][nom])


def pixel(widget, x, y):
    return widget.grab().toImage().pixelColor(x, y)


class Base(unittest.TestCase):
    """Thème sombre, icônes du thème dans un cache jetable."""

    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache.name})
        env.start()
        self.addCleanup(env.stop)
        theme.appliquer(APP, jetons.SOMBRE)
        self.addCleanup(theme.appliquer, APP, theme.SYSTEME)


class TestPastilles(Base):
    def test_etats_connus(self):
        self.assertEqual(set(briques.ETATS),
                         {k[len("etat_"):] for k in jetons.COULEURS[jetons.SOMBRE]
                          if k.startswith("etat_")})
        with self.assertRaises(ValueError):
            briques.Pastille("vert")
        with self.assertRaises(ValueError):
            briques.icone_etat("vert")

    def test_pastille_suit_le_theme(self):
        p = briques.Pastille("erreur")
        self.assertEqual(pixel(p, 5, 5), jeton(jetons.SOMBRE, "etat_erreur"))
        theme.appliquer(APP, jetons.CLAIR)
        self.assertEqual(pixel(p, 5, 5), jeton(jetons.CLAIR, "etat_erreur"))
        p.regler("ok")
        self.assertEqual(pixel(p, 5, 5), jeton(jetons.CLAIR, "etat_ok"))

    def test_icone_par_theme(self):
        sombre = briques.icone_etat("lu")
        self.assertIs(sombre, briques.icone_etat("lu"))             # en cache
        image = sombre.pixmap(16, 16).toImage()
        centre = image.pixelColor(image.width() // 2, image.height() // 2)
        self.assertEqual(centre, jeton(jetons.SOMBRE, "etat_lu"))
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)          # bords transparents
        theme.appliquer(APP, jetons.CLAIR)
        self.assertIsNot(briques.icone_etat("lu"), sombre)

    def test_puce(self):
        puce = briques.PuceEtat("X-Plane", "attente", "en attente")
        puce.regler("ok", "connecté", "X-Plane 12.1 sur ce PC")
        self.assertEqual(puce.etat, "ok")
        self.assertEqual(puce.valeur.text(), "connecté")
        self.assertEqual(puce.toolTip(), "X-Plane 12.1 sur ce PC")
        puce.regler("erreur")                                        # valeur gardée
        self.assertEqual(puce.valeur.text(), "connecté")

    def test_legende(self):
        self.assertEqual(list(briques.LegendeEtats().textes), list(briques.ETATS))
        self.assertEqual(list(briques.LegendeEtats(["ok", "erreur"]).textes), ["ok", "erreur"])


class TestListe(Base):
    def liste(self):
        liste = QListWidget()
        delegue = briques.DelegueLigneInstrument(liste)
        liste.setItemDelegate(delegue)
        titre = QListWidgetItem("Commandes")
        titre.setFlags(Qt.NoItemFlags)
        liste.addItem(titre)
        for nom, etat in (("Manettes des gaz", "ok"), ("Transpondeur", None)):
            item = QListWidgetItem(nom)
            item.setData(briques.ROLE_DETAIL, "Thrustmaster TCA Q-Eng 1&2")
            item.setData(briques.ROLE_ETAT, etat)
            liste.addItem(item)
        liste.resize(300, 200)
        liste.show()
        self.addCleanup(liste.close)
        return liste, delegue

    def test_hauteurs(self):
        liste, delegue = self.liste()
        opt = QStyleOptionViewItem()
        idx = liste.model().index
        self.assertEqual(delegue.sizeHint(opt, idx(1, 0)).height(),
                         jetons.ESPACES["ligne_liste"])
        groupe = delegue.sizeHint(opt, idx(0, 0)).height()
        self.assertGreater(groupe, jetons.ESPACES["groupe_dessus"])
        self.assertLess(groupe, jetons.ESPACES["ligne_liste"])
        self.assertTrue(delegue.est_groupe(idx(0, 0)))
        self.assertFalse(delegue.est_groupe(idx(1, 0)))
        self.assertTrue(delegue.est_groupe(QModelIndex()))           # index vide : rien

    def test_selection_barre_accent(self):
        liste, _ = self.liste()
        liste.setCurrentRow(1)
        APP.processEvents()
        rect = liste.visualItemRect(liste.item(1))
        vue = liste.viewport()
        y = rect.center().y()
        self.assertEqual(pixel(vue, rect.left() + 1, y), jeton(jetons.SOMBRE, "accent"))
        self.assertEqual(pixel(vue, rect.right() - 2, y), jeton(jetons.SOMBRE, "fond_selection"))
        theme.appliquer(APP, jetons.CLAIR)
        APP.processEvents()
        self.assertEqual(pixel(vue, rect.left() + 1, y), jeton(jetons.CLAIR, "accent"))


class TestCase(Base):
    def test_etats_et_cible(self):
        case = briques.CaseEntree(13)
        self.assertEqual((case.width(), case.height()),
                         (jetons.ESPACES["case_largeur"], jetons.ESPACES["case_hauteur"]))
        self.assertEqual(case.objectName(), "entree_13")
        self.assertEqual(pixel(case, 15, 14), QColor(jetons.CASES[jetons.SOMBRE]["repos"][0]))
        case.regler("active")
        self.assertEqual(case.etat, "active")
        self.assertEqual(pixel(case, 4, 4), QColor(jetons.CASES[jetons.SOMBRE]["active"][0]))
        case.cibler()
        self.assertEqual(pixel(case, 1, 14), jeton(jetons.SOMBRE, "accent"))
        case.cibler(False)
        self.assertEqual(case.property("cible"), "false")
        with self.assertRaises(ValueError):
            case.regler("allumee")


class TestAfficheur(Base):
    def test_valeur_et_legende(self):
        a = briques.FenetreAfficheur()
        self.assertEqual(a.valeur.text(), briques.FenetreAfficheur.VIDE)
        self.assertTrue(a.legende.isHidden())
        a.afficher("62 %", "axe 0 · 0.38")
        self.assertEqual((a.valeur.text(), a.legende.text()), ("62 %", "axe 0 · 0.38"))
        self.assertFalse(a.legende.isHidden())
        a.afficher("")                                               # légende gardée
        self.assertEqual(a.valeur.text(), briques.FenetreAfficheur.VIDE)
        self.assertEqual(a.legende.text(), "axe 0 · 0.38")
        self.assertEqual(a.valeur.width(), jetons.ESPACES["afficheur"])


class TestVueDiff(Base):
    def test_lignes_et_couleurs(self):
        vue = briques.VueDiff()
        vue.montrer(diff.lignes("a: 1\nb: 2\n", "a: 1\nb: 3\n"), "Modification de",
                    "<x>.yaml")
        self.assertEqual(vue.texte.toPlainText(), "  a: 1\n− b: 2\n+ b: 3")
        self.assertIn("&lt;x&gt;.yaml", vue.titre.text())             # échappé
        selections = vue.texte.extraSelections()
        self.assertEqual(len(selections), 2)
        self.assertEqual(selections[0].format.background().color(),
                         jeton(jetons.SOMBRE, "diff_retrait_fond"))
        self.assertEqual(selections[1].cursor.blockNumber(), 2)
        theme.appliquer(APP, jetons.CLAIR)
        selections = vue.texte.extraSelections()
        fmt = selections[1].format
        self.assertEqual(fmt.background().color(), jeton(jetons.CLAIR, "diff_ajout_fond"))

    def test_sans_titre_et_longue(self):
        vue = briques.VueDiff()
        self.assertTrue(vue.titre.isHidden())
        court = vue.texte.height()
        vue.montrer(diff.ajout("\n".join(str(i) for i in range(40))))
        self.assertEqual(vue.texte.verticalScrollBarPolicy(), Qt.ScrollBarAsNeeded)
        self.assertGreater(vue.texte.height(), court)
        self.assertEqual(len(vue.lignes()), 40)


class TestSectionRepliable(Base):
    def test_clic(self):
        contenu = QLabel("/dev/hidraw4 · port 1-4.1.6")
        s = briques.SectionRepliable("Détails techniques", contenu)
        vus = []
        s.basculee.connect(vus.append)
        self.assertFalse(s.ouverte())
        self.assertTrue(contenu.isHidden())
        s.bouton.click()
        self.assertTrue(s.ouverte())
        self.assertFalse(contenu.isHidden())
        self.assertEqual(s.bouton.arrowType(), Qt.DownArrow)
        s.ouvrir(False)
        self.assertEqual(vus, [True, False])
        ouverte = briques.SectionRepliable("x", QLabel(), ouverte=True)
        self.assertFalse(ouverte.contenu.isHidden())


if __name__ == "__main__":
    unittest.main()
