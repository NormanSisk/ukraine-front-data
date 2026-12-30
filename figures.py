"""Work out the war page's figures from ukraine-front.json and save them as ukraine-summary.json when they change.

The page (aeroplanimetry.com/ukraine-war-map.html) reads that file and fills in its table of areas, monthly chart,
yearly sentences and town list. The file holds dates, numbers and town names only.

The sums are those of the page's own builder (figures_lib.py, made from it). Town histories are read with the page's
own map engine (ukraine-front.js, run by towns.js).
"""
import datetime as dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import figures_lib as F

OUT = os.path.join(HERE, 'ukraine-summary.json')
MESSAGE = os.path.join(HERE, 'figures-message.txt')


def town_history():
    subprocess.run(['node', os.path.join(HERE, 'towns.js')], cwd=HERE, check=True, stdout=subprocess.DEVNULL)
    with open(os.path.join(HERE, 'towns-history.json'), encoding='utf-8') as f:
        return json.load(f)


F.town_history = town_history       # town_rows looks it up there


def build(hist):
    start = dt.date.fromisoformat(hist['start'])
    last = start + dt.timedelta(days=len(hist['days']) - 1)

    # Russian-held area at each year end and on the last day
    wanted = [dt.date(y, 12, 31) for y in range(start.year, last.year + 1) if dt.date(y, 12, 31) <= last]
    wanted = sorted(set(wanted + [last]))
    st = F.states(hist, set(wanted))
    share, now = [], 0.0
    for d in wanted:
        polys = []
        for t, tok in st[d].items():
            if hist['tracks'][t][0] in ('ruheld', 'runew'):
                polys += F.rings_of(tok)
        now = F.union_km2(polys)
        share.append([d.isoformat(), int(round(now, -2)), round(100 * now / F.UKRAINE_KM2, 1)])

    areas, removed = F.month_areas(F, hist)
    points = [(d, a) for d, a in areas if d >= dt.date(2023, 4, 30)]
    months = []
    for i, (d, a) in enumerate(points[1:]):
        v = a - points[i][1]
        months.append([d.isoformat(), round(v, 4), abs(int(round(v)))])

    held, never = F.town_rows()
    return {'v': 1, 'last': last.isoformat(), 'share': share,
            'held': {'km2': int(round(now, -3)), 'pct': int(round(100 * now / F.UKRAINE_KM2))},
            'years': {str(y): f for y, f in F.year_facts(areas, removed).items()},
            'months': months,
            'towns': [[name, first, since, at[0], at[1]] for name, first, since, at in held],
            'never': never}


def check(s):
    """A file that looks wrong is not saved: the page keeps yesterday's."""
    wrong = []
    if not all(50000 < km2 < 200000 for _, km2, _ in s['share']):
        wrong.append('an area total outside 50,000 to 200,000 km2: %s' % s['share'])
    if len(s['months']) < 40:
        wrong.append('only %d months' % len(s['months']))
    if len(s['towns']) < 5:
        wrong.append('only %d towns' % len(s['towns']))
    if wrong:
        sys.exit('figures NOT saved: ' + '; '.join(wrong))


def main():
    with open(os.path.join(HERE, 'ukraine-front.json'), encoding='utf-8') as f:
        summary = build(json.load(f))
    check(summary)
    data = json.dumps(summary, separators=(',', ':'), ensure_ascii=False) + '\n'
    old = None
    if os.path.exists(OUT):
        with open(OUT, encoding='utf-8') as f:
            old = f.read()
    if data == old:
        print('figures unchanged, to %s' % summary['last'])
        return
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(data)
    with open(MESSAGE, 'w', encoding='utf-8') as f:
        f.write('Figures to %s\n' % summary['last'])
    print('saved figures to %s, %.1f KB' % (summary['last'], len(data.encode('utf-8')) / 1e3))


if __name__ == '__main__':
    main()
