# BPOMCheck — Temporal Fact-Checking Regulasi BPOM

Sistem **Temporal Fact-Checking** (Use Case C) untuk memverifikasi kebenaran klaim regulasi **Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik** berdasarkan tanggal acuan (`as_of`), lengkap dengan eksperimen bertingkat **B0–B6**, ablation **A1–A7**, human review, red-team suite, dan serving UI/API.

---

## Arsitektur & Peta Codebase

```text
projek/
├── src/bpomcheck/                      # Library inti sistem (dipakai bersama oleh semua anggota, Colab, & UI)
│   ├── config.py                       # Konstanta model (Qwen2.5-3B, MiniLM, bge-reranker) & kontrak JSON B0-B6
│   ├── chunking.py                     # 3 strategi potong teks untuk Ablation A1 (fixed, heading, hierarchical)
│   ├── bm25_index.py                   # Mesin pencari kata eksak lokal (BM25Okapi)
│   ├── temporal.py                     # Hakim tanggal berlaku & relasi cabut/ubah (dari validity.csv)
│   ├── retrieval.py                    # Hybrid Retrieval (BM25 + Qdrant + RRF + Reranker + Filter Temporal)
│   ├── prompts.py                      # Loader Prompt Registry YAML + hash SHA-256
│   ├── metrics.py                      # Evaluation Harness (Recall, nDCG, MRR, Macro-F1, Temporal Acc, Repeatability)
│   ├── llm.py                          # Wrapper Qwen2.5-3B-Instruct 4-bit (+ opsional adapter LoRA) & JSON parser
│   └── baselines.py                    # Runner B0, B1, B2, dan B3 (Anggota 1)
│
├── prompts/                            # Prompt Registry berversi (YAML) untuk B0-B6 & Verifier
├── notebooks/                          # Notebook Google Colab (per pembagian anggota tim)
│   └── part1_sasi_b0_to_b3_and_a1_a2.ipynb
│
├── api/main.py                         # FastAPI server (/check, /health) + fallback & trace logger JSONL
├── ui/app.py                           # Streamlit UI untuk live demo
│
├── scripts/                            # Script eksekusi, dikelompokkan per tahap kerja
│   ├── step1_corpus_collection/        # [SELESAI] Ambil & ekstrak 300 PDF JDIH BPOM
│   ├── step2_qdrant_check/             # [SELESAI] Verifikasi Qdrant Cloud (`bpom_regulations`, MiniLM 384-dim)
│   ├── step3_manifests_and_bm25/       # [SELESAI] Kunci manifest temporal & bangun index BM25 lokal
│   └── step4_benchmark_prep/           # [AKTIF] Draft klaim & script adjudikasi + kunci train/dev/test
│
├── data/
│   ├── manifests/                      # Data korpus & tabel masa berlaku terkunci (corpus_manifest_v1.json, validity.csv, focus_theme_docs.csv)
│   ├── indexes/                        # Index BM25 lokal (.pkl, di-ignore git karena ukuran besar)
│   └── logs/                           # Log download & trace serving API
│
├── docs/adr/001-stack-and-theme.md     # Architecture Decision Record (stack open-weight & tema fokus)
├── requirements.txt                    # Daftar dependensi Python
└── NLP_IR.pdf                          # Dokumen spesifikasi tugas
```

---

## Panduan Kerja Tim (3 Orang) & Aturan Wajib

Agar nilai B0–B6 bisa dibandingkan secara ilmiah dan nggak bentrok di Git, semua anggota **wajib** mengikuti kontrak yang sama:

| Anggota | Bagian Coding & Eksperimen | Tugas Review & Laporan |
|---|---|---|
| **Anggota 1 (Sasi)** | Fondasi bersama (`retrieval.py`, `temporal.py`, `prompts/`, `metrics.py`), **B0, B1, B2, B3** + Ablation **A1 & A2**, **FastAPI + Streamlit UI** | **Annotator 1** (105 klaim) + gabung hasil & jalankan Locked Test final |
| **Anggota 2** | **B4** (Self-Corrective RAG) + Ablation **A3, A6, A7** | **Annotator 2** (105 klaim, blind) + bagian Data, Anotasi, & B4 |
| **Anggota 3** | **B5** (Fine-Tuning QLoRA), **B6** (Guarded Agentic LLM + 4 tools), Ablation **A4 & A5**, **Red-Team 20 kasus** | **Adjudicator** (wasit konflik anotasi) + bagian Fine-Tuning, Agent, & Keamanan |

### Aturan Ketat Saat Membuat Kode B0–B6
1. **Model Dasar WAJIB Sama:** Semua konfigurasi B0–B5 harus memakai `Qwen/Qwen2.5-3B-Instruct` lewat `LocalQwenRunner` (`src/bpomcheck/llm.py`).
2. **Gunakan Prompt Registry:** Ambil prompt dari `PromptRegistry` (`prompts/*.yaml`) agar versi & hash tercatat otomatis.
3. **Format Output Seragam:** Kembalikan dict sesuai `FactCheckOutput` (`src/bpomcheck/config.py`) dan simpan ke `runs/<run_id>/outputs.jsonl` (1 baris per klaim).
4. **Satu Alat Ukur:** Hitung semua skor lewat `evaluate_predictions()` di `src/bpomcheck/metrics.py`.
5. **Eksperimen Pakai `dev`:** Semua penyetelan & Ablation A1–A7 dijalankan di `benchmark/dev.jsonl`. Jangan menyentuh `benchmark/test.jsonl` sampai tahap Locked Test final!

---

## Cara Menjalankan Eksperimen di Google Colab (Untuk Semua Anggota)

Kalian **tidak perlu** upload manual folder `src/`, `prompts/`, `data/manifests/`, atau file `.pkl` ke Google Drive! Cukup ikuti 3 langkah ini di notebook Colab masing-masing (GPU **T4**):

### Cell 1 — Mount Drive & Clone Repo dari GitHub
```python
from google.colab import drive
drive.mount('/content/drive')

!git clone https://github.com/USERNAME/REPO_BPOMCHECK.git /content/projek
%cd /content/projek
!pip install -q transformers accelerate bitsandbytes sentence-transformers qdrant-client rank-bm25 pydantic pyyaml scikit-learn python-dotenv
```
*(Saat pop-up Google Drive muncul, klik Allow — tidak ada password/credential yang ditulis di kode).*

### Cell 2 — Setup Qdrant & Bangun Index BM25 (~8 detik)
Simpan `QDRANT_URL` dan `QDRANT_API_KEY` di menu **Secrets (ikon kunci 🔑 di sidebar kiri Colab)**, lalu jalankan:
```python
from pathlib import Path
from google.colab import userdata

Path(".env").write_text(
    f"QDRANT_URL={userdata.get('QDRANT_URL')}\n"
    f"QDRANT_API_KEY={userdata.get('QDRANT_API_KEY')}\n"
)
!python scripts/step3_manifests_and_bm25/build_bm25.py --strategies fixed
```

### Cell 3 — Import Library Bersama & Simpan Hasil ke Google Drive
```python
import sys
sys.path.insert(0, "src")

from bpomcheck.llm import LocalQwenRunner
from bpomcheck.retrieval import BPOMRetriever
from bpomcheck.prompts import PromptRegistry
from bpomcheck.metrics import evaluate_predictions, load_jsonl
```
Simpan hasil per 1 soal langsung ke `/content/drive/MyDrive/BPOMCheck/runs/<run_id>/outputs.jsonl` (lihat contoh lengkap auto-resume di `notebooks/part1_sasi_b0_to_b3_and_a1_a2.ipynb`).

---

## Setup & Demo Lokal (FastAPI + Streamlit)

```bash
conda activate bpom
pip install -r requirements.txt

# Jika baru pertama kali clone di laptop baru, bangun index BM25 lokal (~8 detik):
python scripts/step3_manifests_and_bm25/build_bm25.py --strategies fixed heading hierarchical

# Jalankan API & UI Demo (di 2 terminal berbeda):
uvicorn api.main:app --port 8000
streamlit run ui/app.py
```

---

## Status Progres Saat Ini

- [x] **Step 1 & 2:** 300 dokumen BPOM terkumpul, diekstrak, dan terindeks di Qdrant Cloud (`bpom_regulations`, MiniLM 384-dim).
- [x] **Step 3:** `corpus_manifest_v1.json` & `validity.csv` terkunci + 3 index BM25 lokal + `retrieval.py`, `temporal.py`, `prompts/`, `metrics.py` selesai.
- [x] **Step 4 (Selesai & Terkunci):** 105 klaim sudah dianotasi blind oleh Anggota 1 & 2 (`Agreement 54,29%`, `Cohen's κ = 0.3026`) dan 48 konflik sudah diadjudikasi Anggota 3 → terkunci di `benchmark/` (`train.jsonl` 20, `dev.jsonl` 25, `test.jsonl` 60, `qrels_pages.tsv`, `split_manifest.json`).
- [x] **Step 5 (Bagian Anggota 1):** `llm.py`, `baselines.py` (B0–B3), `notebooks/part1_sasi_b0_to_b3_and_a1_a2.ipynb` (A1–A2 + B0–B3), `api/main.py`, dan `ui/app.py` selesai.
- [ ] **Step 5 (Bagian Anggota 2 & 3):** Implementasi B4 (A3, A6, A7) dan B5–B6 (A4–A5, Red-Team).
- [ ] **Step 6:** Locked Test (`test.jsonl` + 3x repeatability run), screenshot demo, dan laporan akhir.
