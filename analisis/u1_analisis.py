# -*- coding: utf-8 -*-
"""Analisis skenario U1 (UTP Jaringan Komputer, 15 Oktober 2026) untuk Bab 5.

Membaca arsip data/utp-2026-10-15-data.zip langsung (tanpa ekstrak) dan menulis
ringkasan agregat ke analisis/keluaran/u1.json. Keluaran TIDAK memuat pengenal
kelompok, alamat IP, atau pengenal sesi.

Pemakaian:  python -I analisis/u1_analisis.py
"""
import collections, datetime as dt, json, math, os, random, re, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, 'data', 'utp-2026-10-15-data.zip')
OUT = os.path.join(ROOT, 'analisis', 'keluaran')
PFX = 'utp-2026-10-15/data/utp-%d/'
SERVERS = range(1, 8)
T0 = dt.datetime(2026, 10, 15, 11, 0, tzinfo=dt.timezone.utc).timestamp()   # 18.00 WIB
T1 = T0 + 7200                                                                 # 20.00 WIB


def pct(xs, p):
    """Persentil dengan interpolasi linear."""
    if not xs:
        return None
    xs = sorted(xs)
    h = (len(xs) - 1) * p / 100
    lo = math.floor(h)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (h - lo) * (xs[hi] - xs[lo])


def summ(xs, thr=None):
    xs = [x for x in xs if x is not None]
    r = {'n': len(xs)}
    for p in (50, 75, 95, 99):
        r['p%d' % p] = pct(xs, p) if (p != 99 or len(xs) >= 100) else None
    if thr is not None and xs:
        r['thr'] = thr
        r['in_thr_pct'] = 100 * sum(1 for x in xs if x <= thr) / len(xs)
    return r


def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = rank(a), rank(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return cov / (va * vb) if va and vb else None


def in_win(ts):
    return T0 <= ts < T1


def minute(ts):
    return int((ts - T0) // 60)


def api_route(p):
    """Ubah alamat permintaan menjadi pola rute seperti pada http.jsonl (tanpa kunci lab/node)."""
    p = p.split('?')[0]
    p = re.sub(r'/labs/[^/]+', '/labs/{key}', p)
    p = re.sub(r'/switches/[^/]+', '/switches/{switch}', p)
    p = re.sub(r'/ports/[^/]+', '/ports/{port}', p)
    p = re.sub(r'/(routes|ospf|bgp|interfaces)/[^/]+$', r'/\1/{node}', p)
    return p


z = zipfile.ZipFile(ZIP)
R = {'window_utc': ['2026-10-15T11:00Z', '2026-10-15T13:00Z']}

# ---------------------------------------------------------------- beban per menit (perekam)
load = {}            # (server, minute) -> dict(sessions, learner_sessions, terminals, labs)
sess_samples = collections.defaultdict(list)   # (server, minute) -> sampel sesi learner tiap 5 detik
peak = {}
for s in SERVERS:
    pk = collections.Counter()
    for line in z.open(PFX % s + 'api.jsonl'):
        d = json.loads(line)
        if not in_win(d['ts']) or d.get('status') != 200:
            continue
        key = (s, minute(d['ts']))
        cur = load.setdefault(key, {})
        data = d.get('data') or {}
        if d['path'] == '/api/admin/sessions':
            ss = data.get('sessions') or []
            cur['sessions'] = max(cur.get('sessions', 0), len(ss))
            nl = sum(1 for x in ss if (x.get('role') or '') != 'instructor')
            cur['learner_sessions'] = max(cur.get('learner_sessions', 0), nl)
            sess_samples[key].append(nl)
        elif d['path'] == '/api/admin/terminals':
            cur['terminals'] = max(cur.get('terminals', 0), data.get('total', len(data.get('terminals') or [])))
        elif d['path'] == '/api/admin/dashboard':
            cur['labs'] = max(cur.get('labs', 0), len(data.get('labs') or []))
    for (sv, m), v in load.items():
        if sv == s:
            for k in ('sessions', 'learner_sessions', 'terminals', 'labs'):
                pk[k] = max(pk[k], v.get(k, 0))
    peak[s] = dict(pk)
R['peak_per_server'] = peak

# ---------------------------------------------------------------- telemetri browser
VIS = lambda d: d.get('vis') == 'visible'
LEARN = lambda d: d.get('role') == 'learner'
ev = collections.defaultdict(list)          # metrik -> nilai (learner, terlihat)
ev_inst = collections.defaultdict(list)
per_min = collections.defaultdict(lambda: collections.defaultdict(list))   # (s,m) -> metrik -> nilai
counts = collections.Counter()
close_codes = collections.Counter()
term_close_codes = collections.Counter()
nav_types = collections.Counter()
ok_counts = collections.defaultdict(collections.Counter)
pages = set()
browsers = collections.Counter()
net_types = collections.Counter()
rec_min = []                 # (server-menit terminal terbuka kembali, durasi pemulihan ms)
reconnect_rec = []           # durasi pemulihan terminal (ms)
ready_ev = []                # (server-menit, halaman, ready_ms) untuk bootstrap klaster
rm1_min = collections.defaultdict(lambda: collections.defaultdict(list))   # (s,m) -> metrik RM1 -> nilai
inter_pg = collections.defaultdict(list)   # (server, halaman) -> nilai interaction_ms (tab terlihat)
reconnect_pairs = []         # (selang tutup-buka ms, ready_ms) untuk semua pasangan, tanpa batas selang
unclean_term = 0
js_err = 0
lcp_cls = []
topo_src = collections.Counter()
res_dur = collections.defaultdict(list)     # rute -> dur_ms Resource Timing (learner, terlihat, 2xx/3xx)
res_ttfb = collections.defaultdict(list)
res_n = collections.Counter()               # rute -> jumlah kejadian resource (semua status dan keadaan tab)
res_status = collections.Counter()          # (rute, status) untuk status bukan 2xx/3xx
res_page = collections.Counter()            # (server, halaman) -> jumlah seluruh kejadian resource

for s in SERVERS:
    last_unclean = {}        # (page, node) -> epoch ms terakhir term_close tidak bersih
    rows = []
    for line in z.open(PFX % s + 'telemetry/client.jsonl'):
        d = json.loads(line)
        if not in_win(d.get('ts', 0)):
            continue
        rows.append(d)
    rows.sort(key=lambda d: (d.get('page') or '', d.get('epoch') or 0))
    for d in rows:
        t = d.get('type')
        if t == 'js_error':
            js_err += 1
        if not LEARN(d):
            if d.get('role') == 'instructor':
                counts['instructor_events'] += 1
            continue
        counts[t] += 1
        pages.add((s, d.get('page')))
        m = (s, minute(d['ts']))
        ua = d.get('ua') or ''
        if t == 'client_env':
            net_types[d.get('net_type')] += 1
        if t == 'page_load':
            b = 'Edge' if 'Edg/' in ua else 'Firefox' if 'Firefox/' in ua else 'Safari' if ('Safari/' in ua and 'Chrome/' not in ua) else 'Chrome/Chromium' if 'Chrome/' in ua else 'Lainnya'
            browsers[b] += 1
            nav_types[d.get('nav_type')] += 1
            if VIS(d):
                for k in ('ttfb_ms', 'dom_content_loaded_ms', 'load_ms', 'first_contentful_paint_ms', 'first_paint_ms'):
                    if d.get(k) is not None:
                        ev['page_' + k].append(d[k])
                if d.get('load_ms') is not None:
                    rm1_min[m]['page_load_ms'].append(d['load_ms'])
        elif t in ('page_hide', 'visibility'):
            if t == 'page_hide' and d.get('lcp_ms') is not None:
                ev['lcp_ms'].append(d['lcp_ms'])
            if t == 'page_hide' and d.get('cls') is not None:
                ev['cls'].append(d['cls'])
        elif t == 'login':
            ok_counts['login'][bool(d.get('ok'))] += 1
            if d.get('ok') and not d.get('hidden_during') and VIS(d):
                ev['login_ms'].append(d['dur_ms'])
                rm1_min[m]['login_ms'].append(d['dur_ms'])
        elif t == 'lab_start':
            ok_counts['lab_start'][bool(d.get('ok'))] += 1
            if d.get('ok') and not d.get('hidden_during') and VIS(d):
                ev['lab_start_ms'].append(d['dur_ms'])
                rm1_min[m]['lab_start_ms'].append(d['dur_ms'])
                mk = d.get('marks') or {}
                if mk.get('posted') is not None:
                    ev['lab_start_posted_ms'].append(mk['posted'])
        elif t == 'lab_stop':
            ok_counts['lab_stop'][bool(d.get('ok'))] += 1
            if d.get('ok') and not d.get('hidden_during') and VIS(d):
                ev['lab_stop_ms'].append(d['dur_ms'])
        elif t == 'lab_appear':
            ok_counts['lab_appear'][bool(d.get('ok'))] += 1
            if d.get('ok') and not d.get('hidden_during') and VIS(d):
                ev['lab_appear_ms'].append(d['dur_ms'])
                per_min[m]['lab_appear_ms'].append(d['dur_ms'])
        elif t == 'topology_render':
            topo_src[d.get('source')] += 1
            if VIS(d):
                pm = (d.get('render_ms') or 0) + 0
                if d.get('paint_ms') is not None:
                    ev['topology_paint_ms'].append(d['paint_ms'])
                if d.get('render_ms') is not None:
                    ev['topology_render_ms'].append(d['render_ms'])
                if d.get('fetch_ms') is not None:
                    ev['topology_fetch_ms'].append(d['fetch_ms'])
        elif t == 'term_open':
            if d.get('reconnect'):
                counts['term_open_reconnect'] += 1
                k = (d.get('page'), d.get('node'))
                if k in last_unclean and d.get('epoch'):
                    gap = d['epoch'] - last_unclean.pop(k)
                    if gap >= 0:
                        reconnect_pairs.append((gap, d.get('ready_ms') or 0))
                    if 0 <= gap <= 120000:
                        reconnect_rec.append(gap + (d.get('ready_ms') or 0))
                        rec_min.append((m, gap + (d.get('ready_ms') or 0)))
                if VIS(d) and d.get('ready_ms') is not None:
                    ev['term_reattach_ready_ms'].append(d['ready_ms'])
            else:
                if VIS(d) and d.get('ready_ms') is not None:
                    ev['term_ready_ms'].append(d['ready_ms'])
                    per_min[m]['term_ready_ms'].append(d['ready_ms'])
                    ready_ev.append((m, d.get('page'), d['ready_ms']))
                if VIS(d) and d.get('open_ms') is not None:
                    ev['term_ws_open_ms'].append(d['open_ms'])
        elif t == 'term_close':
            term_close_codes[d.get('code')] += 1
            ok_counts['term_ready_before_close'][bool(d.get('ready'))] += 1
            if not d.get('clean'):
                unclean_term += 1
                if d.get('epoch'):
                    last_unclean[(d.get('page'), d.get('node'))] = d['epoch']
        elif t == 'ws_close':
            close_codes[(d.get('channel'), d.get('code'))] += 1
        elif t == 'resource':
            # Resource Timing: waktu permintaan REST API sebagaimana dialami browser
            res_page[(s, d.get('page'))] += 1
            p = d.get('path') or ''
            if p.startswith('/api') and d.get('initiator') in ('fetch', 'xmlhttprequest') and not p.startswith('/api/telemetry'):
                r = api_route(p)
                res_n[r] += 1
                st = d.get('status')
                if st is None or not (200 <= st < 400):
                    res_status[(r, st)] += 1
                elif VIS(d) and d.get('dur_ms') is not None:
                    res_dur[r].append(d['dur_ms'])
                    if r.endswith('/labs/{key}/topology'):
                        rm1_min[m]['api_topology_ms'].append(d['dur_ms'])
                    if d.get('ttfb_ms') is not None:
                        res_ttfb[r].append(d['ttfb_ms'])
                    if '/test/' not in r:
                        per_min[m]['api_ms'].append(d['dur_ms'])
        elif t in ('term_echo_ms', 'term_paint_ms', 'ws_rtt', 'interaction_ms', 'longtask_ms'):
            if VIS(d) and not d.get('hidden'):
                vals = d.get('values') or []
                key = t
                if t == 'ws_rtt':
                    ch = (d.get('key') or '').split(':')[0]
                    key = 'ws_rtt_' + ch
                ev[key].extend(vals)
                if t == 'interaction_ms':
                    inter_pg[(s, d.get('page'))].extend(vals)
                if t in ('term_echo_ms', 'ws_rtt') or t == 'interaction_ms':
                    per_min[m][key].extend(vals)

THR = {
    'page_ttfb_ms': 800, 'page_load_ms': 2500, 'page_dom_content_loaded_ms': 2500,
    'page_first_contentful_paint_ms': 1800, 'lcp_ms': 2500, 'cls': 0.1,
    'login_ms': 1000, 'lab_start_ms': 10000, 'lab_stop_ms': 10000,
    'topology_paint_ms': 1000, 'topology_render_ms': 1000, 'topology_fetch_ms': 1000,
    'term_echo_ms': 100, 'term_paint_ms': 100, 'ws_rtt_terminal': 100, 'ws_rtt_labs': 100,
    'ws_rtt_topology': 100, 'term_ready_ms': 1000, 'term_ws_open_ms': 1000,
    'term_reattach_ready_ms': 1000, 'lab_appear_ms': 1000, 'interaction_ms': 200,
    'lab_start_posted_ms': 10000, 'api_ms': 1000,
}
R['metrics'] = {k: summ(v, THR.get(k)) for k, v in sorted(ev.items())}
R['reconnect_terminal_ms'] = summ(reconnect_rec, 10000)
R['counts'] = dict(counts)
R['pages_learner'] = len(pages)
R['browsers_page_load'] = dict(browsers)
R['nav_types'] = {str(k): v for k, v in nav_types.items()}
R['net_type'] = {str(k): v for k, v in net_types.items()}
R['ws_close_codes'] = {'%s:%s' % k: v for k, v in close_codes.most_common()}
R['term_close_codes'] = {str(k): v for k, v in term_close_codes.most_common()}
R['term_close_unclean'] = unclean_term
R['ok_counts'] = {k: {str(a): b for a, b in v.items()} for k, v in ok_counts.items()}
R['js_error_all_roles'] = js_err
R['topology_source'] = {str(k): v for k, v in topo_src.items()}

# ---------------------------------------------------------------- HTTP (server) untuk permintaan learner
http = collections.defaultdict(list)
http_status = collections.Counter()
http_status_all = collections.Counter()
http_n = collections.Counter()              # rute -> jumlah permintaan learner (semua status)
http_methods = collections.defaultdict(set)
for s in SERVERS:
    for line in z.open(PFX % s + 'telemetry/http.jsonl'):
        d = json.loads(line)
        if not in_win(d['ts']):
            continue
        st = d.get('status') or 0
        http_status_all[st // 100] += 1
        r = d.get('route') or d.get('path') or ''
        if not d.get('user') or d.get('user') == 'admin' or r.startswith('/api/admin'):
            continue
        if r == '/api/telemetry':
            http['POST /api/telemetry'].append(d['dur_ms'])
            continue
        if not (r.startswith('/api') or r.startswith('/labs/')):
            continue
        if r.startswith('/labs/'):
            r = '/api' + r
        http_status[(r, st)] += 1
        http_n[r] += 1
        http_methods[r].add(d.get('method'))
        if st < 400:
            http['%s %s' % (d.get('method'), r)].append(d['dur_ms'])
R['http_learner'] = {k: summ(v, 1000) for k, v in sorted(http.items(), key=lambda kv: -len(kv[1])) if len(v) >= 20}
R['http_status_class_all'] = {str(k) + 'xx': v for k, v in sorted(http_status_all.items())}
R['http_learner_errors'] = {'%s %s' % k: v for k, v in http_status.items() if k[1] >= 400}


def _mkey(r):
    ms = sorted(m for m in http_methods.get(r, ()) if m)
    return ('%s %s' % (ms[0], r)) if len(ms) == 1 else r


# waktu respons REST API sisi browser (Resource Timing), dibandingkan dengan log server
R['api_browser'] = {_mkey(r): summ(v, 1000) for r, v in sorted(res_dur.items(), key=lambda kv: -len(kv[1])) if len(v) >= 20}
R['api_browser_ttfb'] = {_mkey(r): summ(v) for r, v in sorted(res_ttfb.items(), key=lambda kv: -len(kv[1])) if len(v) >= 20}
R['api_browser_status'] = {'%s %s' % (_mkey(r), 'tanpa-status' if st is None else st): n for (r, st), n in sorted(res_status.items(), key=lambda kv: -kv[1])}
R['api_coverage'] = {_mkey(r): {'browser': res_n[r], 'server': http_n.get(r, 0)}
                     for r in sorted(res_n, key=lambda r: -res_n[r]) if res_n[r] >= 20}
_pp = sorted(res_page.values())
R['resource_validation'] = {'pages': len(_pp), 'per_page_p50': pct(_pp, 50), 'per_page_p95': pct(_pp, 95),
                            'per_page_max': _pp[-1] if _pp else None, 'pages_exactly_250': sum(1 for x in _pp if x == 250),
                            'api_events': sum(res_n.values()), 'api_status_unknown': sum(n for (r, st), n in res_status.items() if st is None)}

# ---------------------------------------------------------------- server.jsonl: start dan terminal
srv = collections.Counter()
for s in SERVERS:
    for line in z.open(PFX % s + 'telemetry/server.jsonl'):
        d = json.loads(line)
        if not in_win(d.get('ts', 0)):
            continue
        srv[d.get('event')] += 1
R['server_events'] = dict(srv)

# ---------------------------------------------------------------- beban vs metrik per menit
rows = []
for key, v in load.items():
    pm = per_min.get(key, {})
    echo = pm.get('term_echo_ms', [])
    rtt = pm.get('ws_rtt_terminal', [])
    rows.append({'s': key[0], 'm': key[1], **v,
                 'echo_n': len(echo), 'echo_p75': pct(echo, 75), 'echo_p95': pct(echo, 95),
                 'rtt_p75': pct(rtt, 75)})
R['minutes'] = len(rows)
ok = [r for r in rows if r['echo_n'] >= 20 and 'terminals' in r and 'learner_sessions' in r]
R['spearman'] = {
    'terminals_vs_echo_p75': spearman([r['terminals'] for r in ok], [r['echo_p75'] for r in ok]),
    'sessions_vs_echo_p75': spearman([r['learner_sessions'] for r in ok], [r['echo_p75'] for r in ok]),
    'terminals_vs_echo_p95': spearman([r['terminals'] for r in ok], [r['echo_p95'] for r in ok]),
    'n_minutes': len(ok),
}
rr = [r for r in ok if r['rtt_p75'] is not None]
R['spearman']['terminals_vs_rtt_p75'] = spearman([r['terminals'] for r in rr], [r['rtt_p75'] for r in rr])

# tingkat beban: kelompok sesi learner aktif per server-menit
BINS = [(1, 10), (11, 20), (21, 30), (31, 40), (41, 60)]
TBINS = [(0, 50), (51, 100), (101, 150)]
lv = collections.defaultdict(lambda: collections.defaultdict(list))
tv = collections.defaultdict(lambda: collections.defaultdict(list))
for key, v in load.items():
    ns = v.get('learner_sessions')
    nt = v.get('terminals')
    pm = per_min.get(key, {})
    for lo, hi in BINS:
        if ns is not None and lo <= ns <= hi:
            for k in ('term_echo_ms', 'ws_rtt_terminal', 'ws_rtt_labs', 'term_ready_ms', 'interaction_ms', 'lab_appear_ms', 'api_ms'):
                lv['%d-%d' % (lo, hi)][k].extend(pm.get(k, []))
            lv['%d-%d' % (lo, hi)]['_minutes'].append(1)
    for lo, hi in TBINS:
        if nt is not None and lo <= nt <= hi:
            for k in ('term_echo_ms', 'ws_rtt_terminal', 'term_ready_ms'):
                tv['%d-%d' % (lo, hi)][k].extend(pm.get(k, []))
            tv['%d-%d' % (lo, hi)]['_minutes'].append(1)
R['by_sessions'] = {b: {**{k: summ(x, THR.get(k)) for k, x in d.items() if k != '_minutes'},
                        'minutes': len(d['_minutes'])} for b, d in lv.items()}
# metrik RM1 (pemuatan halaman, REST API topologi, masuk, kesiapan laboratorium) per tingkat sesi yang sama
RM1K = {'page_load_ms': 2500, 'api_topology_ms': 1000, 'login_ms': 1000, 'lab_start_ms': 10000}
R['rm1_by_sessions'] = {}
for lo, hi in BINS:
    grp = [rm1_min[key] for key, v in load.items()
           if v.get('learner_sessions') is not None and lo <= v['learner_sessions'] <= hi and key in rm1_min]
    R['rm1_by_sessions']['%d-%d' % (lo, hi)] = {k: summ([x for g in grp for x in g.get(k, [])], t) for k, t in RM1K.items()}
# pemulihan terminal per tingkat sesi (menit ketika terminal terbuka kembali)
R['reconnect_by_sessions'] = {'%d-%d' % (lo, hi): summ([x for key, x in rec_min
    if lo <= (load.get(key, {}).get('learner_sessions') or 0) <= hi], 10000) for lo, hi in BINS}
R['by_terminals'] = {b: {**{k: summ(x, THR.get(k)) for k, x in d.items() if k != '_minutes'},
                         'minutes': len(d['_minutes'])} for b, d in tv.items()}

# per server: waktu buka terminal per tingkat sesi dan per tingkat terminal, serta korelasi di dalam server
bss = collections.defaultdict(lambda: collections.defaultdict(list))
bst = collections.defaultdict(lambda: collections.defaultdict(list))
wsr = collections.defaultdict(list)          # server -> (sesi, terminal, P75 buka terminal) per menit
for key, v in load.items():
    sv, ns, nt = key[0], v.get('learner_sessions'), v.get('terminals')
    tr = per_min.get(key, {}).get('term_ready_ms', [])
    for lo, hi in BINS:
        if ns is not None and lo <= ns <= hi:
            bss[sv]['%d-%d' % (lo, hi)].extend(tr)
    for lo, hi in TBINS:
        if nt is not None and lo <= nt <= hi:
            bst[sv]['%d-%d' % (lo, hi)].extend(tr)
    if len(tr) >= 3 and ns is not None and nt is not None:
        wsr[sv].append((ns, nt, pct(tr, 75)))
R['by_server_sessions_term_ready'] = {str(sv): {b: summ(x, 1000) for b, x in d.items() if x} for sv, d in sorted(bss.items())}
R['by_server_terminals_term_ready'] = {str(sv): {b: summ(x, 1000) for b, x in d.items() if x} for sv, d in sorted(bst.items())}
R['within_server_spearman_term_ready'] = {str(sv): {'sessions': spearman([r[0] for r in x], [r[2] for r in x]),
                                                    'terminals': spearman([r[1] for r in x], [r[2] for r in x]),
                                                    'n_minutes': len(x)} for sv, x in sorted(wsr.items())}

# ---------------------------------------------------------------- uji sensitivitas aturan analisis
# R7: batas selang pemasangan penutupan tidak normal dengan pembukaan ulang terminal
R['reconnect_sensitivity'] = {str(w): summ([g + r for g, r in reconnect_pairs if g <= w * 1000], 10000) for w in (60, 120, 300, 600)}
R['reconnect_pairing'] = {'reopen_total': counts['term_open_reconnect'], 'paired_any_gap': len(reconnect_pairs),
                          'paired_within_120s': sum(1 for g, r in reconnect_pairs if g <= 120000),
                          'gap_p50_s': (pct([g for g, r in reconnect_pairs], 50) or 0) / 1000,
                          'gap_p75_s': (pct([g for g, r in reconnect_pairs], 75) or 0) / 1000}
# R13: cara meringkas sampel sesi per menit (nilai terbesar, rata-rata, median, terkecil)
AGG = {'max': max, 'mean': lambda v: sum(v) / len(v), 'median': lambda v: pct(v, 50), 'min': min}
R['load_agg_sensitivity'] = {}
for an, fnc in AGG.items():
    grp = collections.defaultdict(lambda: collections.defaultdict(list))
    for key, smp in sess_samples.items():
        x = round(fnc(smp))
        pmk = per_min.get(key, {})
        for lo, hi in BINS:
            if lo <= x <= hi:
                for k in ('term_echo_ms', 'ws_rtt_terminal', 'term_ready_ms', 'interaction_ms'):
                    grp['%d-%d' % (lo, hi)][k].extend(pmk.get(k, []))
                grp['%d-%d' % (lo, hi)]['_m'].append(1)
    res = {}
    for b, d in grp.items():
        sm = {k: summ(v, THR.get(k)) for k, v in d.items() if k != '_m'}
        ok = all(sm[k]['n'] == 0 or sm[k]['p75'] <= THR[k] for k in sm)
        res[b] = {'minutes': len(d['_m']), 'term_ready_ms': sm.get('term_ready_ms'), 'meets_all': ok}
    R['load_agg_sensitivity'][an] = res

# ---------------------------------------------------------------- pendekatan INP per halaman
# Mengikuti cara Core Web Vitals: per halaman diambil interaksi terlambat, dengan mengabaikan satu interaksi
# terburuk untuk setiap 50 interaksi; lalu P75 dihitung antarhalaman.
def inp_page(v):
    v = sorted(v); k = len(v) // 50
    return v[-1 - k] if k < len(v) else v[-1]
R['inp_approx'] = summ([inp_page(v) for v in inter_pg.values() if v], 200)

# ---------------------------------------------------------------- cakupan kesiapan laboratorium (pembanding server)
# lab_start berhasil di server.jsonl: sebelum dan selama jendela ujian; total_s selama jendela sebagai pembanding
ls_pre = 0; ls_win = []; ls_resumed = 0
for s in SERVERS:
    for line in z.open(PFX % s + 'telemetry/server.jsonl'):
        d = json.loads(line)
        if d.get('event') != 'lab_start' or d.get('outcome') != 'started':
            continue
        if d.get('ts', 0) < T0:
            ls_pre += 1
        elif in_win(d['ts']):
            ls_win.append(d['total_s'] * 1000); ls_resumed += bool(d.get('resumed'))
R['lab_start_coverage'] = {'server_started_before_window': ls_pre, 'server_started_in_window': len(ls_win),
                           'server_resumed_in_window': ls_resumed, 'browser_measured': len(ev['lab_start_ms']),
                           'server_total_ms': summ(ls_win, 10000)}

# ---------------------------------------------------------------- kelengkapan page_load terhadap dokumen HTML yang dilayani server
# Dokumen HTML: GET /, /guide, /labs/{key} berstatus 200 pada http.jsonl (seluruh akun, termasuk permintaan sebelum login).
doc_n = 0; doc_nouser = 0; tele_status = collections.Counter()
for s in SERVERS:
    for line in z.open(PFX % s + 'telemetry/http.jsonl'):
        d = json.loads(line)
        if not in_win(d['ts']):
            continue
        p = (d.get('path') or '').split('?')[0]
        if d.get('method') == 'GET' and d.get('status') == 200 and re.match(r'^/($|guide$|labs/[^/]+$)', p):
            doc_n += 1
            doc_nouser += not d.get('user')
        if p.startswith('/api/telemetry'):
            tele_status[str(d.get('status'))] += 1
R['page_doc_coverage'] = {'html_docs_200': doc_n, 'html_docs_no_user': doc_nouser,
                          'page_load_learner': counts['page_load'], 'telemetry_post_status': dict(tele_status)}

# ---------------------------------------------------------------- pemeriksaan penerimaan pembaruan status (heuristik)
# Untuk setiap laboratorium yang dimulai (lab_start: started) atau dihentikan (lab_stopped) pada server.jsonl,
# dicari halaman learner lain dengan akun yang sama yang sedang terbuka (punya kejadian sebelum perubahan dan
# lebih dari 5 detik sesudahnya, bukan halaman pemicu), lalu diperiksa apakah halaman tersebut mencatat
# lab_appear / lab_disappear untuk laboratorium yang sama dalam -5..+60 detik.
import bisect
sync = {'start': collections.Counter(), 'stop': collections.Counter()}
for s in SERVERS:
    chg = []
    for line in z.open(PFX % s + 'telemetry/server.jsonl'):
        d = json.loads(line)
        if not in_win(d['ts']):
            continue
        if d.get('event') == 'lab_start' and d.get('outcome') == 'started':
            chg.append(('start', d))
        elif d.get('event') == 'lab_stopped':
            chg.append(('stop', d))
    pts = collections.defaultdict(list); rec = collections.defaultdict(list); trig = set()
    for line in z.open(PFX % s + 'telemetry/client.jsonl'):
        d = json.loads(line)
        if not LEARN(d) or not (T0 - 600 <= d.get('ts', 0) < T1 + 600):
            continue
        pts[(d.get('user'), d.get('page'))].append(d['ts'])
        t = d.get('type')
        if t in ('lab_appear', 'lab_disappear'):
            rec[(t, d.get('page'), d.get('lab'))].append(d['ts'])
        if t in ('lab_start', 'lab_stop'):
            trig.add((t, d.get('page'), d.get('lab')))
    for v in pts.values():
        v.sort()
    for kind, e in chg:
        rt, tt = ('lab_appear', 'lab_start') if kind == 'start' else ('lab_disappear', 'lab_stop')
        for (u, page), ts in pts.items():
            if u != e.get('group') or (tt, page, e.get('key')) in trig:
                continue
            if not (ts[0] < e['ts'] and ts[-1] > e['ts'] + 5):
                continue
            sync[kind]['open_pages'] += 1
            if any(e['ts'] - 5 <= x <= e['ts'] + 60 for x in rec.get((rt, page, e.get('key')), [])):
                sync[kind]['received'] += 1
R['state_sync_check'] = {k: dict(v) for k, v in sync.items()}

# ---------------------------------------------------------------- selang kepercayaan P75 (bootstrap klaster per halaman)
def boot_p75(rows, B=2000, seed=20261015):
    cl = collections.defaultdict(list)
    for _, page, v in rows:
        cl[page].append(v)
    keys = sorted(cl, key=str); rnd = random.Random(seed); bs = []
    for _ in range(B):
        xs = []
        for k in rnd.choices(keys, k=len(keys)):
            xs.extend(cl[k])
        bs.append(pct(xs, 75))
    return {'n': len(rows), 'clusters': len(keys), 'p75': pct([r[2] for r in rows], 75),
            'ci95_lo': pct(bs, 2.5), 'ci95_hi': pct(bs, 97.5), 'share_above_thr': sum(b > 1000 for b in bs) / B, 'B': B}
def _bin(key):
    ns = (load.get(key) or {}).get('learner_sessions')
    for lo, hi in BINS:
        if ns is not None and lo <= ns <= hi:
            return '%d-%d' % (lo, hi)
R['term_ready_ci'] = {'all': boot_p75(ready_ev)}
for b in ('31-40', '41-60'):
    R['term_ready_ci'][b] = boot_p75([r for r in ready_ev if _bin(r[0]) == b])

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, 'u1.json'), 'w', encoding='utf-8') as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
# data per menit untuk grafik (tanpa pengenal)
with open(os.path.join(OUT, 'per_menit.json'), 'w', encoding='utf-8') as f:
    json.dump(rows, f)
print('ok ->', OUT)
