import unittest
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET
from profile_cards import collect, stats_card, languages_card

NS = {"s": "http://www.w3.org/2000/svg"}


class Cards(unittest.TestCase):
    def test_public_only(self):
        queries = []
        def fetch(path):
            queries.append(path)
            if path.startswith("/users/"):
                owner = {"login": "MVS-source"}
                return [
                    {"owner": owner, "name": "public", "private": False, "visibility": "public", "fork": False},
                    {"owner": owner, "name": "private", "private": True, "fork": False},
                    {"owner": owner, "name": "fork", "private": False, "fork": True},
                    {"owner": {"login": "other"}, "name": "elsewhere", "private": False, "fork": False},
                ]
            if path.startswith("/search/issues"):
                query = parse_qs(urlsplit(path).query)["q"][0]
                self.assertIn("is:public", query)
                return {"total_count": 1 if "is:merged" in query else 3, "incomplete_results": False}
            if path == "/repos/MVS-source/public/languages":
                return {"Python": 200, "Go": 100}
            self.fail("Unexpected data access")
        metrics, langs = collect(fetch)
        self.assertEqual(metrics, (2, 3, 1))
        self.assertEqual(langs, Counter(Python=200, Go=100))
        self.assertFalse(any("/private/" in path or "/fork/" in path for path in queries))

    def test_failure_does_not_invent_data(self):
        def fetch(path):
            return [] if path.startswith("/users/") else {"total_count": 0, "incomplete_results": True}
        with self.assertRaises(ValueError):
            collect(fetch)

    def test_readme_uses_local_cards(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root / "ReadMe.md").read_text(encoding="utf-8")
        self.assertNotIn("github-readme-stats.vercel.app", readme)
        for name in ("github-stats.svg", "languages.svg"):
            self.assertIn(f'src="./assets/{name}"', readme)
            self.assertTrue((root / "assets" / name).is_file())

    def test_svg_safe_and_well_formed(self):
        cards = [stats_card((79, 97, 37)), languages_card({}),
                 languages_card({"Python": 5, "A < B & C": 3, "Go": 2})]
        for card in cards:
            root = ET.fromstring(card)
            self.assertEqual(root.attrib["width"], "640")
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(root.find("s:title", NS).text)
            self.assertTrue(root.find("s:desc", NS).text)
            self.assertNotIn("<script", card)
            self.assertNotIn("href=", card)
            self.assertNotIn("https://", card)
        self.assertIn("no usage ranking", cards[1])
        self.assertIn("50.0%", cards[2])


if __name__ == "__main__":
    unittest.main()
