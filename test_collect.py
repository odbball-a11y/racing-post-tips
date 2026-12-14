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
            page.set_content("""<button onclick="document.querySelector('section').hidden=false">Tips +</button>
            <section hidden>Racing Post+ Tip SUBSCRIBE TO REVEAL
            <div>10 Duce Bigalow: 2 tips<div>POSTDATA (nap), The Irish Sun (nb)</div>15/8</div>
            <div>5 Land Of Punt: 1 tip<div>SPOTLIGHT</div>15/8</div>
            <div>4 Knockbrack Rambler: 1 tip<div>RP RATINGS (IRE)</div>25/1</div>
            VIEW MORE RACECOURSE TIPS</section>""")
            counts = {'Duce Bigalow': 2, 'Land Of Punt': 1, 'Knockbrack Rambler': 1}
            pairs = selections(page, counts)
            self.assertEqual(pairs, sorted([
                ('POSTDATA','Duce Bigalow','NAP'), ('The Irish Sun','Duce Bigalow','NB'),
                ('SPOTLIGHT','Land Of Punt',''), ('RP RATINGS (IRE)','Knockbrack Rambler','')]))
            self.assertFalse(check(pairs, counts))
            page.route('**/*', lambda r: r.fulfill(status=406, content_type='text/html', body='Unavailable'))
            with self.assertRaises(AccessError):
                discover(page, '2026-12-14')
            browser.close()

class TestDaily(unittest.TestCase):
    def test_private_output(self):
        import tempfile
        from unittest.mock import patch
        from pathlib import Path
        import daily
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(Path, 'home', return_value=Path(tmp)), patch.object(daily.subprocess, 'run') as launch:
                launch.return_value.returncode = 1
                self.assertEqual(daily.run(), 1)
                folder = launch.call_args.kwargs['cwd']
                self.assertEqual(folder.parent.parent, Path(tmp)/'Downloads'/'Racing Post Tips')
                self.assertTrue((folder/'run.log').is_file())
