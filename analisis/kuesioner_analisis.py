# -*- coding: utf-8 -*-
"""Analisis deskriptif kuesioner pasca-UTP, kategori Frontend (F1-F5) dan General (G1-G3).

Masukan : ../data/Kuisioner Pasca-UTP.zip (tidak diubah; dibaca langsung dari arsip)
Keluaran: keluaran/kuesioner.json (hanya angka agregat; tanpa nama, NIM, email, atau kelas)

Aturan (keputusan 0042):
- hanya butir F dan G; butir B (backend) dan S1 tidak dianalisis;
- satu NIM yang mengisi dua kali: dipakai jawaban terakhir;
- analisis deskriptif: sebaran 1-5, rata-rata, median, persentase setuju (4-5), netral (3), tidak setuju (1-2).
"""
import csv, io, json, re, zipfile, statistics, os
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ZIP = os.path.join(HERE, '..', 'data', 'Kuisioner Pasca-UTP.zip')

BUTIR = {   # kolom -> (kode, kategori)
    12: 'F1', 13: 'F2', 14: 'F3', 15: 'F4', 16: 'F5', 17: 'G1', 18: 'G2', 19: 'G3',
}
COL_NIM, COL_TS, COL_BROWSER, COL_SARAN, COL_KENDALA = 22, 0, 3, 24, 26

z = zipfile.ZipFile(ZIP)
nama = [n for n in z.namelist() if n.endswith('.csv') and 'Respons' in n][0]
R = list(csv.reader(io.StringIO(z.read(nama).decode('utf-8-sig', errors='replace'))))
hdr, rows = R[0], R[1:]
n_masuk = len(rows)

# satu NIM satu jawaban: jawaban terakhir
terakhir = {}
for r in rows:
    terakhir[r[COL_NIM].strip()] = r
rows = list(terakhir.values())
n = len(rows)

def skor(s):
    m = re.match(r'\s*([1-5])', s or '')
    return int(m.group(1)) if m else None

out = {'n_masuk': n_masuk, 'n': n, 'ganda_dihapus': n_masuk - n, 'butir': {}, 'kelompok': {}}
from datetime import datetime
ts = sorted((r[COL_TS] for r in R[1:]), key=lambda t: datetime.strptime(t, '%m/%d/%Y %H:%M:%S'))
out['periode_pengisian'] = [ts[0], ts[-1]]
out['perangkat_laptop_pc'] = sum(1 for r in rows if r[4].strip() == 'Laptop/PC')
out['browser'] = Counter(r[COL_BROWSER].strip() for r in rows).most_common()

for c, kode in BUTIR.items():
    v = [skor(r[c]) for r in rows]
    v = [x for x in v if x is not None]
    cnt = Counter(v)
    out['butir'][kode] = {
        'pernyataan': re.sub(r'^.*\[[A-Z]\d\.\s*|\]\s*$', '', hdr[c]).strip(),
        'n': len(v),
        'sebaran': {str(k): cnt.get(k, 0) for k in range(1, 6)},
        'rata2': round(statistics.mean(v), 2),
        'median': statistics.median(v),
        'setuju_pct': round(100 * sum(1 for x in v if x >= 4) / len(v), 1),
        'netral_pct': round(100 * sum(1 for x in v if x == 3) / len(v), 1),
        'tidak_setuju_pct': round(100 * sum(1 for x in v if x <= 2) / len(v), 1),
    }
for g in 'FG':
    ks = [k for k in out['butir'] if k[0] == g]
    out['kelompok'][g] = {
        'butir': ks,
        'rata2_butir': round(statistics.mean(out['butir'][k]['rata2'] for k in ks), 2),
        'setuju_pct_butir': round(statistics.mean(out['butir'][k]['setuju_pct'] for k in ks), 1),
    }

# pembanding sederhana: pengguna Chrome dan non-Chrome pada F2 (terminal) dan G2
def rata(kolom, filt):
    v = [skor(r[kolom]) for r in rows if filt(r)]
    v = [x for x in v if x]
    return (round(statistics.mean(v), 2), len(v)) if v else (None, 0)
out['browser_f2'] = {'chrome': rata(13, lambda r: r[COL_BROWSER].strip() == 'Chrome'),
                     'lain': rata(13, lambda r: r[COL_BROWSER].strip() != 'Chrome')}

# jawaban terbuka: pengelompokan sederhana berdasarkan kata kunci (indikatif; satu jawaban dapat masuk >1 tema)
sepele = re.compile(r'^\W*(tidak ada|tidak adaa|ga ada|gak ada|gaada|ngga ada|nggak ada|takdaa|belum ada|nihil|aman|oke|ok|sudah (bagus|baik|cukup)|cukup|tidak|-|\.)\W*$', re.I)
TEMA = {
    'Lag atau keterlambatan respons': r'lag|lemot|lambat|delay|ngeleg|freeze|ngefreeze|berat',
    'Koneksi atau sesi terputus': r'disconnect|putus|reconnect|log ?out|terkeluar|koneksi hilang|progress.*(hilang|dihapus)',
    'Salin-tempel pada terminal': r'copas|copy|paste',
    'Tata letak topologi dan panel': r'layout|topologi|panel|tab\b|interface|tampilan|sempit|dempet|digeser|di ?close',
    'Pencarian fitur atau node': r'nyari|mencari|bingung|belum memahami|kesulitan',
    'Panduan atau instruksi': r'panduan|guide|instruksi|modul|tutorial|cheatsheet|penjelasan',
}
teks = []
for r in rows:
    for c in (COL_KENDALA, COL_SARAN):
        t = r[c].strip()
        if t and not sepele.match(t): teks.append(t.lower())
out['terbuka'] = {'n_isian_bermakna': len(teks),
                  'tema': {k: sum(1 for t in teks if re.search(p, t)) for k, p in TEMA.items()}}
out['terbuka']['catatan'] = 'Kendala dan saran digabung; jawaban tanpa isi (misalnya "tidak ada") dikeluarkan; satu jawaban dapat masuk lebih dari satu tema.'

json.dump(out, open(os.path.join(HERE, 'keluaran', 'kuesioner.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps({k: out[k] for k in ('n_masuk', 'n', 'periode_pengisian', 'kelompok', 'browser_f2', 'terbuka')}, ensure_ascii=False, indent=1))
for k, v in out['butir'].items(): print(k, v['rata2'], v['median'], v['setuju_pct'], v['netral_pct'], v['tidak_setuju_pct'], v['sebaran'])
