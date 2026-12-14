"""Daily public racecard selections, using the London race date."""
import argparse
import csv
import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from playwright.sync_api import Error, sync_playwright

INDEX = "https://www.racingpost.com/racecards/"
FIELDS = ['date', 'course', 'time', 'race_id', 'tipster', 'designation', 'horse', 'url']


class AccessError(Exception):
    pass


class Pace:
    """Keep Playwright processing network events while pausing between actions."""
    def __init__(self, page):
        self.page = page
        self.denied = None
        page.on('response', self.observe)

    def observe(self, response):
        request = response.request
        if (response.status in (403, 406, 429, 503)
                and request.resource_type in ('xhr', 'fetch')
                and urlsplit(response.url).hostname in ('www.racingpost.com', 'racingpost.com')
                and self.denied is None):
            self.denied = response.status

    def check(self):
        if self.denied:
            raise AccessError(f'HTTP {self.denied} from Racing Post during page loading. Stopping without retry.')

    def pause(self, seconds):
        self.check()
        print(f'Waiting {seconds}s', flush=True)
        for _ in range(seconds):
            self.page.wait_for_timeout(1000)
            self.check()


def delay_seconds(value):
    seconds = int(value)
    if seconds < 30:
        raise argparse.ArgumentTypeError('Allow at least 30 seconds between racecards')
    return seconds


def visit(page, url):
    response = page.goto(url, wait_until='domcontentloaded', timeout=45000)
    if response and response.status in (401, 403, 406, 429, 503):
        raise AccessError(f'HTTP {response.status} at {url}')
    if not response or not response.ok:
        raise ValueError(f'Could not load {url}')


def discover(page, day):
    visit(page, INDEX)
    if page.locator("#__NEXT_DATA__").count():
        races = schedule(json.loads(page.locator("#__NEXT_DATA__").text_content()), day)
        if races:
            return races
    page.locator(f'a[href*="/{day}/"][href*="/racecards/"]').first.wait_for(
        state="attached", timeout=20000)
    races = {}
    links = page.locator('a[href*="/racecards/"]').evaluate_all(
        "ls => ls.map(a => [a.href, a.innerText || a.textContent || ''])")
    for url, label in links:
        parsed = urlsplit(url)
        if parsed.hostname not in ('racingpost.com', 'www.racingpost.com'):
            continue
        match = re.fullmatch(rf"/racecards/\d+/([^/]+)/{day}/(\d+)/?", parsed.path)
        if match:
            course, rid = match.groups()
            stamp = re.search(r'\b\d{1,2}:\d{2}\b', label)
            if rid not in races or stamp:
                races[rid] = dict(date=day, course=course, race_id=rid,
                                  time=stamp[0] if stamp else '',
                                  url='https://www.racingpost.com' + parsed.path)
    if not races:
        raise AccessError(f"No races matched {day}")
    return list(races.values())


def save(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    with temp.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)
    print(f'{len(rows)} rows in {path}')


def state(doc):
    return doc['props']['pageProps']['initialState']


def schedule(doc, day):
    meetings = state(doc).get('meetings', {}).get('byDate', {}).get(day, {})
    cards = meetings.get('races', {}).get('byRaceId', {})
    result = []
    for rid, card in cards.items():
        path = card.get('raceUrl', '')
        if re.fullmatch(rf'/racecards/\d+/[\w-]+/{day}/{rid}/?', path) and not card.get('isAbandoned'):
            result.append(dict(date=day, course=card['meetingName'], time=card['startTime'],
                               race_id=rid, url='https://www.racingpost.com' + path))
    return sorted(result, key=lambda r: (r['time'], r['course']))


def runner_counts(doc, race):
    card = state(doc)['racePage']['data']
    if str(card['race']['raceId']) != race['race_id'] or not card['race']['raceTime'].startswith(race['date']):
        raise ValueError('Wrong race or date')
    if not card['runners']:
        raise ValueError('Runner list missing')
    return {r['horseName']: int(r['numberOfTips'] or 0) for r in card['runners']}


def clean(text):
    return ' '.join(text.split())


def split_tipster(value):
    match = re.search(r'\s*\(\s*(nap|nb)\s*\)$', value, re.I)
    if match:
        return value[:match.start()].strip(), match[1].upper()
    return value.strip(), ''


def parse_panel(text, counts):
    """Read the visible horse headings and the comma-separated lines below them."""
    if not counts:
        return []
    horses = {clean(h).casefold(): h for h in counts}
    alternatives = '|'.join(re.escape(h) for h in sorted(horses, key=len, reverse=True))
    header = re.compile(rf'(?<![a-z])({alternatives})\s*:\s*(\d+)\s*tips?\b', re.I)
    text = re.split(r'view more racecourse tips', text, flags=re.I)[0]
    text = re.sub(r'[ \t\xa0]+', ' ', text)
    matches = list(header.finditer(text))
    found = set()
    for i, match in enumerate(matches):
        horse = horses[match[1].casefold()]
        stop = matches[i+1].start() if i+1 < len(matches) else len(text)
        body = text[match.end():stop].strip()
        body = re.split(r'(?<!\d)\d+\s*/\s*\d+|\b(?:EVS|SP|EVENS)\b', body, flags=re.I)[0]
        body = re.sub(r'\s*\d+\s*$', '', body).strip()
        body = re.sub(r'\s*,\s*', ', ', body)
        body = re.sub(r'\s*\(\s*(nap|nb)\s*\)', r' (\1)', body, flags=re.I)
        names = [clean(n) for n in body.split('\n')[0].split(',')]
        if len(names) != int(match[2]):
            continue
        for raw in names:
            name, label = split_tipster(raw)
            if (0 < len(name) < 75 and any(c.isalpha() for c in name)
                    and not re.search(r'subscribe|reveal|view more|place a bet', name, re.I)):
                found.add((name, horse, label))
    return sorted(found)


def selections(page, counts):
    tab = page.get_by_text(re.compile(r'^\s*Tips\s*\+?\s*$', re.I))
    for element in tab.all():
        if element.is_visible() and not element.evaluate("e => !!e.closest('a[href]')"):
            element.click(timeout=4500)
            break
    for _ in range(20):
        picks = parse_panel(page.locator('body').inner_text(), counts)
        if picks and not check(picks, counts):
            return picks
        page.wait_for_timeout(350)
    return picks


def check(pairs, counts):
    return [f'{h}: {actual} names for {count} tips' for h,count in counts.items()
            if (actual := sum(h == horse for _,horse,_ in pairs)) != count]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--headed', action='store_true')
    parser.add_argument('--sample', action='store_true', help='First race only')
    parser.add_argument('--html', type=Path, help='Inspect a saved racecard offline')
    parser.add_argument('--delay', type=delay_seconds, default=os.getenv('RP_DELAY_SECONDS', '30'),
                        help='Seconds to wait before each racecard (minimum and default 30)')
    args = parser.parse_args()
    day = datetime.now(ZoneInfo('Europe/London')).date().isoformat()
    folder = Path('reports' if args.sample or args.html else 'data')
    issues, totals, tips = [], [], []
    race = dict(race_id='index', url=INDEX)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed, executable_path=os.getenv('RP_CHROMIUM'))
        page = browser.new_page(timezone_id='Europe/London', java_script_enabled=not args.html)
        page.set_default_timeout(6000)
        pace = Pace(page)
        try:
            if args.html:
                page.route('**/*', lambda route: route.abort())
                page.set_content(args.html.read_text(encoding='utf-8'), wait_until='domcontentloaded')
                doc = json.loads(page.locator('#__NEXT_DATA__').text_content())
                info = state(doc)['racePage']['data']['race']
                day = info['raceTime'][:10]
                races = schedule(doc, day)
                save(folder / f'races_{day}.csv', races, list(races[0]))
                races = [r for r in races if r['race_id'] == str(info['raceId'])]
            else:
                races = discover(page, day)
                if args.sample:
                    races = races[:1]
                save(folder / f'races_{day}.csv', races, list(races[0]))
            for race in races:
                print(race['time'], race['course'], flush=True)
                try:
                    if not args.html:
                        pace.pause(args.delay)
                        visit(page, race['url'])
                        doc = json.loads(page.locator('#__NEXT_DATA__').text_content())
                    counts = runner_counts(doc, race)
                    totals.extend(dict(race, horse=h, tip_count=c) for h,c in counts.items())
                    if any(counts.values()):
                        if not args.html:
                            pace.pause(5)
                        pairs = selections(page, counts)
                        pace.check()
                        tips.extend(dict(race, tipster=n, horse=h, designation=label) for n,h,label in pairs)
                        errors = check(pairs, counts)
                        if errors:
                            raise ValueError(' | '.join(errors))
                except (Error, KeyError, TypeError, ValueError) as exc:
                    issues.append([race['race_id'], race['url'], str(exc)])
                    if len(issues) == 1 and not args.html:
                        Path('reports').mkdir(exist_ok=True)
                        page.screenshot(path='reports/card.png')
                pace.check()
        except (AccessError, Error, KeyError, TypeError, ValueError, IndexError) as exc:
            issues.append([race['race_id'], race['url'], str(exc)])
        finally:
            browser.close()
    if totals:
        save(folder / f'counts_{day}.csv', totals, list(totals[0]))
    if not tips and not issues:
        issues.append(['all', INDEX, 'No named tips found'])
    if issues:
        for issue in issues:
            print(*issue)
        save(Path('reports') / f'issues_{day}.csv',
             [dict(race_id=i, url=u, issue=e) for i,u,e in issues], ['race_id','url','issue'])
    if tips:
        path = Path('reports') / f'partial_{day}.csv' if issues else folder / f'tips_{day}.csv'
        save(path, tips, FIELDS)
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
