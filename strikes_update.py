"""Bring ukraine-strikes.json up to date from ArmyInform's Ukrainian Strikes Map page (CC BY 4.0).

build_strikes.py reads their page as text, leaves the photos out and writes the list. This script points it at this folder and starts
from whichever copy reaches further, its own or the one on aeroplanimetry.com, so a list published by hand is picked up.
A refused request, a changed page, or a shorter or older list stops the run with nothing saved. A refusal is never worked round.

    python3 -I -B -X utf8 strikes_update.py
"""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_strikes as S

OUT = os.path.join(HERE, 'ukraine-strikes.json')
MESSAGE = os.path.join(HERE, 'strikes-message.txt')
SITE_COPY = 'https://www.aeroplanimetry.com/ukraine-strikes.json'
QUIET_DAYS = 21                # their list runs a few days behind; no new strike for longer than this is reported as a failure


def reach(j):
    return (j['last'], len(j['s']))


def read_own():
    if not os.path.exists(OUT):
        return None
    with io.open(OUT, encoding='utf-8') as f:
        return json.load(f)


def read_site():
    try:
        req = urllib.request.Request(SITE_COPY, headers={'User-Agent': 'site-check'})
        with urllib.request.urlopen(req, timeout=90) as r:
            data = r.read(5_000_000)
        j = json.loads(data)
        assert j['s'] and j['last']
        return j, data
    except Exception as e:      # the job can still carry on from its own copy
        print('the copy on the site could not be read: %s: %s' % (type(e).__name__, str(e)[:160]))
        return None, None


def main():
    own = read_own()
    site, raw = read_site()
    if site and (not own or reach(site) > reach(own)):
        with open(OUT, 'wb') as f:              # the builder compares the new list with this one
            f.write(raw)
        print('starting from the site: %d strikes to %s' % (len(site['s']), site['last']))
    with tempfile.TemporaryDirectory() as work:
        S.OUT, S.PAGE = OUT, os.path.join(work, 'page.html')
        sys.argv = ['build_strikes.py', '--fetch']
        S.main()
    new = read_own()
    if own and own['s'] == new['s']:
        print('nothing new')
        quiet = (dt.date.today() - dt.date.fromisoformat(new['last'])).days
        if quiet > QUIET_DAYS:
            sys.exit('no new strike in their list for %d days: has the map stopped or moved?' % quiet)
        return
    with io.open(MESSAGE, 'w', encoding='utf-8') as f:
        f.write('Strikes to %s, %d in all\n' % (new['last'], len(new['s'])))
    print('saved: %d strikes to %s' % (len(new['s']), new['last']))


if __name__ == '__main__':
    main()
