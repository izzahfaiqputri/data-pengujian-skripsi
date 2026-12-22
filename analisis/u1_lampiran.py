# -*- coding: utf-8 -*-
"""Lingkungan ketujuh server UTP untuk lampiran (tanpa IP, hostname, akun, dan kode kelompok).

Keluaran: analisis/keluaran/u1_lampiran.json
"""
import os, re, json, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, 'data', 'utp-2026-10-15-data.zip')
PFX = 'utp-2026-10-15/data/utp-%d/'
AMAN = ('MNIPLAB_ENVIRONMENT', 'MNIPLAB_LAB_MODE', 'MNIPLAB_LAB_CAP', 'MNIPLAB_SESSION_PER_USER_CAP',
        'MNIPLAB_SESSION_IDLE_TIMEOUT', 'MNIPLAB_TERMINAL_GLOBAL_CAP', 'MNIPLAB_TERMINAL_PER_SESSION_CAP',
        'MNIPLAB_TERMINAL_IDLE_TIMEOUT', 'MNIPLAB_TELEMETRY_DIR')

z = zipfile.ZipFile(ZIP)
out = {}
for s in range(1, 8):
    m = json.loads(z.read(PFX % s + 'meta.json'))
    ts = m.get('timesync', '')
    g = lambda k: (re.search(k + r':\s*([^\n]+)', ts) or [None, None])[1]
    out[str(s)] = {
        'cpu_model': m.get('cpu_model'), 'cpus': m.get('cpus'), 'mem_total_mb': m.get('mem_total_mb'),
        'kernel': m.get('kernel'), 'docker': m.get('docker'),
        'image': (m.get('image') or '').split(' ', 2)[-1] if m.get('image') else None,
        'commit': (m.get('git') or '').split('\n')[0][:7],
        'ntp_offset': g('Offset'), 'ntp_delay': g('Delay'), 'ntp_stratum': g('Stratum'),
        'groups': len(json.loads(m['assignments'])['assignments']) if m.get('assignments') else None,
        'settings': {k: v for k, v in (m.get('settings') or {}).items() if k in AMAN},
    }
os.makedirs(os.path.join(ROOT, 'analisis', 'keluaran'), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, 'analisis', 'keluaran', 'u1_lampiran.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
