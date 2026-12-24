"""Add Project Owl's new daily backups to ukraine-front.json.

Front line data: Ukraine Control Map by Project Owl (@UAControlMap, uacontrolmap.com).
The job only adds: it keeps the days already in the file and appends the days that follow. It starts from whichever copy reaches
further, its own or the one published on aeroplanimetry.com, so an update made by hand on the site is picked up on the next run.
If anything looks wrong it stops with an error and changes nothing.

    python3 -I -B -X utf8 update.py
Environment: ACCEPT=true saves even when a check asks for a person to look (never when the decoding check fails).
"""
import collections
import datetime as dt
import gzip
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_history as B      # how shapes are sorted into kinds and packed
import fetch_extract as F      # how one daily file is downloaded, checked and read

OWL_REPO = 'https://github.com/owlmaps/UAControlMapBackups.git'
SITE_COPY = 'https://www.aeroplanimetry.com/ukraine-front.json'
OUT = os.path.join(HERE, 'ukraine-front.json')
MESSAGE = os.path.join(HERE, 'message.txt')
JUMP_KM2 = 500                 # a one-day change in Russian-held area larger than this needs a person
STALE_DAYS = 3                 # no new backup for longer than this is reported as a failure


def last_day(history):
    return dt.date.fromisoformat(history['start']) + dt.timedelta(days=len(history['days']) - 1)


def valid(history):
    if not (history.get('v') == 1 and history.get('days') and history.get('tracks') and history.get('origin') == list(B.ORIGIN)):
        raise ValueError('not a front line history file')
    return history


def read_own():
    if not os.path.exists(OUT):
        return None
    with open(OUT, encoding='utf-8') as f:
        return valid(json.load(f))


def read_site():
    try:
        req = urllib.request.Request(SITE_COPY, headers={'User-Agent': 'site-check'})
        with urllib.request.urlopen(req, timeout=90) as r:
            return valid(json.loads(r.read(20_000_000)))
    except Exception as e:      # the job can still carry on from its own copy
        print('the copy on the site could not be read: %s: %s' % (type(e).__name__, str(e)[:160]))
        return None


def owl_days(work):
    """[(iso day, {path, sha, size})], newest first, listed with plain git."""
    clone = os.path.join(work, 'owl.git')
    subprocess.run(['git', 'clone', '--quiet', '--bare', '--depth=1', '--filter=blob:none', '--single-branch', '--branch', 'master',
                    OWL_REPO, clone], check=True, timeout=900)
    out = subprocess.run(['git', '-C', clone, 'ls-tree', '-r', '--full-tree', 'HEAD'], check=True, capture_output=True,
                         encoding='utf-8', timeout=300).stdout
    tree = []
    for line in out.splitlines():
        meta, path = line.split('\t', 1)
        _, kind, sha = meta.split()
        tree.append({'type': kind, 'path': path, 'sha': sha, 'size': 0})
    listing = os.path.join(work, 'tree.json')
    with open(listing, 'w', encoding='utf-8') as f:
        json.dump({'tree': tree}, f)
    return F.days_of(listing)


def read_day(day, info, folder):
    """(shapes, None) or (None, why it cannot be used)."""
    _, state, _, err = F.one(day, info, folder)
    if state == 'fail':
        return None, '%s could not be read (%s)' % (day, err)
    with gzip.open(os.path.join(folder, day + '.json.gz'), 'rt', encoding='utf-8') as f:
        j = json.load(f)
    absent = {'front', 'areas'} - set(j['found'])
    if absent:
        return None, '%s has no %s folder: has the file layout changed?' % (day, ' or '.join(sorted(absent)))
    return j['shapes'], None


def decode(history):
    """The shapes on every day: [{track: tokens}]."""
    state, out = {}, []
    for changes in history['days']:
        for t, ed in changes:
            if ed == 0:
                state.pop(t, None)
            else:
                state[t] = B.apply(state.get(t, ()), ed)
        out.append(dict(state))
    return out


def append(old, upto, new_shapes):
    """The history with the days after its last one up to `upto`. Returns (history, days, index of the first new day, unknown shapes)."""
    start = dt.date.fromisoformat(old['start'])
    tracks = [list(t) for t in old['tracks']]
    seen, index = collections.Counter(), {}
    for t, (kind, name) in enumerate(tracks):
        seen[(kind, name)] += 1
        index[(kind, name, seen[(kind, name)])] = t
    per_day = decode(old)
    n_old, missing, unknown = len(per_day), list(old['missing']), collections.Counter()
    d = start + dt.timedelta(days=n_old)
    while d <= upto:
        shapes = new_shapes.get(d.isoformat())
        if shapes is None:                  # a day without a usable file looks like the day before
            missing.append(len(per_day))
            per_day.append(dict(per_day[-1]))
        else:
            today, count = {}, collections.Counter()
            for s in shapes:
                kind = B.kind_of(s, unknown)
                if not kind:
                    continue
                name = ' '.join(s['name'].split())
                count[(kind, name)] += 1
                key = (kind, name, count[(kind, name)])
                if key not in index:
                    index[key] = len(tracks)
                    tracks.append([kind, name])
                today[index[key]] = B.tokens(s)
            per_day.append(today)
        d += dt.timedelta(days=1)

    # A large area that vanishes and comes back within six days is an editing slip on the source map (the same rule as
    # build_history.py). Only the last week can still change.
    k = max(1, n_old - 6)
    for t, (kind, name) in enumerate(tracks):
        if kind == 'front':
            continue
        for i in range(k, len(per_day)):
            if t in per_day[i] or t not in per_day[i - 1] or B.km2(per_day[i - 1][t]) < 1000:
                continue
            back = next((n for n in range(1, 7) if i + n < len(per_day) and t in per_day[i + n]), None)
            if back:
                for n in range(back):
                    per_day[i + n][t] = per_day[i - 1][t]

    days, state = old['days'][:k], per_day[k - 1]
    for today in per_day[k:]:
        changes = []
        for t, tok in today.items():
            if state.get(t) != tok:
                changes.append([t, B.edits(state.get(t, ()), tok)])
        changes += [[t, 0] for t in state if t not in today]
        state = today
        days.append(changes)
    history = dict(old, days=days, tracks=tracks, missing=missing, built=dt.date.today().isoformat())
    return history, per_day, n_old, unknown


def held_km2(history, today):
    return sum(B.km2(tok) for t, tok in today.items() if history['tracks'][t][0] in ('ruheld', 'runew'))


def same_map(a, b):
    """Equal apart from the date it was built."""
    return a is not None and all(a.get(k) == b.get(k) for k in ('start', 'origin', 'tracks', 'days', 'missing'))


def main():
    accept = os.environ.get('ACCEPT', '').lower() == 'true'
    own, site = read_own(), read_site()
    if site and (not own or last_day(site) >= last_day(own)):
        base, source = site, 'the site'
    elif own:
        base, source = own, 'this repository'
    else:
        sys.exit('no history to start from')
    end = last_day(base)
    print('starting from %s: history to %s' % (source, end))

    problems, new_shapes = [], {}
    with tempfile.TemporaryDirectory() as work:
        days = owl_days(work)
        newest = dt.date.fromisoformat(days[0][0])
        new = sorted((d, i) for d, i in days if d > end.isoformat())
        print('newest backup: %s | days to add: %d' % (newest, max(0, (newest - end).days)))
        folder = os.path.join(work, 'days')
        os.makedirs(folder)
        for day, info in new:
            shapes, why = read_day(day, info, folder)
            if why:
                problems.append(why)
            else:
                new_shapes[day] = shapes

    if newest > end:
        history, per_day, n_old, unknown = append(base, newest, new_shapes)
        if unknown:
            problems.append('shape names or colors the builder does not know (left off the map): %s' % str(dict(unknown))[:400])
        start = dt.date.fromisoformat(history['start'])
        before = held_km2(history, per_day[n_old - 1])
        for i in range(n_old, len(per_day)):
            now = held_km2(history, per_day[i])
            print('%s: Russian-held shapes %+.0f km2' % (start + dt.timedelta(days=i), now - before))
            if abs(now - before) > JUMP_KM2:
                problems.append('Russian-held area moves %+.0f km2 on %s: a real event, or a redraw?' % (now - before, start + dt.timedelta(days=i)))
            before = now
    else:
        history, per_day = base, None

    if problems:
        print('LOOK AT THESE:')
        for p in problems:
            print(' -', p)
        if not accept:
            sys.exit('nothing saved. If the change is right, run the job again with "accept" ticked.')

    if same_map(own, history):
        print('nothing to add')
    else:
        data = json.dumps(history, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        if per_day is not None and decode(json.loads(data)) != per_day:
            sys.exit('STOPPED: the new file does not decode back to the source shapes. Nothing saved.')
        with open(OUT, 'wb') as f:
            f.write(data)
        with open(MESSAGE, 'w', encoding='utf-8') as f:
            f.write('Front line to %s\n' % last_day(history))
        print('saved: history to %s, %.2f MB' % (last_day(history), len(data) / 1e6))

    if (dt.date.today() - newest).days > STALE_DAYS:
        sys.exit('no new backup from Project Owl for %d days: have they stopped or moved them?' % (dt.date.today() - newest).days)


if __name__ == '__main__':
    main()
