[English](README.md) | [Bahasa Indonesia](README.id.md)

# FormClean

FormClean adalah skill agen AI sekaligus toolkit CLI Python untuk merapikan hasil ekspor Google Forms (`.csv` atau `.xlsx`) menjadi spreadsheet bersih, statistik ringkasan terstruktur, dan grafik PNG 300 DPI yang siap tempel ke laporan riset, skripsi, atau presentasi.

## Apa yang dikerjakan FormClean

- Mendeteksi tipe setiap kolom murni dari isi datanya, tanpa satu pun nama kolom yang di-hardcode: timestamp, email/identifier, skala Likert angka/berlabel/verbal (1-5 dan 1-7, bahasa Inggris dan Indonesia), pilihan tunggal, pilihan ganda checkbox (dipisah koma atau titik koma), angka numerik, dan isian teks bebas.
- Membersihkan data mentah secara otomatis: memangkas spasi berlebih dan karakter tak terlihat, menyamakan penanda data kosong (`""`, `"-"`, `"N/A"`, `"null"`), menghapus baris kosong, serta membuang duplikat persis maupun kiriman ganda yang tidak sengaja terkirim dua kali.
- Merapikan huruf besar-kecil yang tidak konsisten dan menggabungkan salah ketik ringan (misalnya `Undergradute` ke `Undergraduate`, atau `Pyhton` ke `Python`) memakai jarak Damerau-Levenshtein, sambil menjaga label bernomor atau berkode berbeda seperti `Year 1` vs `Year 2` dan `Option A` vs `Option B` agar tidak ikut tergabung.
- Menyimpan data bersih ke CSV UTF-8 (`cleaned_data.csv`), file Excel dua sheet yang rapi (`cleaned_data.xlsx` berisi `Cleaned Data` dan `Summary Stats`), serta laporan JSON yang mudah diaudit (`summary.json`).
- Membuat grafik PNG 300 DPI dengan judul dan label sumbu terbungkus otomatis, tinggi gambar dinamis, dan legenda yang tidak saling bertumpuk: ringkasan stacked bar 100% untuk skala Likert, distribusi per item Likert, diagram batang horizontal pilihan tunggal dan ganda, histogram numerik, serta linimasa pengisian harian.

## Struktur proyek

```text
formclean/
├── SKILL.md                           # Instruksi dan panduan kerja untuk coding agent
├── README.md                          # Dokumentasi bahasa Inggris
├── README.id.md                       # Dokumentasi bahasa Indonesia
├── requirements.txt                   # Daftar dependensi Python
├── scripts/
│   ├── detect.py                      # Detektor tipe kolom berbasis isi dan normalizer teks
│   ├── clean.py                       # Mesin pembersihan data, statistik, dan ekspor CSV/XLSX
│   ├── chart.py                       # Pembuat grafik PNG 300 DPI siap laporan
│   └── run_pipeline.py                # CLI satu perintah dari data mentah sampai grafik
├── references/
│   └── schema-and-heuristics.md       # Aturan deteksi kolom dan skema summary.json
├── examples/
│   └── sample_survey.csv              # Contoh kecil ekspor Google Forms
└── tests/
    ├── fixtures/
    │   ├── generate_fixtures.py       # Pembuat dataset survei berantakan sintetis
    │   ├── messy_survey.csv           # Fixture uji CSV berantakan
    │   └── messy_survey.xlsx          # Fixture uji XLSX berantakan
    └── test_formclean.py              # Pengujian unit dan end-to-end CLI
```

## Instalasi

Membutuhkan Python 3.10 ke atas.

```bash
pip install -r requirements.txt
```

## Mulai cepat

Jalankan pipeline lengkap memakai file contoh bawaan:

```bash
python scripts/run_pipeline.py --input examples/sample_survey.csv --output-dir output/sample
```

Atau jalankan langsung pada file `.csv` atau `.xlsx` hasil ekspor Google Forms milikmu:

```bash
python scripts/run_pipeline.py --input path/to/your_responses.xlsx --output-dir output/report
```

Setelah selesai, folder `output/report/` berisi:

- `cleaned_data.csv` (tabel bersih UTF-8 dengan kolom Likert berbentuk angka dan kategori seragam)
- `cleaned_data.xlsx` (file Excel rapi berisi sheet `Cleaned Data` dan `Summary Stats`)
- `summary.json` (jumlah baris, catatan setiap penggabungan huruf/typo, statistik per kolom, dan daftar grafik)
- `charts/*.png` (kumpulan grafik PNG 300 DPI beserta `charts/charts_manifest.json`)

## Opsi CLI

`scripts/run_pipeline.py` mendukung opsi berikut:

| Opsi | Default | Keterangan |
| :--- | :--- | :--- |
| `--input` | wajib | Path ke file `.csv` atau `.xlsx` mentah dari Google Forms |
| `--output-dir` | wajib | Folder keluaran untuk data bersih, JSON, dan grafik PNG |
| `--sheet` | sheet pertama | Nama sheet Excel atau indeks berbasis 0 |
| `--format` | `both` | Format ekspor data bersih: `both`, `csv`, atau `xlsx` |
| `--dedupe-mode` | `auto` | Mode hapus duplikat: `auto`, `exact`, `content`, atau `none` |
| `--keep` | `first` | Mempertahankan baris duplikat pertama (`first`) atau terakhir (`last`) |
| `--dpi` | `300` | Resolusi gambar PNG dalam satuan DPI |
| `--no-per-item-likert` | nonaktif | Hanya membuat grafik ringkasan Likert gabungan |
| `--max-categories` | `12` | Mengelompokkan kategori kecil ke `Other` jika melebihi batas ini |
| `--missing-token` | kosong | Tambahan teks yang dianggap kosong, tidak peka huruf besar-kecil (bisa diulang) |
| `--no-charts` | nonaktif | Hanya membersihkan data dan membuat `summary.json` tanpa merender PNG |

Tahap pembersihan dan pembuatan grafik juga bisa dijalankan terpisah:

```bash
python scripts/clean.py --input examples/sample_survey.csv --output-dir output/step
python scripts/chart.py --summary output/step/summary.json --data output/step/cleaned_data.csv --output-dir output/step/charts
```

## Menjalankan pengujian

Buat ulang fixture survei berantakan sintetis lalu jalankan seluruh pengujian:

```bash
python tests/fixtures/generate_fixtures.py
python -m pytest -v
```

Rangkaian uji memverifikasi deteksi kolom tanpa nama standar (`Q1` sampai `Q8`), pengaman penggabungan typo, eksekusi CLI untuk input CSV dan XLSX, struktur sheet Excel, serta keberadaan file PNG, format gambar, dan dimensi piksel 300 DPI.

## Memakai sebagai skill agen AI

Salin folder `formclean/` ke direktori `.agents/skills/formclean/` di workspace proyek (atau secara global di `~/.gemini/config/skills/formclean/`). Coding agent akan otomatis membaca `SKILL.md` saat diminta membersihkan ekspor kuesioner atau membuat grafik laporan riset.
