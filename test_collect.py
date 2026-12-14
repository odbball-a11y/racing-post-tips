import os
import unittest
from playwright.sync_api import sync_playwright
from collect import check, discover, selections, runner_counts, AccessError


class TestCards(unittest.TestCase):
    def test_counts(self):
        card = dict(race=dict(raceId=123, raceTime='2026-12-14T13:00:00'),
                    runners=[dict(horseName='Blue', numberOfTips=2),
                             dict(horseName='Snow', numberOfTips=None)])
        doc = dict(props=dict(pageProps=dict(initialState=dict(racePage=dict(data=card)))))
        race = dict(date='2026-12-14', race_id='123')
        self.assertEqual(runner_counts(doc, race), {'Blue': 2, 'Snow': 0})
        self.assertTrue(check([], {'Blue': 2}))
        with self.assertRaises(ValueError):
            runner_counts(doc, dict(race, race_id='124'))

    def test_browser(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('RP_CHROMIUM'))
            page = browser.new_page()
            page.route('**/*', lambda r: r.fulfill(content_type='text/html', body="""
            <a href="/racecards/1/test/2026-12-14/123?q=1">13:00</a>
            <a href="/racecards/1/test/2026-12-14/123">Details</a>
            <a href="/racecards/1/test/2026-12-15/234">14:00</a>"""))
            races = discover(page, '2026-12-14')
            self.assertEqual(len(races), 1)
            self.assertEqual(races[0]['time'], '13:00')
            page.set_content("""<table><tr><th>Tipster</th><th>Selection</th></tr>
            <tr><td>Sam</td><td>Blue</td></tr><tr><td>Sam</td><td>Blue</td></tr>
            <tr><td>Jo</td><td>Blue</td></tr></table>""")
            pairs = selections(page, {'Blue': 2})
            self.assertEqual(pairs, [('Jo','Blue'), ('Sam','Blue')])
            self.assertFalse(check(pairs, {'Blue': 2}))
            page.route('**/*', lambda r: r.fulfill(status=406, content_type='text/html', body='Unavailable'))
            with self.assertRaises(AccessError):
                discover(page, '2026-12-14')
            browser.close()
