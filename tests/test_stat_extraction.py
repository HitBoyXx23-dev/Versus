"""Regression coverage for HTML stat boundaries and the public comparison API."""
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

import app


NARUTO = """
<div id="toc"><ul><li><a href="#Attack_Potency">Attack Potency</a></li>
<li>7.14 Paradise Life on a Boat</li><li>7.15 Fourth Shinobi World War</li></ul></div>
<p><b><a href="/wiki/Tiering_System">Tier</a>:</b> At most <b>8-B</b></p>
<p><b><a href="/wiki/Attack_Potency">Attack Potency</a>:</b>
At most <b>City Block level</b> (example) <b>Durability:</b> At most <b>City Block level</b></p>
<p><b>Stamina:</b></p><p><b>Superhuman</b> stamina for prolonged combat.</p>
"""
LUFFY = """
<p><b>Tier:</b> At least <strong>6-C</strong></p>
<p><b>Speed:</b> At least <b>Relativistic</b>, with <b>Speed of Light</b> perceptions.</p>
<p><b>Attack Potency:</b> At least <b>Island level+</b></p>
<p><b>Durability:</b> At least <b>Island level+</b></p>
"""
LORE_ONLY = """
<div id="toc"><ul><li>Attack Potency</li><li>7.14 Paradise Life on a Boat</li></ul></div>
<h2>Speed</h2><ul><li>Snakeman</li><li>Rabbitman</li><li>Sarahebi</li></ul>
<p>He uses <b>Speed</b> to catch opponents off guard.</p>
<p><b>Speed:</b> Unknown<br/><b>Stamina:</b> Superhuman</p>
<p><b>Durability:</b></p><p><b>Weaknesses:</b> Cannot swim.</p>
<nav><p>Attack Potency: Island level</p></nav>
"""


def extract(html):
    return app.extract_stats(BeautifulSoup(html, "html.parser"))


class StatExtractionTests(unittest.TestCase):
    def test_bold_stat_values_and_next_label(self):
        stats = extract(NARUTO)
        self.assertIn("8-B", stats["tier"])
        self.assertEqual(stats["attack_potency"], "At most City Block level (example)")
        self.assertEqual(stats["durability"], "At most City Block level")
        self.assertEqual(stats["stamina"], "Superhuman stamina for prolonged combat.")
        self.assertIn("Speed of Light", extract(LUFFY)["speed"])

    def test_navigation_and_missing_values_are_not_stats(self):
        stats = extract(LORE_ONLY)
        self.assertNotIn("attack_potency", stats)
        self.assertNotIn("speed", stats)
        self.assertNotIn("durability", stats)
        self.assertEqual(stats["weaknesses"], "Cannot swim.")
        self.assertEqual(stats["stamina"], "Superhuman")

    def test_flat_inline_and_structured_values_still_work(self):
        stats = extract("""
            <div class="portable-infobox"><div class="pi-data">
                <h3 class="pi-data-label">Age</h3><div class="pi-data-value">19</div></div></div>
            <table><tr><th>Durability</th><td>Wall level</td></tr></table>
            <dl><dt>Range</dt><dd>Standard melee</dd></dl>
            <p><b>Tier</b>: 9-B</p><p>Speed: Mach 2</p>
        """)
        self.assertEqual(stats, {"age": "19", "durability": "Wall level",
                                 "range": "Standard melee", "tier": "9-B", "speed": "Mach 2"})

    def test_placeholders_do_not_inflate_coverage(self):
        char = app.Character("Example", "Example", "", None,
                             {"tier": "At most", "attack_potency": "7.14 Paradise Life on a Boat",
                              "speed": "Snakeman Rabbitman Sarahebi", "durability": "Unknown",
                              "stamina": "Superhuman"}, [], 0)
        self.assertEqual(app.data_completeness(char, "all_fully_adapted"), (1, 9, 11))
        self.assertIsNone(app.stat_value(char, "speed", "all_fully_adapted"))

    def test_compare_endpoint_returns_clean_values_and_honest_coverage(self):
        def fixture_research(name, _mode):
            html = NARUTO + LORE_ONLY if name.startswith("Naruto") else LUFFY
            return app.Character(name, name, "", None, extract(html), [], 0)

        with patch.object(app, "research_character", side_effect=fixture_research):
            response = app.app.test_client().post("/api/compare", json={
                "a": "Naruto Uzumaki", "b": "Monkey D. Luffy",
            })
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertIn("City Block level", body["a"]["stats"]["attack_potency"])
        self.assertIn("Relativistic", body["b"]["stats"]["speed"])
        self.assertNotIn("Paradise Life on a Boat", body["answer"])
        self.assertNotIn("100% coverage", body["answer"])


if __name__ == "__main__":
    unittest.main()
