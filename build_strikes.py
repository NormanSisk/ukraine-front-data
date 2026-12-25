"""Makes stage\\ukraine-strikes.json from ArmyInform's "Ukrainian Strikes Map" page (CC BY 4.0, followed link required).

    python -I -B -X utf8 build_strikes.py            (from the page saved in download\\)
    python -I -B -X utf8 build_strikes.py --fetch    (save today's page first)

The records are a JSON array written into the page ("rawLocationsData = [...]"). The page is only read as text: nothing in it is run.
Photos are left out (their provenance is not stated). The licence and the findings are in NOTES.md.
"""
import datetime as dt
import gzip
import io
import json
import math
import os
import sys
from urllib.request import Request, urlopen

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, 'download', 'ukrainian-strikes-map.html')
OUT = os.path.join(HERE, 'stage', 'ukraine-strikes.json')
URL = 'https://armyinform.com.ua/en/ukrainian-strikes-map/'
T0 = dt.date(2022, 1, 1)
# records whose coordinates are plainly not where their place name and target are (found 2026-12-25): (date, place) -> moved to
# the point of the other records of the same place. Anything else that looks like this is only reported (LOOK) for a person to judge.
FIXES = {('2026-05-08', 'Rostov Oblast, Rostov-on-Don'), ('2026-05-24', 'Vladimir Oblast, Maryinka')}
KNOWN = {('2026-10-25', 'Perm Krai, Berezniki')}      # looked at and left: the point may be the company's other plant


def place_check(rows):
    at = {}
    for r in rows:
        at.setdefault(r[4], []).append(r)
    moved = 0
    for place, same in at.items():
        if len(same) < 2:
            continue
        la, lo = (sorted(r[i] for r in same)[len(same) // 2] for i in (1, 2))
        for r in same:
            if math.hypot((r[1] - la) * 111, (r[2] - lo) * 111 * math.cos(math.radians(la))) <= 150:
                continue
            key = ((T0 + dt.timedelta(days=r[0])).isoformat(), place)
            if key in FIXES:
                r[1], r[2] = la, lo
                moved += 1
            elif key not in KNOWN:
                print('LOOK: far from the other strikes of', place, '-', key[0], r[3], r[1], r[2])
    return moved


def fetch():
    req = Request(URL, headers={'User-Agent': 'map-viewer/1.0', 'Accept-Encoding': 'gzip'})
    with urlopen(req, timeout=60) as r:      # a refusal raises here: stop, do not work round it
        data = r.read(5_000_000)
        if r.headers.get('Content-Encoding') == 'gzip':
            data = gzip.decompress(data)
    os.makedirs(os.path.dirname(PAGE), exist_ok=True)
    io.open(PAGE, 'wb').write(data)
    print('page saved: %d bytes' % len(data))


def records(page):
    i = page.find('rawLocationsData = [')
    if i < 0:
        sys.exit('the records were not found: the page has changed')
    return json.JSONDecoder().raw_decode(page, page.index('[', i))[0]


def clean(x):
    return ' '.join(str(x or '').split())


def main():
    if '--fetch' in sys.argv:
        fetch()
    raw = records(io.open(PAGE, encoding='utf-8', errors='replace').read())
    rows, bad = [], []
    for n, r in enumerate(raw):
        try:
            d = dt.datetime.strptime(r['date'], '%d.%m.%Y').date()
            la, lo = float(r['lat']), float(r['lng'])
            if not (dt.date(2022, 2, 24) <= d <= dt.date.today() and -90 <= la <= 90 and -180 <= lo <= 180):
                raise ValueError('out of range')
        except (KeyError, TypeError, ValueError) as e:
            bad.append((n, str(e), r))
            continue
        rows.append([(d - T0).days, round(la, 4), round(lo, 4), clean(r.get('object')), clean(r.get('region')), clean(r.get('details'))])
    rows.sort()      # by date, then place and text: their page does not always list a day's records in the same order
    for b in bad:
        print('LOOK: record left out:', b[0], b[1], json.dumps(b[2], ensure_ascii=False)[:200])
    if len(bad) > 10 or len(rows) < 1000:
        sys.exit('STOPPED: %d good and %d bad records; nothing written' % (len(rows), len(bad)))
    if os.path.exists(OUT):
        old = json.load(io.open(OUT, encoding='utf-8'))
        if len(rows) < 0.98 * len(old['s']) or T0 + dt.timedelta(days=rows[-1][0]) < dt.date.fromisoformat(old['last']):
            sys.exit('STOPPED: fewer records or an older last date than the file already made; nothing written')
    moved = place_check(rows)
    j = {'source': 'ArmyInform (News Agency of the Ministry of Defence of Ukraine), Ukrainian Strikes Map', 'url': URL,
         'license': 'CC BY 4.0', 'changes': 'photos left out; reformatted; %d misplaced points moved' % moved, 't0': T0.isoformat(),
         'first': (T0 + dt.timedelta(days=rows[0][0])).isoformat(), 'last': (T0 + dt.timedelta(days=rows[-1][0])).isoformat(),
         'fields': ['day', 'lat', 'lon', 'target', 'place', 'report'], 's': rows}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    text = json.dumps(j, ensure_ascii=False, separators=(',', ':'))
    io.open(OUT, 'w', encoding='utf-8', newline='\n').write(text)
    print('%d records, %s to %s, %d bytes, %d points moved' % (len(rows), j['first'], j['last'], len(text.encode('utf-8')), moved))


if __name__ == '__main__':
    main()
