# -*- coding: utf-8 -*-
"""Analisis tambahan skenario U1 untuk grafik perbandingan Bab 5.

Penyaringan sama dengan u1_analisis.py (jendela 18.00-20.00 WIB, peran learner,
tab terlihat). Keluaran hanya ringkasan agregat: analisis/keluaran/u1_tambahan.json.
Server ditulis sebagai nomor 1-7; tidak ada pengenal sesi, IP, atau kode kelompok.
"""
import collections, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util
# pakai fungsi persentil yang sama tanpa menjalankan seluruh u1_analisis.py
import math, zipfile, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, 'data', 'utp-2026-10-15-data.zip')
OUT = os.path.join(ROOT, 'analisis', 'keluaran')
PFX = 'utp-2026-10-15/data/utp-%d/'
T0 = dt.datetime(2026, 10, 15, 11, 0, tzinfo=dt.timezone.utc).timestamp()
T1 = T0 + 7200

def pct(xs, p):
    if not xs: return None
    xs = sorted(xs); h = (len(xs) - 1) * p / 100; lo = math.floor(h); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (h - lo) * (xs[hi] - xs[lo])

def summ(xs, thr=None):
    xs = [x for x in xs if x is not None]
    r = {'n': len(xs)}
    for p in (50, 75, 95, 99):
        r['p%d' % p] = pct(xs, p) if (p != 99 or len(xs) >= 100) else None
    if thr is not None and xs:
        r['in_thr_pct'] = 100 * sum(1 for x in xs if x <= thr) / len(xs)
    return r

def browser(ua):
    return ('Edge' if 'Edg/' in ua else 'Firefox' if 'Firefox/' in ua else
            'Safari' if ('Safari/' in ua and 'Chrome/' not in ua) else 'Chrome/Chromium' if 'Chrome/' in ua else 'Lainnya')

THR = {'term_echo_ms': 100, 'ws_rtt_terminal': 100, 'term_ready_ms': 1000, 'page_load_ms': 2500,
       'lcp_ms': 2500, 'login_ms': 1000, 'interaction_ms': 200, 'term_ws_open_ms': 1000}
z = zipfile.ZipFile(ZIP)
by_server = collections.defaultdict(lambda: collections.defaultdict(list))
by_browser = collections.defaultdict(lambda: collections.defaultdict(list))
by_net = collections.defaultdict(lambda: collections.defaultdict(list))
by_period = collections.defaultdict(lambda: collections.defaultdict(list))   # periode 10 menit
evt_period = collections.defaultdict(collections.Counter)
allv = collections.defaultdict(list)
marks = collections.defaultdict(list)
http_period = collections.defaultdict(collections.Counter)

for s in range(1, 8):
    rows = []
    for line in z.open(PFX % s + 'telemetry/client.jsonl'):
        d = json.loads(line)
        if T0 <= d.get('ts', 0) < T1 and d.get('role') == 'learner':
            rows.append(d)
    net = {}
    for d in rows:
        if d.get('type') == 'client_env':
            net[d.get('page')] = str(d.get('net_type') or 'tidak dilaporkan')
    for d in rows:
        t = d.get('type'); vis = d.get('vis') == 'visible'
        per = int((d['ts'] - T0) // 600)
        br = browser(d.get('ua') or '')
        nt = net.get(d.get('page'), 'tidak dilaporkan')
        vals = []; key = None
        if t == 'page_load' and vis and d.get('load_ms') is not None:
            key, vals = 'page_load_ms', [d['load_ms']]
        elif t == 'page_hide' and d.get('lcp_ms') is not None:
            key, vals = 'lcp_ms', [d['lcp_ms']]
        elif t == 'login' and d.get('ok') and not d.get('hidden_during') and vis:
            key, vals = 'login_ms', [d['dur_ms']]
        elif t == 'term_open' and not d.get('reconnect') and vis and d.get('ready_ms') is not None:
            key, vals = 'term_ready_ms', [d['ready_ms']]
            if d.get('open_ms') is not None:
                allv['term_ws_open_ms'].append(d['open_ms'])
        elif t in ('term_echo_ms', 'interaction_ms') and vis and not d.get('hidden'):
            key, vals = t, d.get('values') or []
        elif t == 'ws_rtt' and vis and not d.get('hidden'):
            key, vals = 'ws_rtt_' + (d.get('key') or '').split(':')[0], d.get('values') or []
        elif (t == 'resource' and vis and d.get('dur_ms') is not None and d.get('initiator') in ('fetch', 'xmlhttprequest')
              and re.match(r'^/api/labs/[^/?]+/topology(\?|$)', d.get('path') or '')):
            # REST topologi dari browser: status 2xx/3xx, atau tanpa kode status (Safari) dipisahkan
            st = d.get('status')
            if st is None:
                key, vals = 'api_topology_nostatus_ms', [d['dur_ms']]
            elif 200 <= st < 400:
                key, vals = 'api_topology_ms', [d['dur_ms']]
        elif t == 'lab_start' and d.get('ok') and not d.get('hidden_during') and vis:
            mk = d.get('marks') or {}
            for k, v in mk.items():
                if isinstance(v, (int, float)): marks[k].append(v)
            marks['total'].append(d['dur_ms'])
        if t == 'term_close' and d.get('code') == 1006: evt_period[per]['term_1006'] += 1
        if t == 'ws_close' and d.get('code') == 1006: evt_period[per]['ws_1006'] += 1
        if t == 'term_open' and d.get('reconnect'): evt_period[per]['term_reconnect'] += 1
        if t == 'page_load': evt_period[per]['page_load'] += 1
        if t == 'term_open' and not d.get('reconnect'): evt_period[per]['term_open'] += 1
        if key:
            by_server[s][key].extend(vals); by_browser[br][key].extend(vals)
            by_net[nt][key].extend(vals); by_period[per][key].extend(vals)
            allv[key].extend(vals)
    for line in z.open(PFX % s + 'telemetry/http.jsonl'):
        d = json.loads(line)
        if T0 <= d['ts'] < T1:
            per = int((d['ts'] - T0) // 600); st = (d.get('status') or 0)
            if st >= 500: http_period[per]['5xx'] += 1
            if st >= 400 and st < 500: http_period[per]['4xx'] += 1

def pack(dd): return {str(k): {m: summ(v, THR.get(m)) for m, v in sorted(mm.items())} for k, mm in sorted(dd.items())}
QS = [1, 5, 10, 25, 50, 75, 90, 95, 97.5, 99, 99.5, 99.9]
R = {
    'by_server': pack(by_server), 'by_browser': pack(by_browser), 'by_net': pack(by_net),
    'by_period10': pack(by_period),
    'events_period10': {str(k): dict(v) for k, v in sorted(evt_period.items())},
    'http_err_period10': {str(k): dict(v) for k, v in sorted(http_period.items())},
    'quantiles': {k: {str(q): pct(v, q) for q in QS} for k, v in allv.items()
                  if k in ('term_echo_ms', 'ws_rtt_terminal', 'ws_rtt_labs', 'ws_rtt_topology', 'term_ready_ms', 'term_ws_open_ms')},
    'lab_start_marks': {k: summ(v) for k, v in marks.items()},
}

# ================================================================ pemeriksaan penyebab (Bab 5, keputusan 0038)
import csv, io, random
U1 = json.load(open(os.path.join(OUT, 'u1.json'), encoding='utf-8'))
PM = {(r['s'], r['m']): r for r in json.load(open(os.path.join(OUT, 'per_menit.json'), encoding='utf-8'))}
BINS = [(1, 10), (11, 20), (21, 30), (31, 40), (41, 60)]

def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for k in range(i, j + 1): r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r

def spearman(a, b):
    ra, rb = rank(a), rank(b); n = len(a); ma, mb = sum(ra) / n, sum(rb) / n
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))

def sbin(key):
    ns = (PM.get(key) or {}).get('learner_sessions')
    return next(('%d-%d' % b for b in BINS if ns is not None and b[0] <= ns <= b[1]), None)

def boot_p75(rows, B=2000, seed=20261015):
    """Selang kepercayaan P75: bootstrap klaster per halaman, sama dengan u1_analisis.py."""
    cl = collections.defaultdict(list)
    for page, v in rows: cl[page].append(v)
    keys = sorted(cl, key=str); rnd = random.Random(seed); bs = []
    for _ in range(B):
        bs.append(pct([v for k in rnd.choices(keys, k=len(keys)) for v in cl[k]], 75))
    return {'n': len(rows), 'clusters': len(keys), 'p75': pct([v for _, v in rows], 75), 'ci95_lo': pct(bs, 2.5), 'ci95_hi': pct(bs, 97.5)}

ready = []                       # (server, halaman, menit, ready_ms, mulai pada jam server)
starts = collections.defaultdict(list)   # server -> waktu mulai seluruh pembukaan terminal (semua akun dan keadaan tab)
pg_echo = collections.defaultdict(list); pg_rtt = collections.defaultdict(list)
lab_pair = []; rec = []; unp = collections.Counter(); slow = collections.Counter(); loads = collections.Counter()
cpu = {}; cpu_all = []; core_all = []; steal_all = []   # core: inti tersibuk dari 8 vCPU
AUTO_MS = 19000                  # jumlah penundaan penyambungan otomatis: 1 + 2 + 3 + 5 + 8 detik (Tabel 4.1)
for s in range(1, 8):
    smp = collections.defaultdict(list)
    for r in csv.DictReader(io.StringIO(z.read(PFX % s + 'host.csv').decode('utf-8'))):
        t = float(r['ts'])
        if T0 <= t < T1:
            smp[int((t - T0) // 60)].append(float(r['cpu_pct'])); core_all.append(float(r['cpu_core_max_pct'])); steal_all.append(float(r['steal_pct']))
    flat = [x for v in smp.values() for x in v]; cpu_all += flat
    cpu[s] = {'p50': pct(flat, 50), 'p95': pct(flat, 95), 'max_minute_mean': max(sum(v) / len(v) for v in smp.values()), 'minute': {m: sum(v) / len(v) for m, v in smp.items()}}
    rows = []
    for line in z.open(PFX % s + 'telemetry/client.jsonl'):
        d = json.loads(line)
        if d.get('type') == 'term_open' and d.get('ready_ms') is not None and d.get('sent_epoch'):
            # waktu mulai dipindahkan ke jam server memakai waktu kirim dan waktu terima telemetri
            d['_mulai'] = d['epoch'] + (d['ts'] * 1000 - d['sent_epoch']) - d['ready_ms']
            starts[s].append(d['_mulai'])
        if T0 <= d.get('ts', 0) < T1 and d.get('role') == 'learner': rows.append(d)
    rows.sort(key=lambda d: (d.get('page') or '', d.get('epoch') or 0))
    net = {d.get('page'): str(d.get('net_type') or 'tidak dilaporkan') for d in rows if d.get('type') == 'client_env'}
    last_seen = {}; sess_load = collections.defaultdict(list)
    for d in rows:
        last_seen[d.get('page')] = d.get('epoch') or 0
        if d.get('type') == 'page_load': sess_load[d.get('session')].append((d['epoch'], d.get('page')))
    open_un = {}; closes = []
    for d in rows:
        t = d.get('type'); vis = d.get('vis') == 'visible'; pg = (s, d.get('page'))
        if t == 'page_load' and vis and d.get('load_ms') is not None:
            nt = net.get(d.get('page'), 'tidak dilaporkan'); loads[nt] += 1; slow[nt] += d['load_ms'] > 2500
        elif t == 'lab_start' and d.get('ok') and vis and not d.get('hidden_during'):
            mk = d.get('marks') or {}
            if mk.get('posted') is not None and mk.get('rendered'): lab_pair.append((mk['posted'], mk['rendered']))
        elif t == 'term_echo_ms' and vis and not d.get('hidden'): pg_echo[pg] += d.get('values') or []
        elif t == 'ws_rtt' and vis and not d.get('hidden') and (d.get('key') or '').startswith('terminal'): pg_rtt[pg] += d.get('values') or []
        elif t == 'term_open':
            k = (d.get('page'), d.get('node'))
            if d.get('reconnect'):
                if k in open_un:
                    c = open_un.pop(k); gap = d['epoch'] - c['epoch']
                    if gap >= 0: c['_gap'] = gap; c['_ready'] = d.get('ready_ms') or 0
            elif vis and d.get('ready_ms') is not None:
                ready.append((s, pg, int((d['ts'] - T0) // 60), d['ready_ms'], d.get('_mulai')))
        elif t == 'term_close' and not d.get('clean') and d.get('epoch'):
            closes.append(d); open_un[(d.get('page'), d.get('node'))] = d
    for c in closes:
        e = c['epoch']
        if '_gap' in c and c['_gap'] <= 120000: rec.append((c['_gap'], c['_ready']))
        elif '_gap' in c: unp['dibuka ulang setelah lebih dari 120 detik'] += 1
        elif any(e <= x <= e + 120000 and p != c.get('page') for x, p in sess_load[c.get('session')]): unp['halaman dimuat ulang dalam 120 detik'] += 1
        elif last_seen[c.get('page')] - e >= 5000: unp['halaman tetap aktif tanpa pembukaan ulang'] += 1
        else: unp['halaman berhenti mengirim data'] += 1

assert len(rec) == U1['reconnect_terminal_ms']['n'] and len(ready) == U1['metrics']['term_ready_ms']['n']
import bisect
for s in starts: starts[s].sort()
def before(s, t, w):   # banyaknya pembukaan terminal lain pada server yang sama dalam w ms sebelum t
    return bisect.bisect_left(starts[s], t) - bisect.bisect_left(starts[s], t - w)
def conc(w):
    g = collections.defaultdict(list)
    for s, pg, m, v, t in ready:
        if t is not None: g[min(before(s, t, w), 2)].append(v)
    return {('2+' if k == 2 else str(k)): summ(v, 1000) for k, v in sorted(g.items())}
R['term_open_concurrency'] = {'%d' % w: conc(w) for w in (500, 1000, 2000)}
iso = collections.defaultdict(list)
for s, pg, m, v, t in ready:
    if t is not None and before(s, t, 1000) == 0: iso[sbin((s, m))].append(v)
R['term_ready_isolated_by_sessions'] = {k: summ(v, 1000) for k, v in iso.items() if k}
sh = collections.Counter(); tot = collections.Counter()
for s, pg, m, v, t in ready:
    if t is not None: tot[sbin((s, m))] += 1; sh[sbin((s, m))] += before(s, t, 1000) > 0
R['term_open_nearby_share_by_sessions'] = {k: 100.0 * sh[k] / tot[k] for k in tot if k}
R['term_ready_ci_bins'] = {'%d-%d' % b: boot_p75([(pg[1], v) for s, pg, m, v, t in ready if sbin((s, m)) == '%d-%d' % b]) for b in BINS[2:]}
for b in ('31-40', '41-60'): assert all(abs(R['term_ready_ci_bins'][b][q] - U1['term_ready_ci'][b][q]) < 1e-6 for q in ('p75', 'ci95_lo', 'ci95_hi'))
R['term_ready_ci_server_31_40'] = {str(s): boot_p75([(pg[1], v) for q, pg, m, v, t in ready if q == s and sbin((s, m)) == '31-40']) for s in range(1, 8)}
pgs = [p for p in pg_echo if len(pg_echo[p]) >= 100 and len(pg_rtt.get(p, [])) >= 50]
R['page_echo_vs_rtt'] = {'pages': len(pgs), **{'p%d' % q: spearman([pct(pg_echo[p], q) for p in pgs], [pct(pg_rtt[p], q) for p in pgs]) for q in (50, 75, 95)}}
R['lab_start_paired'] = {'n': len(lab_pair), 'share_posted_p50': pct([100 * a / b for a, b in lab_pair], 50),
                         'share_posted_min': min(100 * a / b for a, b in lab_pair), 'after_posted_p50': pct([b - a for a, b in lab_pair], 50)}
R['reconnect_parts'] = {'n': len(rec), 'gap': summ([g for g, _ in rec]), 'ready': summ([r for _, r in rec]),
                        'share_gap_p50': pct([100 * g / (g + r) for g, r in rec], 50), 'gap_over_auto': sum(g > AUTO_MS for g, _ in rec), 'auto_ms': AUTO_MS,
                        'quantiles': {str(q): pct([g + r for g, r in rec], q) for q in (1, 5, 10, 20, 30, 40, 50, 60, 70, 75, 80, 90, 95, 99)},
                        'unpaired': dict(unp)}
R['slow_page_load_by_net'] = {k: {'n': loads[k], 'slow': slow[k]} for k in loads}
mk_ = collections.defaultdict(list)
for s, pg, m, v, t in ready: mk_[s, m].append(v)
ks = [k for k in mk_ if len(mk_[k]) >= 3 and k[1] in cpu[k[0]]['minute']]
R['cpu_context'] = {'per_server': {str(s): {k: v for k, v in c.items() if k != 'minute'} for s, c in cpu.items()}, 'p50': pct(cpu_all, 50), 'p95': pct(cpu_all, 95),
                    'core_max': {**{'p%d' % q: pct(core_all, q) for q in (50, 75, 95, 99)}, 'max': max(core_all), 'share_over_80': 100 * sum(x > 80 for x in core_all) / len(core_all)}, 'steal_p95': pct(steal_all, 95), 'steal_p99': pct(steal_all, 99),
                    'n_minutes': len(ks), 'rho_cpu_vs_term_ready_p75': spearman([cpu[s]['minute'][m] for s, m in ks], [pct(mk_[s, m], 75) for s, m in ks])}
json.dump(R, open(os.path.join(OUT, 'u1_tambahan.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('ok')
