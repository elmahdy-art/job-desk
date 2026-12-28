"""UX regressions, using the same throwaway desks and offline browser as the main suite."""
import unittest
from unittest.mock import patch

from test_page import answers
import test_browser
import fake_boards
import fake_ais
from desk import server


class Review(test_browser.InBrowser):
    def guided(self, raw=None, width=390):
        return self.visit(raw, width=width, height=844, guided=True)

    def test_guided_form_keeps_values_and_shows_unsaved_errors(self):
        tab = self.guided()
        self.assertTrue(tab.js("document.querySelector('#titles').checkVisibility()"))
        self.assertFalse(tab.js("document.querySelector('#city').checkVisibility()"))
        tab.write("#name", "Grace")
        tab.click("#next-step")
        tab.write("#distance", "invalid")
        tab.click("#next-step")
        tab.click(test_browser.BUTTON)
        tab.until("document.activeElement.id==='distance'")
        tab.click("#all-steps")
        self.assertEqual(tab.value("#name"), "Grace")
        self.assertTrue(tab.js("document.querySelector('#jobs').checkVisibility()"))
        self.assertEqual(tab.sideways(), 0)

    def test_simulated_reading_cost_only_on_demo(self):
        self.enterContext(fake_ais.Played()).web("claude")
        raw = answers("sam", employers=fake_boards.ALL, reader={"model": "claude"})
        self.assertFalse(self.guided(raw).js("!!document.querySelector('.demo-label')?.checkVisibility()"))
        with patch.object(server.Desk, "demo", True):
            tab = self.guided(raw)
            self.assertIn("$0", tab.text(".demo-label"))
            tab.click(".top a[href='#today']")
            tab.click("#read")
            tab.until(test_browser.READ, 30)
            tab.click("#review-jobs summary")
            self.assertIn("$0", tab.text("#reading"))
            self.assertNotIn("You pay for that", tab.text("#reading"))

    def test_shortlist_and_consent(self):
        self.enterContext(fake_ais.Played()).web("claude")
        raw = answers("sam", employers=fake_boards.ALL, reader={"model": "claude"})
        tab = self.guided(raw)
        tab.click(".top a[href='#today']")
        tab.click("#read")
        tab.until(test_browser.READ, 30)
        for width in (320, 390, 1280):
            tab.size(width, 844)
            self.assertEqual(tab.sideways(), 0)
            self.assertLess(tab.box("#list .jobs h3")["top"], 744)
        self.assertFalse(tab.js("document.querySelector('#reading-press').checkVisibility()"))
        tab.click("#review-jobs summary")
        self.assertTrue(tab.js("document.querySelector('#reading-press').checkVisibility()"))
        self.assertIn("$", tab.text("#reading-about"))


if __name__ == "__main__":
    unittest.main()
