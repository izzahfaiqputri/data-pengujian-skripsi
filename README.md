# Kode Pengolahan Data: Kinerja Antarmuka Mininet-IPLab

Skrip pengolahan data untuk skripsi *Analisis Kinerja dan Responsivitas Antarmuka Mininet-IPLab pada Ujian Tengah Praktikum Jaringan Komputer Berdasarkan Telemetri Web Browser dan Respons Pengguna* (Teknik Informatika, FILKOM Universitas Brawijaya).

## Isi

| Berkas | Fungsi | Keluaran di `analisis/keluaran/` |
|---|---|---|
| `analisis/u1_analisis.py` | Pengolahan utama telemetri browser, log server, dan rekaman beban selama UTP | `u1.json`, `per_menit.json` |
| `analisis/u1_tambahan.py` | Analisis tambahan untuk perbandingan dan grafik | `u1_tambahan.json` |
| `analisis/u1_lampiran.py` | Ringkasan lingkungan ketujuh server | `u1_lampiran.json` |
| `analisis/kuesioner_analisis.py` | Analisis deskriptif kuesioner pasca-UTP | `kuesioner.json` |

## Data tidak disertakan

Rekaman UTP memuat alamat IP, pengenal sesi, dan kode kelompok praktikan, sedangkan jawaban kuesioner memuat identitas responden. Karena itu, data mentah tidak disertakan di repositori ini dan skrip tidak dapat dijalankan tanpanya. Skrip hanya menulis ringkasan agregat.

## Cara menjalankan

Kebutuhan: Python 3 (hanya pustaka bawaan). Letakkan arsip berikut di folder `data/`:

- `data/utp-2026-10-15-data.zip`
- `data/Kuisioner Pasca-UTP.zip`

Jalankan berurutan dari folder utama repositori:

```
python analisis/u1_analisis.py
python analisis/u1_tambahan.py
python analisis/u1_lampiran.py
python analisis/kuesioner_analisis.py
```
