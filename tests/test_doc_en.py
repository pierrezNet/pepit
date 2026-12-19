"""Documentation en anglais (docs/**/page.en.md, à côté de la page française) : chaque page
traduite garde les ancres de la française, titre pour titre, pour que les liens d'une page
à l'autre (`page.md#ancre`) marchent dans les deux langues."""

import glob
import os
import re
import unittest

try:
    import markdown
except ImportError:                       # outils de la doc absents (requirements-docs.txt)
    markdown = None

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
EXTENSIONS = ["toc", "attr_list", "admonition", "md_in_html", "tables",
              "pymdownx.details", "pymdownx.superfences"]


def ancres(chemin):
    """Ancres des titres de la page, dans l'ordre (comme MkDocs les fabrique)."""
    with open(chemin, encoding="utf-8") as f:
        texte = f.read()
    md = markdown.Markdown(extensions=EXTENSIONS)
    md.convert(texte)
    out = []

    def parcourir(jetons):
        for j in jetons:
            out.append(j["id"])
            parcourir(j["children"])
    parcourir(md.toc_tokens)
    return out


def pages_anglaises():
    return sorted(glob.glob(os.path.join(DOCS, "**", "*.en.md"), recursive=True))


@unittest.skipIf(markdown is None, "outils de la doc absents")
class TestDocEnAnglais(unittest.TestCase):
    def test_il_y_a_des_pages_traduites(self):
        self.assertTrue(pages_anglaises())

    def test_memes_ancres_que_la_page_francaise(self):
        for en in pages_anglaises():
            fr = en[:-len(".en.md")] + ".md"
            nom = os.path.relpath(en, DOCS)
            with self.subTest(page=nom):
                self.assertTrue(os.path.exists(fr), f"{nom} : pas de page française")
                self.assertEqual(ancres(en), ancres(fr), nom)

    def test_liens_vers_la_page_sans_suffixe(self):
        """Un lien vise page.md : le site anglais le mène à page.en.md tout seul."""
        for en in pages_anglaises():
            with open(en, encoding="utf-8") as f:
                liens = re.findall(r"\]\(([^)\s]+)", f.read())
            self.assertEqual([l for l in liens if ".en.md" in l], [], os.path.relpath(en, DOCS))


if __name__ == "__main__":
    unittest.main()
