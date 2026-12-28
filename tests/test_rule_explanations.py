"""The new explanations describe rules without changing matches or sharing private words."""
import unittest
import tempfile
from pathlib import Path

import test_page
from desk import memory, rules, profile


class Explanations(unittest.TestCase):
    def setUp(self):
        self.me = profile.load(test_page.answers("grace"))
        self.store = memory.Memory(Path(self.enterContext(tempfile.TemporaryDirectory())))

    def add(self, words):
        store = self.store.rules
        store.add(words, "", store.mark, self.me)

    def test_shortest_active_distance_only_for_the_same_origin(self):
        self.add("Skip jobs more than 7 miles from Manchester in a straight line, unless they are remote.")
        self.add("Skip jobs more than 5 miles from Manchester in a straight line, unless they are remote.")
        self.add("Skip jobs more than 2 miles from London in a straight line, unless they are remote.")
        self.assertIn("5 miles", self.store._see_rules(self.me)["distance"])
        store = self.store.rules
        store.switch(1, False, store.mark, self.me)
        self.assertIn("7 miles", self.store._see_rules(self.me)["distance"])
        self.assertNotIn("distance", self.store._see_rules(self.me, True))

    def test_kilometres_and_remote_only(self):
        self.add("Skip jobs more than 9 km from Manchester in a straight line, unless they are remote.")
        self.assertIn("9 km", self.store._see_rules(self.me)["distance"])
        self.me["place"]["ways"] = ["remote"]
        self.assertFalse(self.store._see_rules(self.me).get("distance"))

    def test_visa_hint_does_not_publish_or_apply_the_private_note(self):
        self.add("For jobs abroad, show who pays for the visa.")
        seen = self.store._see_rules(self.me)
        self.assertIn("visa sponsorship", seen["kept"][0]["state"])
        self.assertFalse(self.store._see_rules(self.me, True)["kept"])
        self.assertEqual(rules.for_a_reader(self.store.rules.all(self.me)), [])


if __name__ == "__main__":
    unittest.main()
