# BPOMCheck — Temporal Fact-Checking Regulasi BPOM

Sistem **Temporal Fact-Checking** (Use Case C) untuk memverifikasi kebenaran klaim regulasi **Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik** berdasarkan tanggal acuan (`as_of`), lengkap dengan eksperimen bertingkat **B0–B6**, ablation **A1–A7**, human review, red-team suite, dan serving UI/API.

---

## Arsitektur & Peta Codebase

```text
projek/
├── src/bpomcheck/                      # Library inti sistem (dipakai bersama oleh script, Colab, & UI)
│   ├── config.py                       # Konstanta model (Qwen2.5-3B, MiniLM, bge-reranker) & kontrak JSON B0-B6
│   ├── chunking.py                     # 3 strategi potong teks untuk Ablation A1 (fixed, heading, hierarchical)
│   ├── bm25_index.py                   # Mesin pencari kata eksak lokal (BM25Okapi)
│   ├── temporal.py                     # Hakim tanggal berlaku & relasi cabut/ubah (dari validity.csv)
│   └── retrieval.py                    # Hybrid Retrieval (BM25 + Qdrant + RRF + Reranker + Filter Temporal)
│
├── scripts/                            # Script eksekusi, dikelompokkan per tahap kerja
│   ├── step1_corpus_collection/        # [SELESAI] Ambil & ekstrak 300 PDF JDIH BPOM
│   │   ├── collect.py                  # Scraper resmi JDIH BPOM (patuh robots.txt)
│   │   ├── extract.py                  # Ekstraksi teks per halaman -> data/manifests/documents.jsonl
│   │   └── audit.py                    # Verifikasi jumlah >= 300 dokumen
│   │
│   ├── step2_qdrant_check/             # [SELESAI] Verifikasi & identifikasi Qdrant Cloud
│   │   ├── check_qdrant.py             # Cek koneksi & API key dari .env
│   │   ├── inspect_qdrant.py           # Cek koleksi `bpom_regulations` (31.365 points, 384-dim)
│   │   └── detect_embedder.py          # Deteksi model embedding (paraphrase-multilingual-MiniLM-L12-v2)
│   │
│   └── step3_manifests_and_bm25/       # [AKTIF] Kunci manifest temporal & bangun index BM25 lokal
│       ├── build_manifests.py          # Buat corpus_manifest_v1.json, validity.csv, focus_theme_docs.csv
│       └── build_bm25.py               # Bangun index BM25 lokal (fixed, heading, hierarchical)
│
├── data/
│   ├── manifests/                      # Data korpus & tabel masa berlaku terkunci
│   │   ├── documents.jsonl             # Teks lengkap per halaman dari 300 dokumen BPOM
│   │   ├── corpus_manifest_v1.json     # Manifest terkunci + aggregate SHA-256 + lisensi UU 28/2014 Ps. 43a
│   │   ├── validity.csv                # Tabel tanggal efektif, pencabutan (revoked_on), & relasi antar aturan
│   │   ├── focus_theme_docs.csv        # 57 dokumen tema fokus (Obat Bahan Alam, Suplemen, Kosmetik)
│   │   ├── source_register.csv         # Provenance URL & SHA-256 asli
│   │   └── extraction_audit_clean.csv  # Audit ekstraksi versi bersih
│   ├── indexes/                        # Index BM25 lokal (.pkl, di-ignore git karena ukuran besar)
│   └── logs/failed_downloads.csv       # Log URL gagal saat Step 1
│
├── docs/
│   ├── adr/001-stack-and-theme.md      # Architecture Decision Record (stack open-weight & tema fokus)
│   └── next_steps.md                   # Catatan awal peta proyek
│
├── .env / .env.example                 # Konfigurasi QDRANT_URL & QDRANT_API_KEY
├── requirements.txt                    # Daftar dependensi Python
└── NLP_IR.pdf                          # Dokumen spesifikasi tugas
```

---

## Setup Environment Lokal

Gunakan environment conda `bpom` (Python 3.11+):

```bash
conda activate bpom
pip install -r requirements.txt
```

Pastikan `.env` di root project berisi `QDRANT_URL` dan `QDRANT_API_KEY`.

---

## Cara Menjalankan Tiap Tahap

### Step 1 — Corpus Collection *(Sudah Selesai)*
Mengumpulkan 300 PDF peraturan dari `jdih.pom.go.id` dan mengekstraknya ke `data/manifests/documents.jsonl`. Tidak perlu dijalankan ulang.

### Step 2 — Qdrant Diagnostics *(Sudah Selesai)*
```bash
python scripts/step2_qdrant_check/check_qdrant.py
python scripts/step2_qdrant_check/inspect_qdrant.py
python scripts/step2_qdrant_check/detect_embedder.py
```
Hasil terverifikasi: koleksi `bpom_regulations` berisi **31.365 chunk** dengan embedder `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384-dim, plain text).

### Step 3 — Manifests, Validity Table & Local BM25 *(Ongoing)*
> **Catatan:**  
> File index BM25 (`data/indexes/bm25_*.pkl`, ukuran ~40–93 MB) sengaja di-ignore dari Git agar repo tetap ringan.Cukup `git pull` (karena `data/manifests/documents.jsonl` sudah ada di Git) lalu jalankan perintah di bawah, index otomatis terbuat di laptop masing-masing dalam ~8–30 detik:

```bash
# 1. Kunci corpus_manifest_v1.json & bangun validity.csv (deteksi anomali tanggal + relasi pencabutan)
python scripts/step3_manifests_and_bm25/build_manifests.py

# 2. Bangun index BM25 lokal di laptopmu (default `fixed` ~8 detik; atau tambah `heading hierarchical` untuk A1)
python scripts/step3_manifests_and_bm25/build_bm25.py --strategies fixed heading hierarchical
```

---

## Status Progres Saat Ini

- [x] **Step 1 & 2:** 300 dokumen BPOM terkumpul, diekstrak, dan terindeks di Qdrant Cloud (`bpom_regulations`).
- [x] **Step 3:** `corpus_manifest_v1.json` & `validity.csv` terkunci (57 dokumen tema fokus, 18 anomali tanggal terdeteksi & diperbaiki, 98 relasi pencabutan tertaut) + 3 index BM25 lokal siap pakai + modul `src/bpomcheck/retrieval.py` & `temporal.py` selesai.
- [ ] **Step 4 (Selanjutnya):** Generate 105 draft klaim benchmark + Sheet Anotasi 2 orang + kunci split `train/dev/test` & `qrels`.
- [ ] **Step 5:** Notebook Google Colab (auto-save ke Drive) untuk **B0–B4**, **QLoRA (B5)**, dan **Guarded Agent (B6)** + Ablation **A1–A7** & **Red-Team 20 kasus**.
- [ ] **Step 6:** Locked Test (3x run), **FastAPI + Streamlit UI**, dan laporan akhir.
