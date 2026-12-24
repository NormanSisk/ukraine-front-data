"""Pack the extracted days into the history file of the Ukraine front line layer.

    python -I -B -X utf8 build_history.py <extract-dir> <out.json>

Each shape is followed from day to day as a "track"; a day stores only the edits to the tracks that changed
(difflib opcodes over the vertex list), so a shape that did not move costs nothing. Coordinates are integers of
1/10000 degree (about 10 m); nothing is simplified. The result is decoded again and compared with the input.

Format: {v, built, start, origin:[x,y], tracks:[[kind,name]], days:[[[track, edits] ...] ...]}
  kind   front | ruheld | runew | uaback | uanew | unc
  edits  0 = the shape is gone; else [[at, delete, items] ...] against the previous version's token list, applied
         last edit first. items: numbers in pairs (dx, dy from the previous pair, the first from origin) and the
         marks "o" (outer ring), "i" (hole), "l" (line).
"""
import collections
import datetime as dt
import difflib
import glob
import gzip
import json
import math
import os
import re
import sys

ORIGIN = (340000, 480000)
RED = {'A52714', '880E4F', '9C27B0', '673AB7', 'C2185B', 'AD1457'}
UA = {'01579B', '0288D1', 'FFD600', '0F9D58', '097138', '1A237E', 'FFEA00'}
BACK = re.compile(r'^ukrainian (kharkiv|kherson|luhansk) counterattack$|retreat from kherson|initial invasion', re.I)
NEW = re.compile(r'advance|offensive|incursion|gains|captur', re.I)
SKIP = re.compile(r'presence|transnistria|trench|dragon|tank ?ditch|fortif|position|^\[', re.I)


def kind_of(s, unknown):
    name = ' '.join(s['name'].split())
    if s['folder'] == 'front':
        return 'front' if s['lines'] else None
    if not s['polys'] or SKIP.search(name):
        return None
    if re.search(r'unconfirmed|disputed', name, re.I):
        return 'unc'
    parts = s['style'].split('-')
    col = parts[1].upper() if len(parts) > 1 else ''
    if col in RED:
        return 'runew' if NEW.search(name) else 'ruheld'
    if col in UA:
        return 'uaback' if BACK.search(name) else 'uanew'
    unknown[(name, s['style'])] += 1
    return None


def tokens(s):
    def pt(p):
        return (round(p[0] * 10000), round(p[1] * 10000))
    out = []
    if s['folder'] == 'front':
        for line in s['lines']:
            out.append('l')
            out += [pt(p) for p in line]
    else:
        for poly in s['polys']:
            for i, ring in enumerate(poly):
                out.append('i' if i else 'o')
                out += [pt(p) for p in ring]
    return tuple(out)


def pack(items):
    out, x, y = [], ORIGIN[0], ORIGIN[1]
    for t in items:
        if isinstance(t, str):
            out.append(t)
        else:
            out += [t[0] - x, t[1] - y]
            x, y = t
    return out


def unpack(items):
    out, x, y, i = [], ORIGIN[0], ORIGIN[1], 0
    while i < len(items):
        if isinstance(items[i], str):
            out.append(items[i])
            i += 1
        else:
            x += items[i]
            y += items[i + 1]
            out.append((x, y))
            i += 2
    return out


def edits(old, new):
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return [[i1, i2 - i1, pack(new[j1:j2])] for op, i1, i2, j1, j2 in sm.get_opcodes() if op != 'equal']


def apply(old, ed):
    out = list(old)
    for at, n, items in reversed(ed):
        out[at:at + n] = unpack(items)
    return tuple(out)


def ring_km2(r):
    a = 0.0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        a += math.radians((x2 - x1) / 1e4) * (2 + math.sin(math.radians(y1 / 1e4)) + math.sin(math.radians(y2 / 1e4)))
    return abs(a * 6371.0088 ** 2 / 2)


def km2(tok):
    total, ring, sign = 0.0, [], 1
    for t in list(tok) + ['end']:
        if isinstance(t, str):
            if len(ring) > 2:
                total += sign * ring_km2(ring)
            ring, sign = [], -1 if t == 'i' else 1
        else:
            ring.append(t)
    return total


def main():
    src, out = sys.argv[1], sys.argv[2]
    files = sorted(glob.glob(os.path.join(src, '*.json.gz')))
    tracks, index, state, days, unknown, areas = [], {}, {}, [], collections.Counter(), []
    have = {}
    for f in files:
        with gzip.open(f, 'rt', encoding='utf-8') as fh:
            j = json.load(fh)
        have[j['date']] = j
    first, last = dt.date.fromisoformat(min(have)), dt.date.fromisoformat(max(have))
    # one pass to read the shapes of every day, a second to mend short gaps, a third to encode
    d, missing, per_day = first, [], []
    while d <= last:
        j = have.get(d.isoformat())
        if j is None:
            missing.append(d.isoformat())
            per_day.append(None)
            d += dt.timedelta(days=1)
            continue
        today, count = {}, collections.Counter()
        for s in j['shapes']:
            kind = kind_of(s, unknown)
            if not kind:
                continue
            name = ' '.join(s['name'].split())
            count[(kind, name)] += 1
            key = (kind, name, count[(kind, name)])
            if key not in index:
                index[key] = len(tracks)
                tracks.append([kind, name])
            today[index[key]] = tokens(s)
        per_day.append(today)
        d += dt.timedelta(days=1)

    for i in range(len(per_day)):      # a day without a file looks like the day before
        if per_day[i] is None:
            per_day[i] = dict(per_day[i - 1])
    # a large area that vanishes and comes back within six days is an editing slip on the source map: keep the last version meanwhile
    mended = []
    for t, (kind, name) in enumerate(tracks):
        if kind == 'front':
            continue
        for i in range(1, len(per_day)):
            if t in per_day[i] or t not in per_day[i - 1] or km2(per_day[i - 1][t]) < 1000:
                continue
            back = next((n for n in range(1, 7) if i + n < len(per_day) and t in per_day[i + n]), None)
            if back:
                for n in range(back):
                    per_day[i + n][t] = per_day[i - 1][t]
                mended.append((name, (first + dt.timedelta(days=i)).isoformat(), back))
    if mended:
        print('mended', mended)

    for today in per_day:
        changes = []
        for t, tok in today.items():
            if state.get(t) != tok:
                ed = edits(state.get(t, ()), tok)
                assert apply(state.get(t, ()), ed) == tok
                changes.append([t, ed])
        changes += [[t, 0] for t in state if t not in today]
        state = today
        days.append(changes)
        a = collections.Counter()
        for t, tok in today.items():
            k = tracks[t][0]
            a[k] += km2(tok) if k != 'front' else len(tok)
        areas.append(a)

    obj = {'v': 1, 'built': dt.date.today().isoformat(), 'start': first.isoformat(), 'origin': list(ORIGIN), 'tracks': tracks, 'days': days,
           'missing': [(dt.date.fromisoformat(x) - first).days for x in missing]}
    raw = json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    with open(out, 'wb') as fh:
        fh.write(raw)
    print('days', len(days), '| first', first, 'last', last, '| missing', len(missing), missing[:6])
    print('tracks', len(tracks), '| size %.2f MB, gzip %.2f MB' % (len(raw) / 1e6, len(gzip.compress(raw, 9)) / 1e6))
    if unknown:
        print('NOT CLASSIFIED', dict(unknown))
    # days on which a layer jumps and comes back within three days: probably an editing slip on the source map
    slips = collections.defaultdict(list)
    for k in ('front', 'ruheld', 'runew', 'uaback', 'uanew'):
        for i in range(1, len(areas) - 3):
            a, b = areas[i - 1][k], areas[i][k]
            if a and abs(b - a) > max(0.15 * a, 60) and any(abs(areas[i + n][k] - a) <= 0.03 * a for n in (1, 2, 3)):
                slips[k].append((first + dt.timedelta(days=i)).isoformat())
    print('possible slips', {k: (len(v), v[:8]) for k, v in slips.items()})
    for y in range(first.year, last.year + 1):
        i = (min(last, dt.date(y, 12, 31)) - first).days
        print(' end of', y, {k: round(v) for k, v in sorted(areas[i].items())})


if __name__ == '__main__':
    main()
