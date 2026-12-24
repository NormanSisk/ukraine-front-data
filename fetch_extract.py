"""Download Project Owl's daily Ukraine Control Map backups and keep only the front line and control areas.

Data: Ukraine Control Map by Project Owl, used with their permission. Credit @UAControlMap.
Each KMZ is read in memory, checked against the repository's git blob hash, and never written to disk; unit positions,
geolocations and every other folder are dropped. Re-running skips the days already saved.

    python -I -B -X utf8 fetch_extract.py <tree.json> <out-dir>
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

RAW = 'https://raw.githubusercontent.com/owlmaps/UAControlMapBackups/master/'
K = '{http://www.opengis.net/kml/2.2}'
WANTED = {'frontline': 'front', 'important areas': 'areas'}


def days_of(tree_path):
    """One file per day (the first), newest first."""
    days = {}
    for x in json.load(open(tree_path, encoding='utf-8'))['tree']:
        p = x['path']
        if x['type'] == 'blob' and p.endswith('.kmz') and '/' in p:
            s = p.split('/')[1][:6]
            if not s.isdigit():
                continue
            d = dt.date(2000 + int(s[:2]), int(s[2:4]), int(s[4:6])).isoformat()
            if d not in days or p < days[d]['path']:
                days[d] = {'path': p, 'sha': x['sha'], 'size': x['size']}
    return sorted(days.items(), reverse=True)


def coords(el):
    out = []
    for t in (el.text or '').split():
        a = t.split(',')
        out.append([round(float(a[0]), 5), round(float(a[1]), 5)])
    return out


def shapes_of(folder, kind):
    out = []
    for p in folder.findall(K + 'Placemark'):
        polys = []
        for g in p.iter(K + 'Polygon'):
            rings = [coords(c) for b in ('outerBoundaryIs', 'innerBoundaryIs') for o in g.findall(K + b) for c in o.iter(K + 'coordinates')]
            if rings:
                polys.append(rings)
        lines = [coords(c) for g in p.iter(K + 'LineString') for c in g.findall(K + 'coordinates')]
        if not polys and not lines:
            continue
        out.append({'folder': kind, 'name': (p.findtext(K + 'name') or '').strip(), 'style': (p.findtext(K + 'styleUrl') or '').lstrip('#'),
                    'desc': (p.findtext(K + 'description') or '').strip()[:600], 'polys': polys, 'lines': lines})
    return out


def extract(data):
    found, shapes = [], []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith('.kml'))
        with z.open(name) as f:
            for _, el in ET.iterparse(f, events=('end',)):
                if el.tag != K + 'Folder':
                    continue
                kind = WANTED.get((el.findtext(K + 'name') or '').strip().lower())
                if kind and kind not in found:
                    found.append(kind)
                    shapes += shapes_of(el, kind)
                el.clear()
                if len(found) == len(WANTED):
                    break
    return found, shapes


def one(day, info, out):
    target = os.path.join(out, day + '.json.gz')
    if os.path.exists(target):
        return day, 'have', 0, None
    err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(RAW + info['path'], headers={'User-Agent': 'site-check'})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read(40_000_000)
            sha = hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
            if sha != info['sha']:
                raise ValueError('hash mismatch (%d bytes, expected %d)' % (len(data), info['size']))
            found, shapes = extract(data)
            tmp = target + '.part'
            with gzip.open(tmp, 'wt', encoding='utf-8') as f:
                json.dump({'date': day, 'file': info['path'], 'found': found, 'shapes': shapes}, f, separators=(',', ':'), ensure_ascii=False)
            os.replace(tmp, target)
            return day, 'ok', len(data), None
        except Exception as e:  # network or a damaged file: retry, then report
            err = '%s: %s' % (type(e).__name__, str(e)[:160])
            time.sleep(5 * (attempt + 1))
    return day, 'fail', 0, err


def main():
    tree, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    days = days_of(tree)
    total = len(days)
    print('days', total, 'MB', round(sum(i['size'] for _, i in days) / 1e6), flush=True)
    done = got = 0
    fails = []
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for day, state, n, err in ex.map(lambda kv: one(kv[0], kv[1], out), days):
            done += 1
            got += n
            if state == 'fail':
                fails.append((day, err))
                print('FAIL', day, err, flush=True)
            if done == 60 or done % 200 == 0 or done == total:
                print('progress %d/%d, %d MB, %d failed, %d s' % (done, total, got // 1_000_000, len(fails), time.time() - t0), flush=True)
            if len(fails) >= 15:
                print('stopping: too many failures', flush=True)
                os._exit(1)
    print('finished; failed:', [d for d, _ in fails], flush=True)


if __name__ == '__main__':
    main()
