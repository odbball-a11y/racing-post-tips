"""Daily public racecard selections, using the London race date."""
import argparse
import csv
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from playwright.sync_api import Error, sync_playwright

INDEX = "https://www.racingpost.com/racecards/"
FIELDS = ['date', 'course', 'time', 'race_id', 'tipster', 'horse', 'url']


class AccessError(Exception):
    pass


def visit(page, url):
    response = page.goto(url, wait_until='domcontentloaded', timeout=45000)
    if response and response.status in (401, 403, 406, 429):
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


def selections(page, counts):
    """Read explicitly labelled selections only. Never assign names from counts."""
    tab = page.get_by_text(re.compile(r'^Tips(?:\s*\(\d+\))?$', re.I))
    for element in tab.all():
        if element.is_visible() and element.evaluate(
                "e => !e.closest('a[href]') && !!e.closest('button,[role=tab],[role=button]')"):
            element.click()
            page.wait_for_timeout(900)
            break
    pairs = set()
    for table in page.locator('table:visible').all():
        rows = table.locator('tr').evaluate_all(
            "rs => rs.map(r => Array.from(r.cells, c => c.innerText.trim()))")
        if not rows:
            continue
        labels = [clean(x).lower() for x in rows[0]]
        source = next((i for i,x in enumerate(labels) if x in ('tipster','tipsters','tipped by')), None)
        horse = next((i for i,x in enumerate(labels) if x in ('selection','horse','runner')), None)
        if source is None or horse is None:
            continue
        for row in rows[1:]:
            if len(row) > max(source, horse):
                pairs.update((clean(n), clean(row[horse])) for n in row[source].splitlines())

    name = '[data-testid*="TipsterName" i], [data-sentry-component="TipsterName"], [class*="tipsterName" i]'
    for horse in counts:
        if not counts[horse]:
            continue
        link = page.locator('a[href*="/profile/horse/"]:visible').filter(
            has_text=re.compile(r'^\s*' + re.escape(horse) + r'\s*$', re.I))
        if not link.count():
            continue
        row = link.first.locator('xpath=ancestor::*[.//a[contains(@href,"/profile/horse/")] and '
                                 '(.//button[contains(translate(.,"TIP","tip"),"tip")] or '
                                 './/*[contains(@data-testid,"TipsterName")])][1]')
        if not row.count():
            continue
        horses = set(clean(n).casefold() for n in row.locator('a[href*="/profile/horse/"]').all_inner_texts() if clean(n))
        if horses != {horse.casefold()}:
            continue
        badge = row.get_by_role('button', name=re.compile(r'^\s*\d+\s*tips?$', re.I))
        if badge.count():
            badge.first.click()
            page.wait_for_timeout(500)
        pairs.update((clean(n), horse) for n in row.locator(name).all_inner_texts())
        page.keyboard.press('Escape')
    lookup = {h.casefold(): h for h in counts}
    return sorted({(n, lookup[h.casefold()]) for n,h in pairs if h.casefold() in lookup
                   and any(c.isalpha() for c in n) and not re.fullmatch(r'\d+\s*tips?', n, re.I)})


def check(pairs, counts):
    return [f'{h}: {actual} names for {count} tips' for h,count in counts.items()
            if (actual := sum(h == horse for _,horse in pairs)) != count]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--headed', action='store_true')
    parser.add_argument('--sample', action='store_true', help='First race only')
    parser.add_argument('--html', type=Path, help='Inspect a saved racecard offline')
    args = parser.parse_args()
    day = datetime.now(ZoneInfo('Europe/London')).date().isoformat()
    folder = Path('reports' if args.sample or args.html else 'data')
    issues, totals, tips = [], [], []
    race = dict(race_id='index', url=INDEX)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed, executable_path=os.getenv('RP_CHROMIUM'))
        page = browser.new_page(timezone_id='Europe/London', java_script_enabled=not args.html)
        page.set_default_timeout(6000)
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
                        time.sleep(2)
                        visit(page, race['url'])
                        doc = json.loads(page.locator('#__NEXT_DATA__').text_content())
                    counts = runner_counts(doc, race)
                    totals.extend(dict(race, horse=h, tip_count=c) for h,c in counts.items())
                    if any(counts.values()):
                        pairs = selections(page, counts)
                        tips.extend(dict(race, tipster=n, horse=h) for n,h in pairs)
                        errors = check(pairs, counts)
                        if errors:
                            raise ValueError(' | '.join(errors))
                except (Error, KeyError, TypeError, ValueError) as exc:
                    issues.append([race['race_id'], race['url'], str(exc)])
                    if len(issues) == 1 and not args.html:
                        Path('reports').mkdir(exist_ok=True)
                        page.screenshot(path='reports/card.png')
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
