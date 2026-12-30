"""Made by sync.py from the builder of the war page: do not edit here."""
import datetime as dt
import json
import math
import os

import build_history as B

HERE = os.path.dirname(os.path.abspath(__file__))


UKRAINE_KM2 = 603500


def states(hist, wanted):
    """{date: {track: tokens}} for the wanted dates."""
    start = dt.date.fromisoformat(hist['start'])
    state, out = {}, {}
    for d, changes in enumerate(hist['days']):
        for t, ed in changes:
            if ed == 0:
                state.pop(t, None)
            else:
                state[t] = B.apply(state.get(t, ()), ed)
        day = start + dt.timedelta(days=d)
        if day in wanted:
            out[day] = dict(state)
    return out


def rings_of(tok):
    polys, ring = [], None
    for t in tok:
        if t == 'o':
            ring = []
            polys.append([ring])
        elif t == 'i':
            ring = []
            polys[-1].append(ring)
        elif t == 'l':
            ring = None
        elif ring is not None:
            ring.append((t[0] / 1e4, t[1] / 1e4))
    return polys


def union_km2(polys, step=0.005):
    rows = {}
    for poly in polys:
        edges = [(a, b) for ring in poly for a, b in zip(ring, ring[1:] + ring[:1]) if a[1] != b[1]]
        if not edges:
            continue
        lo = min(min(a[1], b[1]) for a, b in edges)
        hi = max(max(a[1], b[1]) for a, b in edges)
        cross = {}
        for a, b in edges:
            k0 = math.ceil(min(a[1], b[1]) / step - 0.5)
            k1 = math.ceil(max(a[1], b[1]) / step - 0.5)
            for k in range(k0, k1):
                y = (k + 0.5) * step
                cross.setdefault(k, []).append(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]))
        for k, xs in cross.items():
            xs.sort()
            rows.setdefault(k, []).extend(zip(xs[::2], xs[1::2]))
    total = 0.0
    for k, spans in rows.items():
        y = (k + 0.5) * step
        spans.sort()
        length, end = 0.0, -1e9
        for a, b in spans:
            if b > end:
                length += b - max(a, end)
                end = b
        total += length * 111.320 * math.cos(math.radians(y)) * step * 111.132
    return total


REDRAWN = ('2023-04-13', '2023-04-25', '2023-04-30')


TOWNS = ['Soledar', 'Bakhmut', 'Marinka', 'Robotyne', 'Ocheretyne', 'Avdiivka', 'Vovchansk', 'Krasnohorivka', 'Novohrodivka', 'Vuhledar', 'Selydove',
         'Toretsk', 'Kurakhove', 'Velyka Novosilka', 'Chasiv Yar', 'Siversk', 'Pokrovsk', 'Huliaipole', 'Myrnohrad', 'Kostiantynivka', 'Orikhiv',
         'Sloviansk', 'Kramatorsk', 'Zaporizhzhia']


def long_date(d):
    d = dt.date.fromisoformat(d) if isinstance(d, str) else d
    return '%s %d, %d' % (d.strftime('%B'), d.day, d.year)


def month_areas(P, hist):
    """[[date, km2]] on the first day, at each month's end and on the last day; and the km2 removed by the redrawing."""
    start = dt.date.fromisoformat(hist['start'])
    last = start + dt.timedelta(days=len(hist['days']) - 1)
    ends, d = [start], dt.date(start.year, start.month, 1)
    while True:
        nxt = dt.date(d.year + d.month // 12, d.month % 12 + 1, 1)
        if nxt - dt.timedelta(days=1) >= last:
            break
        ends.append(nxt - dt.timedelta(days=1))
        d = nxt
    ends.append(last)
    redraw = [dt.date.fromisoformat(x) for x in REDRAWN]
    wanted = set(ends) | set(redraw) | set(x - dt.timedelta(days=1) for x in redraw)
    st = P.states(hist, wanted)
    cache = {}

    def area(day):
        if day not in cache:
            cache[day] = P.union_km2([p for t, tok in st[day].items() if hist['tracks'][t][0] in ('ruheld', 'runew') for p in P.rings_of(tok)])
        return cache[day]
    removed = sum(area(x) - area(x - dt.timedelta(days=1)) for x in redraw)
    return [[x, area(x)] for x in ends], removed


def town_rows():
    hist = town_history()
    places = json.load(open(os.path.join(HERE, 'towns.json'), encoding='utf-8'))
    held, never = [], []
    for name in TOWNS:
        h = hist[name]
        ru = [k in ('ruheld', 'runew') for _, k in h]
        if not any(ru):
            never.append(name)
            continue
        if not ru[-1]:
            continue        # changed back: not a row of this table
        i = len(h) - 1
        while i and ru[i - 1]:
            i -= 1
        first = None if ru[0] else h[ru.index(True)][0]
        held.append((name, first, h[i][0], places[name][:2]))
    held.sort(key=lambda r: (r[1] or '', r[2]))
    return held, never


def year_facts(areas, removed):
    """One record a year, from the measured areas: year_notes puts it into words here, and ukraine-summary.js on the page."""
    end = {}
    for d, a in areas:
        end[d.year] = (d, a)
    years = sorted(end)
    change = {}
    for y in years[1:]:
        change[y] = end[y][1] - end[y - 1][1] - (removed if y == 2023 else 0)
    full = {y: c for y, c in change.items() if end[y][0].month == 12 and end[y][0].day == 31}
    facts = {}
    for y, c in change.items():
        facts[y] = {'way': 'same' if abs(c) < 250 else 'grew' if c > 0 else 'shrank', 'up': bool(c >= 0),
                    'km2': int(round(abs(c), -2 if abs(c) >= 1000 else -1)),
                    'upto': None if y in full else end[y][0].isoformat(),
                    'most': bool(y in full and c == max(full.values()) and len(full) > 1)}
        if y == 2023:
            facts[y]['redrawn'] = int(round(-removed, -2))
    return facts
