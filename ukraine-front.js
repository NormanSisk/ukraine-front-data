// Ukraine front line and control areas, day by day. Shared by the Historical page layer (toolbar.js) and ukraine-war-map.html.
// Data: Ukraine Control Map by Project Owl (@UAControlMap, uacontrolmap.com), used with their permission.
//   history: made from their daily backups (only the front line and the control areas; see the format notes below). A daily job keeps
//            the copy at github.com/NormanSisk/ukraine-front-data current; /ukraine-front.json on the site is the fallback
//   today:   latest.kmz of github.com/owlmaps/UAControlMapBackups, read by the visitor's browser; only its first two folders are read
// History format: {start, origin, tracks:[[kind,name]], days:[[[track, edits]]]}. A day lists only the shapes that changed;
// edits = 0 (shape gone) or [[at, delete, items]] against the previous token list, applied last first. items: pairs (dx, dy) from the
// previous pair (the first from origin) and the marks "o" (outer ring), "i" (hole), "l" (line). Units: 1/10000 degree.
(function() {
  'use strict';
  if (window.apUaFront) return;
  var HISTORY = '/ukraine-front.json';
  var DAILY = 'https://raw.githubusercontent.com/NormanSisk/ukraine-front-data/main/ukraine-front.json';
  var LATEST = 'https://raw.githubusercontent.com/owlmaps/UAControlMapBackups/latest/latest.kmz';
  var DAY = 86400000, STEP = 100;          // a saved state every STEP days, so jumping about is quick
  var KINDS = ['uaback', 'unc', 'ruheld', 'uanew', 'runew'];      // drawing order, bottom first
  var RANK = { uaback: 2, unc: 1, ruheld: 3, uanew: 4, runew: 5 };      // which one answers for a spot when shapes overlap
  var STYLE = {
    ruheld: { line: '#a52714', fill: '#c0392b', alpha: 0.34, label: 'Russian-held' },
    runew: { line: '#880e4f', fill: '#ad1457', alpha: 0.62, label: 'Newer Russian advances' },
    uaback: { line: '#01579b', fill: '#1e88e5', alpha: 0.28, label: 'Retaken by Ukraine in 2022' },
    uanew: { line: '#b28900', fill: '#ffd600', alpha: 0.65, label: 'Newer Ukrainian gains' },
    unc: { line: '#757575', fill: '#bdbdbd', alpha: 0.45, label: 'Unconfirmed or disputed' }
  };

  // ── which shapes are kept, and as what (the same rules as tools\ukraine-owl\build_history.py) ──
  var RED = /^(A52714|880E4F|9C27B0|673AB7|C2185B|AD1457)$/, UA = /^(01579B|0288D1|FFD600|0F9D58|097138|1A237E|FFEA00)$/;
  var BACK = /^ukrainian (kharkiv|kherson|luhansk) counterattack$|retreat from kherson|initial invasion/i;
  var NEW = /advance|offensive|incursion|gains|captur/i, SKIP = /presence|transnistria|trench|dragon|tank ?ditch|fortif|position|^\[/i;
  function kindOf(folder, name, style, hasPoly, hasLine) {
    if (folder === 'front') return hasLine ? 'front' : null;
    if (!hasPoly || SKIP.test(name)) return null;
    if (/unconfirmed|disputed/i.test(name)) return 'unc';
    var col = (String(style).split('-')[1] || '').toUpperCase();
    if (RED.test(col)) return NEW.test(name) ? 'runew' : 'ruheld';
    if (UA.test(col)) return BACK.test(name) ? 'uaback' : 'uanew';
    return null;
  }

  // ── shapes ──
  var GEO = new WeakMap();
  function geom(tok) {          // token list -> {polys: [[ring, hole...]...], lines: [line...], box: [w, s, e, n]}, ring = [[lon, lat]...]
    var g = GEO.get(tok);
    if (g) return g;
    g = { polys: [], lines: [], box: [1e9, 1e9, -1e9, -1e9] };
    var ring = null, i, t, b = g.box;
    for (i = 0; i < tok.length; i++) {
      t = tok[i];
      if (t === 'o') { ring = []; g.polys.push([ring]); }
      else if (t === 'i') { ring = []; if (g.polys.length) g.polys[g.polys.length - 1].push(ring); }
      else if (t === 'l') { ring = []; g.lines.push(ring); }
      else if (ring) {
        var x = t[0] / 1e4, y = t[1] / 1e4;
        ring.push([x, y]);
        if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
      }
    }
    GEO.set(tok, g);
    return g;
  }
  function inside(x, y, g) {
    if (x < g.box[0] || x > g.box[2] || y < g.box[1] || y > g.box[3]) return false;
    for (var p = 0; p < g.polys.length; p++) {
      var poly = g.polys[p], inn = false, r, i;
      for (r = 0; r < poly.length; r++) {
        var ring = poly[r], a = ring[ring.length - 1];
        for (i = 0; i < ring.length; i++) {
          var q = ring[i];
          if ((a[1] > y) !== (q[1] > y) && x < (q[0] - a[0]) * (y - a[1]) / (q[1] - a[1]) + a[0]) inn = !inn;
          a = q;
        }
      }
      if (inn) return true;
    }
    return false;
  }

  // ── the history ──
  function decodeItems(items, origin) {
    var out = [], x = origin[0], y = origin[1], i = 0;
    while (i < items.length) {
      if (typeof items[i] === 'string') { out.push(items[i]); i++; }
      else { x += items[i]; y += items[i + 1]; out.push([x, y]); i += 2; }
    }
    return out;
  }
  function History(j) {
    var start = Date.parse(j.start + 'T00:00:00Z'), days = j.days, tracks = j.tracks, origin = j.origin;
    var cur = -1, state = {}, saved = {}, latest = null;
    var self = { start: start, n: days.length, last: days.length - 1 };
    function step(st, d) {      // the state of day d, from the state of day d - 1
      var ch = days[d], i;
      for (i = 0; i < ch.length; i++) {
        var t = ch[i][0], ed = ch[i][1];
        if (ed === 0) { delete st[t]; continue; }
        var tok = st[t] ? st[t].slice() : [], k;
        for (k = ed.length - 1; k >= 0; k--) tok.splice.apply(tok, [ed[k][0], ed[k][1]].concat(decodeItems(ed[k][2], origin)));
        st[t] = tok;
      }
    }
    function copy(o) { var c = {}, k; for (k in o) c[k] = o[k]; return c; }
    function go(d) {
      if (d < cur) { var s = Math.floor(d / STEP) * STEP; if (saved[s]) { state = copy(saved[s]); cur = s; } else { state = {}; cur = -1; } }
      while (cur < d) { cur++; step(state, cur); if (cur % STEP === 0 && !saved[cur]) saved[cur] = copy(state); }
    }
    self.date = function(d) { return new Date(start + d * DAY).toISOString().slice(0, 10); };
    self.dayOf = function(iso) { var t = Date.parse(iso + 'T00:00:00Z'); return isNaN(t) ? NaN : Math.round((t - start) / DAY); };
    var miss = {};
    (j.missing || []).forEach(function(d) { miss[d] = 1; });
    self.standIn = function(d) {      // the day whose saved map is shown for day d, or -1 when day d has its own map
      if (d >= self.last && latest) return -1;
      var i = Math.min(d, days.length - 1);
      while (i > 0 && miss[i]) i--;
      return i === d ? -1 : i;
    };
    self.frame = function(d) {      // [{kind, name, geom}] of day d, in drawing order
      d = Math.max(0, Math.min(self.last, Math.round(d)));
      var list = [];
      if (latest && d === self.last) list = latest.map(function(s) { return { kind: s[0], name: s[1], geom: geom(s[2]) }; });
      else {
        go(Math.min(d, days.length - 1));
        for (var t in state) list.push({ kind: tracks[t][0], name: tracks[t][1], geom: geom(state[t]) });
      }
      return list.sort(function(a, b) { return KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind); });
    };
    self.addLatest = function(l) {      // today's map read from Project Owl: it stands for the last day
      latest = l.shapes;
      self.latestDate = l.date;
      self.last = Math.max(days.length - 1, self.dayOf(l.date));
    };
    self.history = function(lat, lon) {      // [[day, kind or null]...]: what this spot was on the first day, and every change after it
      var st = {}, hit = {}, out = [], prev, d, t;
      function status() { var best = null, k; for (k in hit) if (hit[k] && (!best || RANK[tracks[k][0]] > RANK[best])) best = tracks[k][0]; return best; }
      for (d = 0; d < days.length; d++) {
        if (!days[d].length && d) continue;
        step(st, d);
        for (var i = 0; i < days[d].length; i++) {
          t = days[d][i][0];
          hit[t] = !!st[t] && tracks[t][0] !== 'front' && inside(lon, lat, geom(st[t]));
        }
        var now = status();
        if (!d || now !== prev) out.push([d, now]);
        prev = now;
      }
      if (latest) {
        var best = null;
        latest.forEach(function(s) { if (s[0] !== 'front' && inside(lon, lat, geom(s[2])) && (!best || RANK[s[0]] > RANK[best])) best = s[0]; });
        if (best !== prev) out.push([self.last, best]);
      }
      return out;
    };
    return self;
  }

  // The daily copy is used when it is there and recent. Otherwise the site's own copy is read too, and the one reaching further wins.
  function get(url, opts) {
    return fetch(url, opts).then(function(r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function(j) { if (!j || !j.days || !j.days.length) throw new Error('empty'); return j; });
  }
  function reach(j) { return Date.parse(j.start + 'T00:00:00Z') + (j.days.length - 1) * DAY; }
  function pick() {
    var opts = { referrerPolicy: 'no-referrer' };
    if (window.AbortSignal && AbortSignal.timeout) opts.signal = AbortSignal.timeout(8000);      // do not wait on a slow GitHub
    return get(DAILY, opts).then(function(d) {
      if (Date.now() - reach(d) < 3 * DAY) return d;
      return get(HISTORY).then(function(s) { return reach(s) > reach(d) ? s : d; }, function() { return d; });
    }, function() { return get(HISTORY); });
  }

  var histPromise = null;
  function load() {
    if (!histPromise) {
      histPromise = pick().then(function(j) { return History(j); })
        .catch(function(e) { histPromise = null; throw e; });
    }
    return histPromise;
  }

  // ── today's map ──
  function coords(el) {
    return (el.textContent || '').trim().split(/\s+/).map(function(s) { var a = s.split(','); return [Math.round(a[0] * 1e4), Math.round(a[1] * 1e4)]; });
  }
  function folderXml(text, name) {      // the whole <Folder> whose name this is, once it has fully arrived
    var m = new RegExp('<Folder>\\s*<name>\\s*' + name + '\\s*</name>', 'i').exec(text);
    if (!m) return null;
    var end = text.indexOf('</Folder>', m.index);
    return end < 0 ? null : text.slice(m.index, end + 9);
  }
  function readFolder(xml, folder, out) {
    var doc = new DOMParser().parseFromString(xml, 'application/xml'), pms = doc.getElementsByTagName('Placemark'), i, n, k;
    function text(el, tag) { var c = el.getElementsByTagName(tag)[0]; return c ? c.textContent.trim() : ''; }
    for (i = 0; i < pms.length; i++) {
      var p = pms[i], tok = [], polys = p.getElementsByTagName('Polygon'), lines = p.getElementsByTagName('LineString');
      if (folder === 'front') {
        for (n = 0; n < lines.length; n++) { tok.push('l'); [].push.apply(tok, coords(lines[n].getElementsByTagName('coordinates')[0])); }
      } else {
        for (n = 0; n < polys.length; n++) {
          ['outerBoundaryIs', 'innerBoundaryIs'].forEach(function(tag, inner) {
            var rings = polys[n].getElementsByTagName(tag);
            for (k = 0; k < rings.length; k++) { tok.push(inner ? 'i' : 'o'); [].push.apply(tok, coords(rings[k].getElementsByTagName('coordinates')[0])); }
          });
        }
      }
      var name = text(p, 'name').replace(/\s+/g, ' '), kind = kindOf(folder, name, text(p, 'styleUrl').replace(/^#/, ''), polys.length > 0, lines.length > 0);
      if (kind && tok.length) out.push([kind, name, tok]);
    }
  }
  var latestPromise = null;
  function latest() {      // {date: 'YYYY-MM-DD', shapes: [[kind, name, tokens]]}; stops the download once the two folders have arrived
    if (latestPromise) return latestPromise;
    latestPromise = (async function() {
      if (typeof DecompressionStream === 'undefined') throw new Error('this browser cannot open the file');
      var ctl = new AbortController(), res = await fetch(LATEST, { signal: ctl.signal, referrerPolicy: 'no-referrer' });
      if (!res.ok || !res.body) throw new Error('HTTP ' + res.status);
      var reader = res.body.getReader(), head = new Uint8Array(0);
      async function need(n) {
        while (head.length < n) {
          var r = await reader.read();
          if (r.done) throw new Error('short file');
          var j = new Uint8Array(head.length + r.value.length); j.set(head); j.set(r.value, head.length); head = j;
        }
      }
      await need(30);
      if (head[0] !== 0x50 || head[1] !== 0x4b) throw new Error('not a zip file');
      var off = 30 + (head[26] | head[27] << 8) + (head[28] | head[29] << 8);
      await need(off);
      var dos = head[12] | head[13] << 8;
      var date = [1980 + (dos >> 9), ('0' + ((dos >> 5) & 15)).slice(-2), ('0' + (dos & 31)).slice(-2)].join('-');
      var inflate = new DecompressionStream('deflate-raw'), writer = inflate.writable.getWriter(), rest = head.subarray(off);
      (async function() {
        try {
          await writer.write(rest);
          for (;;) { var r = await reader.read(); if (r.done) break; await writer.write(r.value); }
          await writer.close();
        } catch (e) { /* stopped early, or the next entry of the zip followed the end of this one */ }
      })();
      var out = inflate.readable.getReader(), dec = new TextDecoder(), text = '', front = null, areas = null;
      try {
        while (!front || !areas) {
          var r = await out.read();
          if (r.done) break;
          text += dec.decode(r.value, { stream: true });
          front = front || folderXml(text, 'Frontline');
          areas = areas || folderXml(text, 'Important Areas');
          if (text.length > 6e6) break;
        }
      } finally { ctl.abort(); out.cancel().catch(function() {}); }
      if (!areas) throw new Error('the areas were not found');
      var shapes = [];
      if (front) readFolder(front, 'front', shapes);
      readFolder(areas, 'areas', shapes);
      return { date: date, shapes: shapes };
    })().catch(function(e) { latestPromise = null; throw e; });
    return latestPromise;
  }

  window.apUaFront = { KINDS: KINDS, STYLE: STYLE, load: load, latest: latest, History: History };
})();
