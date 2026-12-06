/* Behaviour of the dashboard page (inlined into dashboard/index.html by dashboard/build_dashboard.py).
   Vanilla JavaScript and hand-written SVG; no libraries, no network requests.
   The data are the CSV files of dashboard/data/, embedded in the page as text and parsed here, so the
   page and its downloads are the same numbers. Titles, alternative texts and annotations are written by
   the build script for every list and county; this file only chooses among them.
   Page state (list, sort, county, rule mode, highlighted pattern) lives in the URL hash. */
(function () {
  'use strict';

  var DATA = JSON.parse(document.getElementById('dash-data').textContent);
  var META = DATA.meta, TEXT = DATA.text, GEO = DATA.geo;
  var SVGNS = 'http://www.w3.org/2000/svg';
  var FONT = getComputedStyle(document.body).fontFamily;
  var TY = META.test_year, FY = META.fit_years[0] + '–' + META.fit_years[META.fit_years.length - 1];
  var YRS = META.years[0] + '–' + META.years[META.years.length - 1];
  var FLOOR = META.floor;

  // ------------------------------------------------------------ formatting (same rules as build_dashboard.py)
  function fx(x, d) {
    x = Number(x);
    var sign = x < 0 ? -1 : 1, a = Math.abs(x);
    if (a < 1e-6) a = 0;
    var r = Math.round(Number(String(a) + 'e' + d));
    var s = (r / Math.pow(10, d)).toFixed(d);
    return (sign < 0 && r !== 0 ? '-' : '') + s;
  }
  function pct(x, d) { return fx(Number(x) * 100, d === undefined ? 1 : d) + '%'; }
  function num(n) { return String(Math.round(Number(n))).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function ival(lo, hi) { return '[' + fx(lo * 100, 1) + ', ' + fx(hi * 100, 1) + ']'; }

  var VALUE_LABEL = {
    '35-40 mph': '35–40 mph', '45-50 mph': '45–50 mph',
    'not at intersection': 'not at an intersection', 'at intersection': 'at an intersection',
    'morning (6-9)': 'morning (6–9 h)', 'midday (10-15)': 'midday (10–15 h)', 'evening (16-19)': 'evening (16–19 h)',
    'night (20-23)': 'night (20–23 h)', 'late night (0-5)': 'late night (0–5 h)'
  };
  var VAR_LABEL = { road_class: 'Road class', speed_bin: 'Posted speed', light: 'Lighting',
    crossing_location: 'Crossing location', time_of_day: 'Time of day' };
  function vlabel(v) { return VALUE_LABEL[v] || v; }
  function parseItemset(s) {
    return s.split(' & ').map(function (p) { var i = p.indexOf('='); return [p.slice(0, i).trim(), p.slice(i + 1).trim()]; });
  }
  function comboLabel(items) { return items.map(function (it) { return vlabel(it[1]); }).join(' · '); }

  // ------------------------------------------------------------ CSV
  function parseCSV(text) {
    var rows = [], row = [], field = '', q = false, i, c;
    for (i = 0; i < text.length; i++) {
      c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else q = false; }
        else field += c;
      } else if (c === '"') q = true;
      else if (c === ',') { row.push(field); field = ''; }
      else if (c === '\n') { row.push(field); rows.push(row); row = []; field = ''; }
      else if (c !== '\r') field += c;
    }
    if (field !== '' || row.length) { row.push(field); rows.push(row); }
    return rows;
  }
  function csvTable(name) {
    var r = parseCSV(DATA.csv[name]), cols = r[0];
    return r.slice(2).map(function (x) { var o = {}; cols.forEach(function (c, i) { o[c] = x[i]; }); return o; });
  }

  var C1 = csvTable('c1_deaths_by_year.csv'), C2 = csvTable('c2_county_rates.csv'), C3 = csvTable('c3_single_conditions.csv');
  var PAT = { primary: [], roadway: [] }, BYKEY = { primary: {}, roadway: {} };
  csvTable('f1_patterns.csv').forEach(function (r) {
    var p = {
      list: r.list, rank: +r.rank, key: r.itemset, items: parseItemset(r.itemset),
      fit_count: +r.fit_count, fit_support: +r.fit_support, fit_lift: +r.fit_lift,
      obs_count: +r.obs_count, obs_support: +r.obs_support, obs_lift: +r.obs_lift,
      wl: +r.obs_wilson_low, wh: +r.obs_wilson_high, replicated: r.replicated === 'yes',
      bc: r.expected_by_construction === 'yes', ante: r.rule_antecedent, cons: r.rule_consequent,
      conf: r.rule_confidence === '' ? null : +r.rule_confidence, stab: {}, grp: {}
    };
    PAT[r.list].push(p); BYKEY[r.list][p.key] = p;
  });
  csvTable('f3_stability.csv').forEach(function (r) {
    var p = BYKEY[r.list][r.itemset];
    META.years.forEach(function (y) {
      p.stab[y] = { s: +r['support_' + y], k: +r['count_' + y], n: +r['denominator_' + y], lift: +r['lift_' + y] };
    });
    p.present = r.present_in_all_fit_years === 'yes'; p.owes = r.owes_place_to_year;
  });
  csvTable('f4_county_groups.csv').forEach(function (r) {
    BYKEY[r.list][r.itemset].grp[r.county_group === 'five most populous' ? 'big' : 'other'] =
      { n: +r.group_deaths, k: +r.deaths_with_pattern, s: +r.share, lift: +r.lift };
  });
  var A1 = { primary: {}, roadway: {} };
  csvTable('a1_county_by_pattern.csv').forEach(function (r) {
    var a = A1[r.list][r.area] || (A1[r.list][r.area] = { n: +r.area_deaths_in_scope, name: r.area_name, rows: {} });
    a.rows[+r.rank] = { k: +r.deaths_with_pattern, s: r.share === '' ? null : +r.share,
      wl: r.wilson_low === '' ? null : +r.wilson_low, wh: r.wilson_high === '' ? null : +r.wilson_high };
  });
  var A2 = { primary: [], roadway: [] };
  csvTable('a2_countermeasures.csv').forEach(function (r) {
    A2[r.list].push({ rank: +r.rank, key: r.itemset, marks: META.families.map(function (f) { return +r[f]; }) });
  });
  var F2 = {};
  csvTable('f2_trust.csv').forEach(function (r) { (F2[r.list] || (F2[r.list] = {}))[r.measure] = r; });
  var AREA_NAME = {};
  META.areas.forEach(function (a) { AREA_NAME[a[0]] = a[1]; });

  // ------------------------------------------------------------ state and URL
  var DEF = { list: 'primary', sort: 'lift', county: 'state', rule: false, hl: null };
  var S = Object.assign({}, DEF);
  function readHash() {
    var h = location.hash.replace(/^#/, '');
    if (h.indexOf('=') < 0) return false;
    var o = Object.assign({}, DEF);
    h.split('&').forEach(function (kv) {
      var i = kv.indexOf('='); if (i < 0) return;
      var k = kv.slice(0, i), v = decodeURIComponent(kv.slice(i + 1));
      if (k === 'list' && PAT[v]) o.list = v;
      if (k === 'sort' && ['lift', 'fit', 'obs'].indexOf(v) >= 0) o.sort = v;
      if (k === 'county' && AREA_NAME[v]) o.county = v;
      if (k === 'rule') o.rule = v === '1';
      if (k === 'hl') o.hl = v;
    });
    S = o;
    return true;
  }
  function writeHash() {
    var parts = ['list=' + S.list, 'sort=' + S.sort, 'county=' + S.county, 'rule=' + (S.rule ? 1 : 0)];
    if (S.hl) parts.push('hl=' + encodeURIComponent(S.hl));
    try { history.replaceState(null, '', '#' + parts.join('&')); } catch (e) { /* file:// in some browsers */ }
  }
  function setState(ch) { Object.assign(S, ch); writeHash(); syncControls(); render(); }

  function ordered() {
    var key = { lift: 'fit_lift', fit: 'fit_support', obs: 'obs_support' }[S.sort];
    return PAT[S.list].slice().sort(function (a, b) { return (b[key] - a[key]) || (a.rank - b.rank); });
  }
  function rowLabel(p, allowRule) {
    if (allowRule && S.rule && p.ante) {
      var a = parseItemset(p.ante).map(function (i) { return vlabel(i[1]); }).join(' and ');
      var c = parseItemset(p.cons).map(function (i) { return vlabel(i[1]); }).join(' and ');
      return 'If ' + a + ', then ' + c + ' (confidence ' + fx(p.conf, 2) + ')';
    }
    return comboLabel(p.items);
  }

  // ------------------------------------------------------------ SVG and text helpers
  function el(tag, attrs, parent, text) {
    var e = document.createElementNS(SVGNS, tag);
    for (var k in attrs) if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function h(tag, attrs, parent, text) {
    var e = document.createElement(tag);
    for (var k in attrs) if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  var canvas = document.createElement('canvas').getContext('2d');
  function tw(text, size, weight) { canvas.font = (weight || 400) + ' ' + size + 'px ' + FONT; return canvas.measureText(text).width; }
  function wrap(text, maxW, size, weight) {
    var words = text.split(' '), lines = [], line = '';
    words.forEach(function (w) {
      var t = line ? line + ' ' + w : w;
      if (line && tw(t, size, weight) > maxW) { lines.push(line); line = w; } else line = t;
    });
    if (line) lines.push(line);
    return lines;
  }
  function textLines(g, lines, x, y, cls, lh, anchor) {
    var t = el('text', { x: x, y: y, 'class': cls, 'text-anchor': anchor || 'start' }, g);
    lines.forEach(function (l, i) { el('tspan', { x: x, dy: i ? lh : 0 }, t, l); });
    return t;
  }
  function diamond(g, x, y, r, attrs) {
    attrs.d = 'M' + x + ' ' + (y - r) + 'L' + (x + r) + ' ' + y + 'L' + x + ' ' + (y + r) + 'L' + (x - r) + ' ' + y + 'Z';
    return el('path', attrs, g);
  }
  function swatch(li, draw) {
    var s = el('svg', { width: 18, height: 14, 'aria-hidden': 'true', focusable: 'false' }, li);
    draw(s);
    return s;
  }
  function legend(parent, items) {
    var ul = h('ul', { 'class': 'legend', 'aria-hidden': 'true' }, parent);
    items.forEach(function (it) { var li = h('li', {}, ul); swatch(li, it[0]); h('span', {}, li, it[1]); });
    return ul;
  }
  function axisTicks(max) {
    var step = max <= 0.12 ? 0.02 : max <= 0.3 ? 0.05 : 0.1, t = [];
    for (var v = 0; v <= max + 1e-9; v += step) t.push(Math.round(v * 1000) / 1000);
    return t;
  }

  // ------------------------------------------------------------ chart object: hover, roving focus, readout
  function Chart(id) {
    var self = this;
    this.id = id;
    this.el = document.getElementById('chart-' + id);
    this.readout = document.getElementById('tip-' + id);
    this.marks = []; this.idx = -1;
    this.tip = null;
    this.el.addEventListener('keydown', function (e) { self.key(e); });
    this.el.addEventListener('focus', function (e) {
      if (e.target !== self.el) return;
      if (self.marks.length) self.show(self.idx < 0 ? 0 : self.idx, true);
    });
    this.el.addEventListener('blur', function () { self.hide(); });
    this.el.addEventListener('mouseleave', function () { if (document.activeElement !== self.el) self.hide(); });
  }
  Chart.prototype.reset = function () {
    while (this.el.firstChild) this.el.removeChild(this.el.firstChild);
    this.marks = []; this.focusBoxes = [];
    this.tip = h('div', { 'class': 'tip', 'aria-hidden': 'true', hidden: '' }, this.el);
  };
  // mark: {svg, box:[x,y,w,h], hit: element, text, onSelect, html: element (instead of svg box)}
  Chart.prototype.add = function (m) {
    var self = this, i = this.marks.length;
    this.marks.push(m);
    if (m.hit) {
      m.hit.addEventListener('mouseenter', function () { self.show(i, false); });
      m.hit.addEventListener('click', function () { self.idx = i; if (m.onSelect) m.onSelect(); });
    }
    return m;
  };
  Chart.prototype.hover = function (hit, text) {      // pointer-only extra (map polygons)
    var self = this;
    hit.addEventListener('mouseenter', function () { self.floatTip(hit, text); self.readout.textContent = text; });
    hit.addEventListener('mouseleave', function () { self.tip.hidden = true; });
  };
  Chart.prototype.floatTip = function (target, text) {
    var c = this.el.getBoundingClientRect(), r = target.getBoundingClientRect();
    this.tip.textContent = text; this.tip.hidden = false;
    var w = this.tip.offsetWidth;
    var left = Math.max(0, Math.min(r.left - c.left, c.width - w));
    this.tip.style.left = left + 'px';
    this.tip.style.top = (r.bottom - c.top + 6) + 'px';
  };
  Chart.prototype.show = function (i, focus) {
    if (!this.marks.length) return;
    i = Math.max(0, Math.min(i, this.marks.length - 1));
    var m = this.marks[i];
    this.clearFocus();
    if (focus || document.activeElement === this.el) {
      this.idx = i;
      if (m.html) m.html.classList.add('focused');
      else if (m.svg) {
        var b = m.box;
        this.focusBoxes.push(el('rect', { 'class': 'focus-box', x: b[0] - 3, y: b[1] - 3, width: b[2] + 6, height: b[3] + 6 }, m.svg));
      }
    }
    this.floatTip(m.hit || m.html, m.text);
    this.readout.textContent = m.text;
  };
  Chart.prototype.clearFocus = function () {
    (this.focusBoxes || []).forEach(function (b) { if (b.parentNode) b.parentNode.removeChild(b); });
    this.focusBoxes = [];
    this.marks.forEach(function (m) { if (m.html) m.html.classList.remove('focused'); });
  };
  Chart.prototype.hide = function () {
    this.clearFocus();
    if (this.tip) this.tip.hidden = true;
  };
  Chart.prototype.key = function (e) {
    if (e.target !== this.el || !this.marks.length) return;
    var i = this.idx < 0 ? 0 : this.idx, k = e.key;
    if (k === 'ArrowDown' || k === 'ArrowRight') i++;
    else if (k === 'ArrowUp' || k === 'ArrowLeft') i--;
    else if (k === 'Home') i = 0;
    else if (k === 'End') i = this.marks.length - 1;
    else if (k === 'Enter' || k === ' ') {
      var m = this.marks[i]; if (m && m.onSelect) { m.onSelect(); } e.preventDefault(); return;
    } else if (k === 'Escape') {
      this.hide(); this.readout.textContent = '';
      if (S.hl) setState({ hl: null });
      e.preventDefault(); return;
    } else return;
    e.preventDefault();
    this.show(i, true);
  };
  Chart.prototype.refocus = function () {
    if (document.activeElement === this.el && this.marks.length) this.show(this.idx < 0 ? 0 : this.idx, true);
  };
  Chart.prototype.width = function () { return Math.max(260, this.el.clientWidth); };

  function toggleHl(key) { setState({ hl: S.hl === key ? null : key }); }

  // ------------------------------------------------------------ row layout shared by F1, F3, F4, A1
  function rowLayout(W, labels, opts) {
    var wide = W >= (opts.wideAt || 700), size = 13, lh = 16;
    var labelW = wide ? Math.max(220, Math.min(opts.labelMax || 360, W * 0.36)) : W - 4;
    var rows = [], y = opts.top;
    labels.forEach(function (lab, i) {
      var lines = wrap(lab, labelW - 12, size);
      var extra = !wide && opts.narrowExtra ? opts.narrowExtra(i) : null;
      if (extra) lines = lines.concat(wrap(extra, labelW - 12, 12));
      var hgt = wide ? Math.max(opts.rowMin || 28, lines.length * lh + 10) : lines.length * lh + (opts.narrowMarks || 26);
      rows.push({ y: y, h: hgt, lines: lines, extraFrom: extra ? lines.length - wrap(extra, labelW - 12, 12).length : lines.length,
        markY: wide ? y + hgt / 2 : y + lines.length * lh + (opts.narrowMarks || 26) / 2 });
      y += hgt;
    });
    return { wide: wide, labelW: labelW, rows: rows, height: y, lh: lh };
  }
  function drawRowLabel(g, r, x, lh, wide, hl) {
    var y0 = wide ? r.y + r.h / 2 - (r.lines.length - 1) * lh / 2 + 4 : r.y + 13;
    var t = el('text', { x: x, y: y0, 'class': 'lbl' }, g);
    r.lines.forEach(function (l, i) {
      el('tspan', { x: x, dy: i ? lh : 0, 'class': i >= r.extraFrom ? 'lbl-2' : null, 'font-weight': hl && i < r.extraFrom ? 700 : null }, t, l);
    });
  }

  // ------------------------------------------------------------ C1
  var charts = {};
  function renderC1() {
    var c = charts.C1; c.reset();
    var W = c.width(), H = 300, top = 40, bottom = 28, left = 44, right = 8;
    legend(c.el, [
      [function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--series-1)' }, s); }, 'In scope, ' + FY + ' (urban, non-freeway)'],
      [function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--series-2)' }, s); el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'url(#tex-surface)' }, s); }, 'In scope, ' + TY + ' (provisional)'],
      [function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--context)' }, s); }, 'Outside the analysis population (rural, interstate or freeway, not coded)']
    ]);
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'aria-hidden': 'true' }, c.el);
    var max = 0; C1.forEach(function (r) { max = Math.max(max, +r.deaths_all); });
    var step = max > 600 ? 200 : max > 150 ? 50 : 20, ymax = Math.ceil(max / step) * step;
    var y = function (v) { return top + (H - top - bottom) * (1 - v / ymax); };
    for (var t = 0; t <= ymax; t += step) {
      el('line', { x1: left, x2: W - right, y1: y(t), y2: y(t), 'class': 'grid' }, svg);
      el('text', { x: left - 6, y: y(t) + 4, 'class': 'axis', 'text-anchor': 'end' }, svg, num(t));
    }
    var band = (W - left - right) / C1.length, cw = Math.min(64, band * 0.5);
    C1.forEach(function (r) {
      var x = left + band * C1.indexOf(r) + (band - cw) / 2 - Math.min(14, band * 0.12);
      var prov = r.provisional === 'yes', all = +r.deaths_all, ins = +r.deaths_in_scope;
      el('rect', { x: x, y: y(ins), width: cw, height: y(0) - y(ins), fill: prov ? 'var(--series-2)' : 'var(--series-1)' }, svg);
      el('rect', { x: x, y: y(all), width: cw, height: y(ins) - y(all), fill: 'var(--context)' }, svg);
      if (prov) el('rect', { x: x, y: y(all), width: cw, height: y(0) - y(all), fill: 'url(#tex-surface)' }, svg);
      el('line', { x1: x, x2: x + cw, y1: y(ins), y2: y(ins), stroke: 'var(--surface)', 'stroke-width': 1.5 }, svg);
      el('text', { x: x + cw / 2, y: y(all) - 6, 'class': 'lbl', 'text-anchor': 'middle', 'font-weight': 600 }, svg, num(all));
      if (prov) el('text', { x: x + cw / 2, y: y(all) - 22, 'class': 'lbl-2', 'text-anchor': 'middle' }, svg, 'provisional');
      el('text', { x: x + cw + 4, y: y(ins / 2) + 4, 'class': 'lbl-2' }, svg, num(ins));
      el('text', { x: x + cw / 2, y: H - 8, 'class': 'axis', 'text-anchor': 'middle' }, svg, r.year);
      var hit = el('rect', { x: x - 4, y: top - 30, width: cw + 8 + 30, height: H - top + 30 - bottom, 'class': 'hit' }, svg);
      c.add({ svg: svg, box: [x, y(all), cw, y(0) - y(all)], hit: hit,
        text: r.year + (prov ? ' (provisional Annual Report File)' : ' (Final file)') + ': ' + num(all) + ' pedestrian deaths; ' +
          num(ins) + ' in scope (urban, non-freeway), ' + num(r.deaths_out_of_scope) + ' outside: ' + num(r.rural) + ' rural, ' +
          num(r.interstate_or_freeway) + ' interstate or freeway, ' + num(r.urban_rural_not_coded) + ' not coded.' });
    });
    el('text', { x: 0, y: 12, 'class': 'axis' }, svg, 'Deaths per year (the number beside each column is in scope)');
  }

  // ------------------------------------------------------------ C2
  var peek = null;
  function renderC2() {
    var c = charts.C2; c.reset();
    var grid = h('div', { 'class': 'c2-grid' }, c.el);
    var mapP = h('div', {}, grid), barP = h('div', {}, grid);
    // map
    h('h4', {}, mapP, 'Deaths per 100,000 residents per year, ' + YRS + ' (all roads)');
    var byClass = {};
    C2.forEach(function (r) { byClass[r.rate_class] = [r.class_rate_min, r.class_rate_max]; });
    var items = [];
    [1, 2, 3, 4, 5].forEach(function (k) {
      if (!byClass[k]) return;
      items.push([function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--ramp-' + k + ')' }, s); },
        byClass[k][0] + '–' + byClass[k][1]]);
    });
    items.push([function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--ramp-2)' }, s); el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'url(#tex-ramp-2)' }, s); },
      'unstable: fewer than ' + META.unstable_below + ' deaths']);
    legend(mapP, items);
    var vb = GEO.viewBox, mw = mapP.clientWidth || 300;
    var svg = el('svg', { width: mw, height: Math.round(mw * vb[3] / vb[2]), viewBox: vb.join(' '), 'aria-hidden': 'true' }, mapP);
    var byF = {};
    C2.forEach(function (r) { byF[r.county_fips] = r; });
    var sel = S.county.length === 3 ? S.county : null;
    Object.keys(GEO.counties).sort().forEach(function (f) {
      var r = byF[f], k = r.rate_class;
      var g = el('g', {}, svg);
      el('path', { d: GEO.counties[f].d, fill: 'var(--ramp-' + k + ')', stroke: 'var(--surface)', 'stroke-width': 1.2,
        'vector-effect': 'non-scaling-stroke' }, g);
      if (r.unstable_rate === 'yes') el('path', { d: GEO.counties[f].d, fill: 'url(#tex-ramp-' + k + ')', stroke: 'none', 'pointer-events': 'none' }, g);
      var hit = el('path', { d: GEO.counties[f].d, fill: 'transparent', stroke: 'none', 'class': 'hit' }, g);
      c.hover(hit, countyText(r));
      hit.addEventListener('click', function () { setState({ county: f }); });
    });
    [sel, peek].forEach(function (f, i) {
      if (f && GEO.counties[f]) el('path', { d: GEO.counties[f].d, fill: 'none', 'class': i ? 'peek-county' : 'sel-county',
        'vector-effect': 'non-scaling-stroke', 'pointer-events': 'none' }, svg);
    });
    var unstable = C2.filter(function (r) { return r.unstable_rate === 'yes'; }).map(function (r) { return r.county_name; }).sort();
    h('p', { 'class': 'unstable-list' }, mapP, 'Unstable rates (' + unstable.length + ' counties, not ranked): ' + unstable.join(', ') + '.');
    // bars
    var total = 0, py = 0; C2.forEach(function (r) { total += +r.deaths_all; py += +r.person_years; });
    var stateRate = fx(100000 * total / py, 2);
    h('h4', {}, barP, 'Deaths ' + YRS + ', all roads: the fifteen counties with the most deaths; rate per 100,000 a year at the right (state ' + stateRate + ')');
    var top = C2.slice().sort(function (a, b) { return (b.deaths_all - a.deaths_all) || (a.county_name < b.county_name ? -1 : 1); });
    var shown = top.slice(0, 15), rest = top.slice(15);
    var rows = shown.map(function (r) { return { name: r.county_name, v: +r.deaths_all, r: r }; });
    var restSum = rest.reduce(function (s, r) { return s + (+r.deaths_all); }, 0);
    var restPy = rest.reduce(function (s, r) { return s + (+r.person_years); }, 0);
    rows.push({ name: 'the other ' + rest.length + ' counties', v: restSum, rest: true, rate: fx(100000 * restSum / restPy, 2) });
    if (sel && !shown.some(function (r) { return r.county_fips === sel; })) rows.push({ name: byF[sel].county_name + ' (selected)', v: +byF[sel].deaths_all, r: byF[sel] });
    var W = barP.clientWidth || 300, narrow = W < 420, labelW = narrow ? 0 : Math.min(150, W * 0.34), rateW = narrow ? 0 : 92;
    var rh = narrow ? 36 : 22, Hh = rows.length * rh + 10;
    var bs = el('svg', { width: W, height: Hh, viewBox: '0 0 ' + W + ' ' + Hh, 'aria-hidden': 'true' }, barP);
    var vmax = Math.max.apply(null, rows.map(function (r) { return r.v; }));
    var x0 = labelW, x1 = W - rateW - 44;
    rows.forEach(function (r, i) {
      var y = i * rh + 4, by = narrow ? y + 16 : y + 4, bh = narrow ? 12 : 13;
      var isSel = r.r && r.r.county_fips === sel;
      var rateTxt = r.rest ? r.rate : fx(r.r.rate_per_100k_per_year, 2) + (r.r.unstable_rate === 'yes' ? ' unstable' : '');
      if (narrow) el('text', { x: 0, y: y + 11, 'class': 'lbl', 'font-weight': isSel ? 700 : null }, bs, r.name + ' · rate ' + rateTxt);
      else {
        el('text', { x: labelW - 6, y: by + 11, 'class': 'lbl', 'text-anchor': 'end', 'font-weight': isSel ? 700 : null }, bs, r.name);
        el('text', { x: W, y: by + 11, 'class': 'lbl-2', 'text-anchor': 'end' }, bs, rateTxt);
      }
      var bw = (x1 - x0) * r.v / vmax;
      el('rect', { x: x0, y: by, width: Math.max(1, bw), height: bh, fill: r.rest ? 'var(--context)' : 'var(--ink-2)' }, bs);
      el('text', { x: x0 + bw + 4, y: by + 11, 'class': 'lbl-2' }, bs, num(r.v));
      if (isSel) el('rect', { x: 0, y: y, width: W, height: rh - 2, 'class': 'hl-box' }, bs);
      var hit = el('rect', { x: 0, y: y, width: W, height: rh, 'class': 'hit' }, bs);
      var text = r.rest ? 'The other ' + rest.length + ' counties: ' + num(r.v) + ' deaths (' + pct(r.v / total) + ' of ' + num(total) + '), rate ' + r.rate + ' per 100,000 residents per year.'
        : countyText(r.r) + ' ' + pct(r.v / total) + ' of the state\'s ' + num(total) + ' deaths.';
      c.add({ svg: bs, box: [0, y, W, rh - 2], hit: hit, text: text,
        onSelect: r.rest ? null : (function (f) { return function () { setState({ county: f }); }; })(r.r.county_fips) });
    });
  }
  function countyText(r) {
    return r.county_name + ': ' + fx(r.rate_per_100k_per_year, 2) + ' deaths per 100,000 residents per year (' + num(r.deaths_all) +
      ' deaths ' + YRS + ', ' + num(r.deaths_in_scope) + ' in scope; map class ' + r.rate_class + ')' +
      (r.unstable_rate === 'yes' ? '; unstable: fewer than ' + META.unstable_below + ' deaths, not ranked.' : '.');
  }

  // ------------------------------------------------------------ C3
  function renderC3() {
    var c = charts.C3; c.reset();
    var grid = h('div', { 'class': 'c3-grid' }, c.el);
    var vars = [], byVar = {};
    C3.forEach(function (r) { if (!byVar[r.variable]) { byVar[r.variable] = []; vars.push(r.variable); } byVar[r.variable].push(r); });
    var max = Math.max.apply(null, C3.map(function (r) { return +r.share; }));
    vars.forEach(function (v) {
      var box = h('div', {}, grid);
      h('h4', {}, box, VAR_LABEL[v] + ' (share of ' + num(META.n_fit) + ' deaths, ' + FY + ')');
      var W = box.clientWidth || 220, rows = byVar[v], rh = 34, H = rows.length * rh + 4;
      var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'aria-hidden': 'true' }, box);
      rows.forEach(function (r, i) {
        var y = i * rh, unk = r.value === 'unknown', bw = (W - 52) * (+r.share) / max;
        el('text', { x: 0, y: y + 13, 'class': 'lbl' }, svg, vlabel(r.value));
        el('rect', { x: 0, y: y + 18, width: Math.max(1, bw), height: 11, fill: unk ? 'var(--context)' : 'var(--series-1)' }, svg);
        el('text', { x: bw + 4, y: y + 28, 'class': 'lbl-2' }, svg, pct(r.share));
        var hit = el('rect', { x: 0, y: y, width: W, height: rh, 'class': 'hit' }, svg);
        c.add({ svg: svg, box: [0, y + 1, W, rh - 3], hit: hit,
          text: VAR_LABEL[v] + ', ' + vlabel(r.value) + ': ' + pct(r.share) + ' = ' + num(r.deaths) + ' of ' + num(META.n_fit) + ' in-scope deaths, ' + FY + '.' });
      });
    });
  }

  // ------------------------------------------------------------ F1
  function scaleMax(vals) { var m = Math.max.apply(null, vals.concat([0.12])); return Math.ceil(m * 50 - 1e-9) / 50; }
  // L: the row layout; on narrow screens gridlines are drawn only in each row's mark band, not through the labels
  function topAxis(svg, x, y0, y1, max, label, L) {
    var bands = L && !L.wide ? L.rows.map(function (r) { return [r.markY - 11, r.markY + 11]; }) : [[y0, y1]];
    axisTicks(max).forEach(function (t) {
      bands.forEach(function (b) { el('line', { x1: x(t), x2: x(t), y1: b[0], y2: b[1], 'class': 'grid' }, svg); });
      el('text', { x: x(t), y: y0 - 6, 'class': 'axis', 'text-anchor': 'middle' }, svg, fx(t * 100, 0) + '%');
    });
    bands.forEach(function (b, i) {
      el('line', { x1: x(FLOOR), x2: x(FLOOR), y1: i ? b[0] : y0 - 2, y2: b[1], 'class': 'floor' }, svg);
    });
    el('text', { x: 0, y: 12, 'class': 'axis' }, svg, label);
  }
  function renderF1() {
    var c = charts.F1; c.reset();
    var P = ordered(), W = c.width();
    legend(c.el, [
      [function (s) { el('circle', { cx: 9, cy: 7, r: 5, fill: 'var(--series-1)' }, s); }, FY + ' share (the prediction)'],
      [function (s) { el('line', { x1: 1, x2: 17, y1: 7, y2: 7, stroke: 'var(--series-2)', 'stroke-opacity': 0.6, 'stroke-width': 2 }, s); diamond(s, 9, 7, 6, { fill: 'var(--series-2)' }); }, TY + ' share (provisional) with 95% interval'],
      [function (s) { diamond(s, 9, 7, 5, { fill: 'var(--surface)', stroke: 'var(--series-2)', 'stroke-width': 2 }); }, 'not replicated in ' + TY],
      [function (s) { el('line', { x1: 9, x2: 9, y1: 0, y2: 14, 'class': 'floor', stroke: 'var(--ink-2)', 'stroke-dasharray': '3 3' }, s); }, fx(FLOOR * 100, 0) + '% support floor']
    ]);
    var right = function (p) { return 'lift ' + fx(p.fit_lift, 2) + ' · ' + (p.replicated ? 'replicated' : 'not replicated') + (p.bc ? ' · by construction' : ''); };
    var L = rowLayout(W, P.map(function (p) { return '#' + p.rank + ' ' + rowLabel(p, true); }), { top: 34, narrowExtra: function (i) { return right(P[i]); } });
    var textW = L.wide ? 170 : 0, x0 = L.wide ? L.labelW + 10 : 10, x1 = W - textW - 12;
    var max = scaleMax(P.map(function (p) { return Math.max(p.wh, p.fit_support); }));
    var x = function (v) { return x0 + (x1 - x0) * v / max; };
    var H = L.height + 8;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'aria-hidden': 'true' }, c.el);
    topAxis(svg, x, 32, H, max, 'Share of in-scope deaths', L);
    P.forEach(function (p, i) {
      var r = L.rows[i], y = r.markY, hl = S.hl === p.key;
      drawRowLabel(svg, r, 0, L.lh, L.wide, hl);
      if (L.wide) el('text', { x: W, y: y + 4, 'class': 'lbl-2', 'text-anchor': 'end' }, svg, right(p));
      el('line', { x1: x(p.fit_support), x2: x(p.obs_support), y1: y, y2: y, stroke: 'var(--context)', 'stroke-width': 1 }, svg);
      el('line', { x1: x(p.wl), x2: x(p.wh), y1: y, y2: y, stroke: 'var(--series-2)', 'stroke-opacity': 0.6, 'stroke-width': 2 }, svg);
      el('circle', { cx: x(p.fit_support), cy: y, r: 5, fill: 'var(--series-1)', stroke: 'var(--surface)', 'stroke-width': 2 }, svg);
      if (p.replicated) diamond(svg, x(p.obs_support), y, 6.5, { fill: 'var(--series-2)', stroke: 'var(--surface)', 'stroke-width': 2 });
      else diamond(svg, x(p.obs_support), y, 5.5, { fill: 'var(--surface)', stroke: 'var(--series-2)', 'stroke-width': 2 });
      if (hl) el('rect', { x: 0, y: r.y + 1, width: W, height: r.h - 2, 'class': 'hl-box' }, svg);
      var hit = el('rect', { x: 0, y: r.y, width: W, height: r.h, 'class': 'hit' }, svg);
      c.add({ svg: svg, box: [0, r.y + 1, W, r.h - 2], hit: hit, onSelect: function () { toggleHl(p.key); },
        text: '#' + p.rank + ' ' + rowLabel(p, true) + '. ' + FY + ': ' + pct(p.fit_support) + ' = ' + num(p.fit_count) + ' of ' +
          num(META.n_fit) + ' deaths, lift ' + fx(p.fit_lift, 2) + '. ' + TY + ' (provisional): ' + pct(p.obs_support) + ' = ' +
          num(p.obs_count) + ' of ' + num(META.n_test) + ' deaths ' + ival(p.wl, p.wh) + ', lift ' + fx(p.obs_lift, 2) + '. ' +
          (p.replicated ? 'Replicated.' : 'Not replicated.') + (p.bc ? ' Daylight with a daytime hour: true by construction.' : '') });
    });
  }

  // ------------------------------------------------------------ F2
  function renderF2() {
    var c = charts.F2; c.reset();
    var t = F2[S.list], perm = F2.both.permutation_n_patterns, K = PAT[S.list].length;
    var g = function (m, f) { return +t[m][f || 'value']; };
    var tiles = h('div', { 'class': 'tiles' }, c.el);
    // tile 1: errors with intervals on one small scale
    var t1 = h('div', { 'class': 'tile' }, tiles);
    h('p', { 'class': 'tile-label' }, t1, 'Mean ' + TY + ' error of the ' + K + ' predicted shares');
    h('p', { 'class': 'big' }, t1, fx(g('mae_pp_candidate'), 2) + ' pp');
    h('p', { 'class': 'small' }, t1, 'interval [' + fx(g('mae_pp_candidate', 'ci95_low'), 2) + ', ' + fx(g('mae_pp_candidate', 'ci95_high'), 2) +
      ']; assuming the conditions are unrelated: ' + fx(g('mae_pp_baseline'), 2) + ' pp [' + fx(g('mae_pp_baseline', 'ci95_low'), 2) + ', ' +
      fx(g('mae_pp_baseline', 'ci95_high'), 2) + ']');
    var sw = 240, sh = 58;          // fixed drawing units, scaled to the tile width
    var s = el('svg', { width: '100%', viewBox: '0 0 ' + sw + ' ' + sh, 'aria-hidden': 'true', style: 'max-width: 320px' }, t1);
    var mx = Math.ceil(Math.max(g('mae_pp_baseline', 'ci95_high'), g('mae_pp_candidate', 'ci95_high')));
    var sx = function (v) { return 8 + (sw - 16) * v / mx; };
    for (var k = 0; k <= mx; k++) {
      el('line', { x1: sx(k), x2: sx(k), y1: 4, y2: 40, 'class': 'grid' }, s);
      el('text', { x: sx(k), y: 54, 'class': 'axis', 'text-anchor': 'middle' }, s, k + (k === mx ? ' pp' : ''));
    }
    [['mae_pp_candidate', 14, 'var(--series-1)'], ['mae_pp_baseline', 32, 'var(--context)']].forEach(function (d) {
      el('line', { x1: sx(g(d[0], 'ci95_low')), x2: sx(g(d[0], 'ci95_high')), y1: d[1], y2: d[1], stroke: d[2], 'stroke-width': 2, 'stroke-opacity': 0.6 }, s);
      el('circle', { cx: sx(g(d[0])), cy: d[1], r: 5, fill: d[2], stroke: 'var(--surface)', 'stroke-width': 2 }, s);
    });
    h('p', { 'class': 'small' }, t1, 'Blue: the list. Gray: independence (handicapped by construction; see the note below).');
    // tile 2
    var t2 = h('div', { 'class': 'tile' }, tiles);
    var rep = Math.round(g('replication_rate') * K);
    h('p', { 'class': 'tile-label' }, t2, 'Replicated in ' + TY + ' (share at or above ' + fx(FLOOR * 100, 0) + '%, lift above one)');
    h('p', { 'class': 'big' }, t2, rep + ' of ' + K);
    h('p', { 'class': 'small' }, t2, 'interval [' + fx(g('replication_rate', 'ci95_low'), 2) + ', ' + fx(g('replication_rate', 'ci95_high'), 2) + ']');
    h('p', { 'class': 'small' }, t2, 'Order by lift kept: Spearman ' + fx(g('spearman_rank'), 2) + '. The list covers ' + pct(g('coverage'), 0) + ' of ' + TY + ' deaths.');
    // tile 3
    var t3 = h('div', { 'class': 'tile' }, tiles);
    h('p', { 'class': 'tile-label' }, t3, 'Patterns found: real data against shuffled data');
    h('p', { 'class': 'big' }, t3, num(+perm.value) + ' against ' + fx(+perm.null_mean, 3));
    h('p', { 'class': 'small' }, t3, 'mean over ' + num(perm.n_resamples) + ' shuffles (95th percentile ' + fx(+perm.null_p95, 0) + '); ' +
      perm.count_null_ge_observed + ' shuffles reached ' + num(+perm.value) + '; one-sided p = ' + fx(+perm.p_value_one_sided, 3));
    var texts = [
      'Mean ' + TY + ' error of the list: ' + fx(g('mae_pp_candidate'), 2) + ' percentage points [' + fx(g('mae_pp_candidate', 'ci95_low'), 2) + ', ' +
        fx(g('mae_pp_candidate', 'ci95_high'), 2) + '], against ' + fx(g('mae_pp_baseline'), 2) + ' [' + fx(g('mae_pp_baseline', 'ci95_low'), 2) + ', ' +
        fx(g('mae_pp_baseline', 'ci95_high'), 2) + '] assuming the conditions are unrelated; difference ' + fx(g('mae_pp_difference'), 2) + ' pp [' +
        fx(g('mae_pp_difference', 'ci95_low'), 2) + ', ' + fx(g('mae_pp_difference', 'ci95_high'), 2) + '].',
      'Replication: ' + rep + ' of ' + K + ' [' + fx(g('replication_rate', 'ci95_low'), 2) + ', ' + fx(g('replication_rate', 'ci95_high'), 2) + ']; Spearman ' + fx(g('spearman_rank'), 2) + '; coverage ' + pct(g('coverage'), 0) + '.',
      'Permutation check: ' + num(+perm.value) + ' patterns in the real data; mean ' + fx(+perm.null_mean, 3) + ' over ' + num(perm.n_resamples) + ' shuffles; ' +
        perm.count_null_ge_observed + ' shuffles reached it; p = ' + fx(+perm.p_value_one_sided, 3) + '.'
    ];
    [t1, t2, t3].forEach(function (tile, i) { c.add({ html: tile, hit: tile, text: texts[i] }); });
  }

  // ------------------------------------------------------------ F3
  function heatClass(v) { return v < FLOOR ? 1 : v < 0.05 ? 2 : v < 0.07 ? 3 : 4; }
  function renderF3() {
    var c = charts.F3; c.reset();
    var P = ordered(), W = c.width(), Y = META.years;
    legend(c.el, [
      [function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--heat-1)' }, s); }, 'below ' + fx(FLOOR * 100, 0) + '% (the floor)'],
      [function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--heat-2)' }, s); }, fx(FLOOR * 100, 0) + '–5%'],
      [function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--heat-3)' }, s); }, '5–7%'],
      [function (s) { el('rect', { x: 1, y: 1, width: 14, height: 12, fill: 'var(--heat-4)' }, s); }, '7% and more']
    ]);
    var flag = function (p) { return (p.present ? 'in all four fit years' : 'not in all four') + (p.owes ? ' · owes its place to ' + p.owes : ''); };
    var L = rowLayout(W, P.map(function (p) { return '#' + p.rank + ' ' + comboLabel(p.items); }),
      { top: 44, narrowExtra: function (i) { return flag(P[i]); }, narrowMarks: 30, rowMin: 30 });
    var flagW = L.wide ? 150 : 0, x0 = L.wide ? L.labelW + 8 : 0;
    var cw = Math.min(84, (W - x0 - flagW - 8) / Y.length);
    var H = L.height + 6;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'aria-hidden': 'true' }, c.el);
    Y.forEach(function (y, j) {
      var cx = x0 + j * cw + cw / 2, prov = y === TY, n = P[0].stab[y].n;
      el('text', { x: cx, y: 16, 'class': 'lbl', 'text-anchor': 'middle', 'font-weight': 600 }, svg, prov ? y + '*' : String(y));
      el('text', { x: cx, y: 32, 'class': 'lbl-2', 'text-anchor': 'middle' }, svg, 'of ' + num(n));
      if (prov) {
        el('rect', { x: cx - cw / 2 + 2, y: 36, width: cw - 4, height: 5, fill: 'var(--series-2)' }, svg);
        el('rect', { x: cx - cw / 2 + 2, y: 36, width: cw - 4, height: 5, fill: 'url(#tex-surface)' }, svg);
      }
    });
    if (L.wide) el('text', { x: W, y: 32, 'class': 'lbl-2', 'text-anchor': 'end' }, svg, '* provisional');
    P.forEach(function (p, i) {
      var r = L.rows[i], hl = S.hl === p.key, ch = L.wide ? r.h - 4 : 26, cy = L.wide ? r.y + 2 : r.markY - 13;
      drawRowLabel(svg, r, 0, L.lh, L.wide, hl);
      Y.forEach(function (y, j) {
        var v = p.stab[y].s, k = heatClass(v), cx = x0 + j * cw;
        el('rect', { x: cx + 1, y: cy, width: cw - 2, height: ch, fill: 'var(--heat-' + k + ')' }, svg);
        el('text', { x: cx + cw / 2, y: cy + ch / 2 + 4, 'class': 'lbl', 'text-anchor': 'middle',
          style: k >= 3 ? 'fill: var(--on-dark)' : null }, svg, pct(v));
      });
      if (L.wide) textLines(svg, wrap(flag(p), flagW - 6, 12), W, r.y + r.h / 2 + 4 - (wrap(flag(p), flagW - 6, 12).length - 1) * 7, 'lbl-2', 14, 'end');
      if (hl) el('rect', { x: 0, y: r.y + 1, width: W, height: r.h - 2, 'class': 'hl-box' }, svg);
      var hit = el('rect', { x: 0, y: r.y, width: W, height: r.h, 'class': 'hit' }, svg);
      c.add({ svg: svg, box: [0, r.y + 1, W, r.h - 2], hit: hit, onSelect: function () { toggleHl(p.key); },
        text: '#' + p.rank + ' ' + comboLabel(p.items) + ': ' + Y.map(function (y) {
          var st = p.stab[y];
          return y + (y === TY ? ' (provisional) ' : ' ') + pct(st.s) + ' (' + num(st.k) + ' of ' + num(st.n) + ', lift ' + fx(st.lift, 2) + ')';
        }).join('; ') + '. ' + cap(flag(p)) + '.' });
    });
  }
  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

  // ------------------------------------------------------------ F4
  function renderF4() {
    var c = charts.F4; c.reset();
    var P = ordered(), W = c.width(), nOther = META.areas.length - 3 - 5;
    legend(c.el, [
      [function (s) { el('circle', { cx: 9, cy: 7, r: 5, fill: 'var(--ink-2)' }, s); }, 'five most populous counties (' + num(META.n_big) + ' deaths in ' + TY + ', provisional)'],
      [function (s) { el('circle', { cx: 9, cy: 7, r: 4.5, fill: 'var(--surface)', stroke: 'var(--ink-2)', 'stroke-width': 2 }, s); }, 'other ' + nOther + ' counties (' + num(META.n_other) + ' deaths)'],
      [function (s) { el('line', { x1: 9, x2: 9, y1: 1, y2: 13, stroke: 'var(--series-1)', 'stroke-width': 3 }, s); }, 'statewide ' + FY + ' share (the prediction)']
    ]);
    var gaps = P.map(function (p) { return Math.abs(p.grp.big.s - p.grp.other.s); }).slice().sort(function (a, b) { return b - a; });
    var cut = gaps[Math.min(3, gaps.length - 1)];
    var L = rowLayout(W, P.map(function (p) { return '#' + p.rank + ' ' + comboLabel(p.items); }), { top: 34 });
    var x0 = L.wide ? L.labelW + 40 : 34, x1 = W - 40;
    var max = scaleMax(P.map(function (p) { return Math.max(p.grp.big.s, p.grp.other.s, p.fit_support); }));
    var x = function (v) { return x0 + (x1 - x0) * v / max; };
    var H = L.height + 8;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'aria-hidden': 'true' }, c.el);
    topAxis(svg, x, 32, H, max, 'Share of ' + TY + ' in-scope deaths in the group', L);
    P.forEach(function (p, i) {
      var r = L.rows[i], y = r.markY, b = p.grp.big, o = p.grp.other, hl = S.hl === p.key;
      drawRowLabel(svg, r, 0, L.lh, L.wide, hl);
      el('line', { x1: x(b.s), x2: x(o.s), y1: y, y2: y, stroke: 'var(--context)', 'stroke-width': 1 }, svg);
      el('line', { x1: x(p.fit_support), x2: x(p.fit_support), y1: y - 8, y2: y + 8, stroke: 'var(--series-1)', 'stroke-width': 3 }, svg);
      el('circle', { cx: x(o.s), cy: y, r: 4.5, fill: 'var(--surface)', stroke: 'var(--ink-2)', 'stroke-width': 2 }, svg);
      el('circle', { cx: x(b.s), cy: y, r: 5, fill: 'var(--ink-2)', stroke: 'var(--surface)', 'stroke-width': 1.5 }, svg);
      if (Math.abs(b.s - o.s) >= cut - 1e-12) {
        var lo = b.s < o.s ? b : o, hi = b.s < o.s ? o : b;
        el('text', { x: x(lo.s) - 8, y: y + 4, 'class': 'lbl-2', 'text-anchor': 'end' }, svg, pct(lo.s));
        el('text', { x: x(hi.s) + 8, y: y + 4, 'class': 'lbl-2' }, svg, pct(hi.s));
      }
      if (hl) el('rect', { x: 0, y: r.y + 1, width: W, height: r.h - 2, 'class': 'hl-box' }, svg);
      var hit = el('rect', { x: 0, y: r.y, width: W, height: r.h, 'class': 'hit' }, svg);
      c.add({ svg: svg, box: [0, r.y + 1, W, r.h - 2], hit: hit, onSelect: function () { toggleHl(p.key); },
        text: '#' + p.rank + ' ' + comboLabel(p.items) + '. Five most populous counties: ' + pct(b.s) + ' = ' + num(b.k) + ' of ' + num(b.n) +
          ' deaths (lift ' + fx(b.lift, 2) + '); other ' + nOther + ' counties: ' + pct(o.s) + ' = ' + num(o.k) + ' of ' + num(o.n) +
          ' (lift ' + fx(o.lift, 2) + '); statewide ' + FY + ': ' + pct(p.fit_support) + '. ' + TY + ' is provisional; a ' + fx(FLOOR * 100, 0) +
          '% share of the large counties is ' + num(Math.round(FLOOR * b.n)) + ' deaths.' });
    });
  }

  // ------------------------------------------------------------ A1
  function renderA1() {
    var c = charts.A1; c.reset();
    var P = ordered(), W = c.width(), a = A1[S.list][S.county], few = a.n < META.unstable_below;
    if (!few) legend(c.el, [
      [function (s) { el('line', { x1: 1, x2: 17, y1: 7, y2: 7, stroke: 'var(--ink-2)', 'stroke-opacity': 0.6, 'stroke-width': 2 }, s); el('circle', { cx: 9, cy: 7, r: 5, fill: 'var(--ink-2)' }, s); }, a.name + ': share of its ' + num(a.n) + ' in-scope deaths ' + YRS + ' with 95% interval'],
      [function (s) { el('line', { x1: 9, x2: 9, y1: 1, y2: 13, stroke: 'var(--series-1)', 'stroke-width': 3 }, s); }, 'statewide ' + FY + ' share']
    ]);
    var right = function (p) {
      var r = a.rows[p.rank];
      return few ? num(r.k) + ' deaths · too few to rank' : num(r.k) + ' · ' + pct(r.s) + ' ' + ival(r.wl, r.wh);
    };
    var L = rowLayout(W, P.map(function (p) { return '#' + p.rank + ' ' + rowLabel(p, true); }),
      { top: few ? 6 : 34, narrowExtra: function (i) { return right(P[i]); }, narrowMarks: few ? 6 : 26 });
    var textW = L.wide ? 170 : 0, x0 = L.wide ? L.labelW + 10 : 10, x1 = W - textW - 12;
    var max = few ? 0.12 : scaleMax(P.map(function (p) { return Math.max(a.rows[p.rank].wh, p.fit_support); }));
    var x = function (v) { return x0 + (x1 - x0) * v / max; };
    var H = L.height + 8;
    var svg = el('svg', { width: W, height: H, viewBox: '0 0 ' + W + ' ' + H, 'aria-hidden': 'true' }, c.el);
    if (!few) topAxis(svg, x, 32, H, max, 'Share of the area\'s in-scope deaths, ' + YRS, L);
    P.forEach(function (p, i) {
      var r = L.rows[i], y = r.markY, d = a.rows[p.rank], hl = S.hl === p.key;
      drawRowLabel(svg, r, 0, L.lh, L.wide, hl);
      if (L.wide) el('text', { x: W, y: y + 4, 'class': 'lbl-2', 'text-anchor': 'end' }, svg, right(p));
      if (!few) {
        el('line', { x1: x(p.fit_support), x2: x(p.fit_support), y1: y - 8, y2: y + 8, stroke: 'var(--series-1)', 'stroke-width': 3 }, svg);
        el('line', { x1: x(d.wl), x2: x(d.wh), y1: y, y2: y, stroke: 'var(--ink-2)', 'stroke-opacity': 0.6, 'stroke-width': 2 }, svg);
        el('circle', { cx: x(d.s), cy: y, r: 5, fill: 'var(--ink-2)', stroke: 'var(--surface)', 'stroke-width': 1.5 }, svg);
      }
      if (hl) el('rect', { x: 0, y: r.y + 1, width: W, height: r.h - 2, 'class': 'hl-box' }, svg);
      var hit = el('rect', { x: 0, y: r.y, width: W, height: r.h, 'class': 'hit' }, svg);
      c.add({ svg: svg, box: [0, r.y + 1, W, r.h - 2], hit: hit, onSelect: function () { toggleHl(p.key); },
        text: '#' + p.rank + ' ' + rowLabel(p, true) + '. ' + a.name + ': ' + num(d.k) + ' of ' + num(a.n) + ' in-scope deaths ' + YRS +
          (few ? ', too few to rank (fewer than ' + META.unstable_below + ' deaths); shares are not shown.' :
            ' = ' + pct(d.s) + ' ' + ival(d.wl, d.wh) + ', against ' + pct(p.fit_support) + ' statewide ' + FY + '.') });
    });
  }

  // ------------------------------------------------------------ tables (same markup as table_html() in build_dashboard.py)
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  function tableHTML(capId, caption, cols, rows, keys, sortable) {
    var o = '<table><caption id="' + capId + '">' + esc(caption) + '</caption><thead><tr>';
    cols.forEach(function (col, i) {
      o += '<th scope="col" class="' + col[1] + '">' + (sortable === false ? esc(col[0]) :
        '<button type="button" class="sort" data-col="' + i + '">' + esc(col[0]) + '</button>') + '</th>';
    });
    o += '</tr></thead><tbody>';
    rows.forEach(function (r, ri) {
      o += '<tr' + (keys ? ' data-key="' + esc(keys[ri]) + '"' + (S.hl === keys[ri] ? ' class="hl"' : '') : '') + '>';
      r.forEach(function (cell, i) {
        var tag = (i === 0 || (keys && i === 1)) ? 'th' : 'td';
        o += '<' + tag + (tag === 'th' ? ' scope="row"' : '') + ' class="' + cols[i][1] + '"' +
          (cell[1] === null || cell[1] === undefined ? '' : ' data-v="' + esc(cell[1]) + '"') + '>' +
          (cell[2] ? cell[2] : esc(cell[0])) + '</' + tag + '>';
      });
      o += '</tr>';
    });
    return o + '</tbody></table>';
  }
  function setTable(vid, html) { document.getElementById('table-wrap-' + vid).innerHTML = html; }
  function ruleOrCombo(p) { return rowLabel(p, true); }

  function tableF1() {
    var P = ordered();
    setTable('F1', tableHTML('caption-F1', 'The ' + words(P.length) + ' combinations: share of in-scope deaths ' + FY + ' (the prediction) and ' + TY +
      ' (observed, Wilson 95% interval); lift = observed over independence-expected share',
      [['#', 'r'], ['Combination', 'l'], ['Share ' + FY, 'r'], ['Deaths ' + FY, 'r'], ['Lift ' + FY, 'r'], ['Share ' + TY + ' (provisional)', 'r'],
        ['Deaths ' + TY, 'r'], ['95% interval', 'r'], ['Lift ' + TY, 'r'], ['Replicated', 'l'], ['Flag', 'l']],
      P.map(function (p) {
        return [[String(p.rank), p.rank], [ruleOrCombo(p), null], [pct(p.fit_support), p.fit_support],
          [num(p.fit_count) + ' of ' + num(META.n_fit), p.fit_count], [fx(p.fit_lift, 2), p.fit_lift], [pct(p.obs_support), p.obs_support],
          [num(p.obs_count) + ' of ' + num(META.n_test), p.obs_count], [ival(p.wl, p.wh), p.wl], [fx(p.obs_lift, 2), p.obs_lift],
          [p.replicated ? 'replicated' : 'not replicated', p.replicated ? 1 : 0], [p.bc ? 'by construction' : '', p.bc ? 1 : 0]];
      }), P.map(function (p) { return p.key; })));
  }
  function tableF2() {
    var t = F2[S.list], perm = F2.both.permutation_n_patterns, K = PAT[S.list].length;
    var g = function (m, f) { return +t[m][f || 'value']; };
    var ci = function (m) { return '[' + fx(g(m, 'ci95_low'), 2) + ', ' + fx(g(m, 'ci95_high'), 2) + ']'; };
    var rep = Math.round(g('replication_rate') * K);
    setTable('F2', tableHTML('caption-F2', 'How much to trust the list: errors in percentage points of share, cluster-bootstrap 95% intervals, and the permutation check',
      [['Figure', 'l'], ['Value', 'r'], ['95% interval or null', 'r']], [
        [['Mean ' + TY + ' error of the list', null], [fx(g('mae_pp_candidate'), 2) + ' pp', g('mae_pp_candidate')], [ci('mae_pp_candidate'), null]],
        [['Mean ' + TY + ' error assuming the conditions are unrelated', null], [fx(g('mae_pp_baseline'), 2) + ' pp', g('mae_pp_baseline')], [ci('mae_pp_baseline'), null]],
        [['Difference (list minus independence)', null], [fx(g('mae_pp_difference'), 2) + ' pp', g('mae_pp_difference')], [ci('mae_pp_difference'), null]],
        [['Replication', null], [rep + ' of ' + K, rep], [ci('replication_rate'), null]],
        [['Rank agreement by lift (Spearman)', null], [fx(g('spearman_rank'), 2), g('spearman_rank')], ['', null]],
        [['Share of ' + TY + ' deaths carrying at least one combination', null], [pct(g('coverage'), 0), g('coverage')], ['', null]],
        [['Patterns found in the real data (permutation check)', null], [String(Math.round(+perm.value)), Math.round(+perm.value)],
          ['null mean ' + fx(+perm.null_mean, 3) + ', 95th percentile ' + fx(+perm.null_p95, 0) + '; ' + perm.count_null_ge_observed + ' of ' +
            perm.n_resamples + ' shuffles reached it; p = ' + fx(+perm.p_value_one_sided, 3), null]]
      ], null, false));
  }
  function tableF3() {
    var P = ordered(), Y = META.years, cols = [['#', 'r'], ['Combination', 'l']];
    Y.forEach(function (y) {
      cols.push([y + (y === TY ? ' provisional' : '') + ' share (deaths of ' + num(P[0].stab[y].n) + ')', 'r']);
      cols.push(['Lift ' + y, 'r']);
    });
    cols.push(['In all four fit years', 'l'], ['Owes its place to', 'l']);
    setTable('F3', tableHTML('caption-F3', 'Share of each year\'s in-scope deaths carrying the combination (deaths in brackets), and lift', cols,
      P.map(function (p) {
        var r = [[String(p.rank), p.rank], [comboLabel(p.items), null]];
        Y.forEach(function (y) { var s = p.stab[y]; r.push([pct(s.s) + ' (' + num(s.k) + ')', s.s], [fx(s.lift, 2), s.lift]); });
        r.push([p.present ? 'yes' : 'no', p.present ? 1 : 0], [p.owes, p.owes || null]);
        return r;
      }), P.map(function (p) { return p.key; })));
  }
  function tableF4() {
    var P = ordered(), nOther = META.areas.length - 3 - 5;
    setTable('F4', tableHTML('caption-F4', TY + ' share of in-scope deaths in the five most populous counties and in the other ' + nOther + ' (provisional year)',
      [['#', 'r'], ['Combination', 'l'], ['Five most populous: share of ' + num(META.n_big), 'r'], ['Deaths', 'r'], ['Lift', 'r'],
        ['Other ' + nOther + ': share of ' + num(META.n_other), 'r'], ['Deaths', 'r'], ['Lift', 'r'], ['Statewide share ' + FY, 'r']],
      P.map(function (p) {
        var b = p.grp.big, o = p.grp.other;
        return [[String(p.rank), p.rank], [comboLabel(p.items), null], [pct(b.s), b.s], [num(b.k), b.k], [fx(b.lift, 2), b.lift],
          [pct(o.s), o.s], [num(o.k), o.k], [fx(o.lift, 2), o.lift], [pct(p.fit_support), p.fit_support]];
      }), P.map(function (p) { return p.key; })));
  }
  function tableA1() {
    var P = ordered(), a = A1[S.list][S.county], few = a.n < META.unstable_below;
    setTable('A1', tableHTML('caption-A1', a.name + ': in-scope deaths ' + YRS + ' carrying each combination, share with Wilson 95% interval' +
      (few ? ' (fewer than 20 deaths: shares not shown)' : ''),
      [['#', 'r'], ['Combination', 'l'], ['Deaths ' + YRS, 'r'], ['Share of ' + num(a.n), 'r'], ['95% interval', 'r'], ['Statewide share ' + FY, 'r']],
      P.map(function (p) {
        var d = a.rows[p.rank];
        return [[String(p.rank), p.rank], [ruleOrCombo(p), null], [num(d.k), d.k], few ? ['too few to rank', null] : [pct(d.s), d.s],
          few ? ['', null] : [ival(d.wl, d.wh), d.wl], [pct(p.fit_support), p.fit_support]];
      }), P.map(function (p) { return p.key; })));
  }
  var FAMILY_LABEL = ['Lighting', 'Crosswalk visibility enhancements', 'Pedestrian hybrid beacons / RRFB', 'Medians and refuge islands',
    'Road diets', 'Speed limits and speed safety cameras', 'Leading pedestrian interval', 'Walkways'];
  function tableA2() {
    var a = A1[S.list][S.county], few = a.n < META.unstable_below, order = ordered().map(function (p) { return p.key; });
    var rows = A2[S.list].slice().sort(function (x, y) { return order.indexOf(x.key) - order.indexOf(y.key); });
    var cols = [['#', 'r'], ['Combination', 'l'], ['Statewide share ' + FY, 'r'], ['Selected area: share (deaths)', 'r']]
      .concat(FAMILY_LABEL.map(function (f) { return [f, 'c']; }));
    setTable('A2', tableHTML('caption-A2', 'Candidate countermeasure families (● = designed for one of the conditions); area: ' + a.name,
      cols, rows.map(function (m) {
        var p = BYKEY[S.list][m.key], d = a.rows[p.rank], lab = ruleOrCombo(p);
        return [[String(p.rank), p.rank],
          [lab, null, '<button type="button" class="row-btn" data-key="' + esc(p.key) + '" aria-pressed="' + (S.hl === p.key) + '">' + esc(lab) + '</button>'],
          [pct(p.fit_support), p.fit_support],
          few ? ['too few to rank (' + num(d.k) + ')', null] : [pct(d.s) + ' (' + num(d.k) + ')', d.s]]
          .concat(m.marks.map(function (v) { return [v ? '●' : '', v]; }));
      }), rows.map(function (m) { return m.key; })));
    var t = document.querySelector('#table-wrap-A2 table'); if (t) t.classList.add('a2');
  }
  function words(n) {
    var ones = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen',
      'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen'];
    var tens = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'];
    if (n < 20) return ones[n];
    if (n < 100) return tens[Math.floor(n / 10)] + (n % 10 ? '-' + ones[n % 10] : '');
    return num(n);
  }

  // table sorting by keyboard or pointer (works on the static tables too)
  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('button.sort') : null;
    if (b) {
      var th = b.parentNode, table = th.closest('table'), col = +b.getAttribute('data-col');
      var dir = th.getAttribute('aria-sort') === 'descending' ? 'ascending' : 'descending';
      Array.prototype.forEach.call(table.querySelectorAll('thead th'), function (x) { x.removeAttribute('aria-sort'); });
      th.setAttribute('aria-sort', dir);
      var body = table.tBodies[0], rows = Array.prototype.slice.call(body.rows);
      rows.sort(function (r1, r2) {
        var c1 = r1.cells[col], c2 = r2.cells[col];
        var v1 = c1.hasAttribute('data-v') ? c1.getAttribute('data-v') : c1.textContent;
        var v2 = c2.hasAttribute('data-v') ? c2.getAttribute('data-v') : c2.textContent;
        var n1 = parseFloat(v1), n2 = parseFloat(v2), cmp;
        if (!isNaN(n1) && !isNaN(n2) && String(n1) !== 'NaN') cmp = n1 - n2;
        else cmp = String(v1).localeCompare(String(v2));
        return dir === 'ascending' ? cmp : -cmp;
      });
      rows.forEach(function (r) { body.appendChild(r); });
      return;
    }
    var rb = e.target.closest ? e.target.closest('button.row-btn') : null;
    if (rb) { toggleHl(rb.getAttribute('data-key')); return; }
    var tg = e.target.closest ? e.target.closest('button.table-toggle') : null;
    if (tg) {
      var wrapEl = document.getElementById(tg.getAttribute('aria-controls')), open = tg.getAttribute('aria-expanded') === 'true';
      wrapEl.hidden = open; tg.setAttribute('aria-expanded', String(!open)); tg.textContent = open ? 'View as table' : 'Hide table';
      return;
    }
    var dl = e.target.closest ? e.target.closest('button.download') : null;
    if (dl) {
      var file = dl.getAttribute('data-file');
      var blob = new Blob([DATA.csv[file]], { type: 'text/csv;charset=utf-8' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = file;
      document.body.appendChild(a); a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 0);
    }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && S.hl && !(e.target.classList && e.target.classList.contains('chart'))) setState({ hl: null });
  });

  // ------------------------------------------------------------ text, controls, render
  function setText(vid, t) {
    var sec = document.getElementById('view-' + vid);
    if (t.title) {
      sec.querySelector('.title-text').textContent = t.title;
      var ch = document.getElementById('chart-' + vid); if (ch) ch.setAttribute('aria-label', t.title);
    }
    if (t.alt) document.getElementById('alt-' + vid).textContent = t.alt;
    if (t.annotation) document.getElementById('annotation-' + vid).textContent = t.annotation;
  }
  function syncControls() {
    var f = document.getElementById('filters');
    Array.prototype.forEach.call(f.querySelectorAll('input[name=list]'), function (i) { i.checked = i.value === S.list; });
    Array.prototype.forEach.call(f.querySelectorAll('input[name=sort]'), function (i) { i.checked = i.value === S.sort; });
    document.getElementById('county').value = S.county;
    document.getElementById('rule').checked = S.rule;
    var hlTxt = '';
    if (S.hl) { var p = BYKEY[S.list][S.hl]; hlTxt = p ? ' Highlighted: #' + p.rank + ' ' + comboLabel(p.items) + ' (Escape clears).' : ' Highlighted combination is not on this list.'; }
    document.getElementById('filter-state').textContent = 'Showing the ' + S.list + ' top-' + PAT[S.list].length + ' list, sorted ' +
      { lift: 'by lift (' + FY + ')', fit: 'by ' + FY + ' share', obs: 'by ' + TY + ' share' }[S.sort] + '; county views: ' + AREA_NAME[S.county] +
      '. The page address keeps this selection.' + hlTxt;
  }
  var TABLE_DIRTY = false;
  function render() {
    var V = TEXT.views;
    ['F1', 'F2', 'F3', 'F4'].forEach(function (v) { setText(v, V[v][S.list]); });
    var a1 = V.A1[S.list][S.county];
    setText('A1', a1);
    document.getElementById('a1-header').textContent = a1.header;
    setText('A2', { alt: V.A2[S.list].alt });
    renderCharts();
    if (TABLE_DIRTY || !isDefault()) { tableF1(); tableF2(); tableF3(); tableF4(); tableA1(); }
    tableA2();
    TABLE_DIRTY = true;
  }
  function isDefault() { return S.list === DEF.list && S.sort === DEF.sort && S.county === DEF.county && !S.rule && !S.hl; }
  function renderCharts() {
    renderC1(); renderC2(); renderC3(); renderF1(); renderF2(); renderF3(); renderF4(); renderA1();
    Object.keys(charts).forEach(function (k) { charts[k].refocus(); });
  }

  ['C1', 'C2', 'C3', 'F1', 'F2', 'F3', 'F4', 'A1'].forEach(function (v) { charts[v] = new Chart(v); });
  var form = document.getElementById('filters');
  form.addEventListener('change', function (e) {
    var t = e.target;
    if (t.name === 'list') setState({ list: t.value });
    else if (t.name === 'sort') setState({ sort: t.value });
    else if (t.id === 'county') setState({ county: t.value });
    else if (t.id === 'rule') setState({ rule: t.checked });
  });
  document.getElementById('reset').addEventListener('click', function () { S = Object.assign({}, DEF); writeHash(); syncControls(); render(); });
  // keyboard route to the map: arrows preview a county, Enter (or double click) selects it
  var lb = document.getElementById('county-listbox');
  lb.addEventListener('change', function () {
    peek = lb.value; renderC2();
    var r = C2.filter(function (x) { return x.county_fips === peek; })[0];
    if (r) charts.C2.readout.textContent = countyText(r) + ' Press Enter to select it for the county views.';
  });
  lb.addEventListener('keydown', function (e) { if (e.key === 'Enter' && lb.value) { e.preventDefault(); peek = null; setState({ county: lb.value }); lb.focus(); } });
  lb.addEventListener('dblclick', function () { if (lb.value) { peek = null; setState({ county: lb.value }); } });
  lb.addEventListener('blur', function () { if (peek) { peek = null; renderC2(); } });
  window.addEventListener('hashchange', function () { if (readHash()) { syncControls(); render(); } });
  var rt = null, lastW = window.innerWidth;
  window.addEventListener('resize', function () {
    if (window.innerWidth === lastW) return;
    lastW = window.innerWidth; clearTimeout(rt); rt = setTimeout(renderCharts, 150);
  });

  readHash();
  syncControls();
  render();
})();
