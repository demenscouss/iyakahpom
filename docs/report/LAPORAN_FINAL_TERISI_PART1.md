# LAPORAN FINAL PROJECT — TEMU KEMBALI INFORMASI
**IYAKAH POM? Temporal Fact-Checking Peraturan Produk berdasarkan BPOM**

**Disusun oleh:**
- Piero Muharoja Anantra (L0223035)
- Salma Fatila Ghaisani (L0223040)
- Sasi Kirana Hardianti (L0223043)

Program Studi Sains Data, Fakultas Teknologi Informasi dan Sains Data  
Universitas Sebelas Maret, Surakarta — 2026

> **Catatan Status Dokumen:** Bagian **1, 2, 3, 4.1–4.2 (B0–B3 `dev`), 5.1–5.2 (A1–A2 `dev`), 6.1, 6.4, dan 7** telah dikoreksi dan diisi penuh berdasarkan artefak & hasil eksperimen nyata hingga **17 Desember 2026**. Bagian yang ditandai `[MENUNGGU ...]` disiapkan untuk diisi setelah eksperimen Anggota 2 (B4, A3/A6/A7), Anggota 3 (B5–B6, A4/A5, Red-Team), dan Locked Test selesai.

---

## Daftar Koreksi Terhadap `[DRAFT] LAPORAN PROJEK.pdf`
1. **Perbaikan Typo & Placeholder:** `"izin edat"` → `"izin edar"`; `"administratif remis"` → `"administratif resmi"`; placeholder `"sek"` (Subbab 1.2), `"Tabel 2.1 xxx"`, dan karakter `"e"` di bawah Tabel 2.1 telah dihapus/diisi.
2. **Penyesuaian Spesifikasi `as_of` (Subbab 1.1):** Kontrak input sistem (`CheckRequest` & `FactCheckOutput`) mewajibkan tanggal acuan `as_of` berformat `YYYY-MM-DD` secara eksplisit agar evaluasi deterministik.
3. **Penambahan Ruang Lingkup Tema Fokus (Subbab 1.1 & 2.1):** Tetap mempertahankan seluruh **300 dokumen** di index (memenuhi syarat wajib korpus dan menjadi *distractor* realistis), sementara pembuatan benchmark & audit relasi temporal difokuskan pada **57 dokumen tema Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik**.
4. **Klarifikasi Mekanisme Temporal & Verifier pada RQ (Subbab 1.3):**
   - *RQ1:* Sistem menyaring dokumen yang `BELUM_BERLAKU` pada `as_of` (*preventing future leakage*) sekaligus menyuntikkan badge status untuk dokumen yang `TIDAK_BERLAKU / DICABUT` agar bukti pencabutan tetap terbaca sebagai dasar putusan `REFUTED`.
   - *RQ2:* Verifikasi klaim di B4 menggunakan **LLM-based Independent Claim Verifier** (`prompts/verifier_v1.yaml`), bukan model NLI terpisah.

---

## 1. Ringkasan Eksekutif & Definisi Masalah

### 1.1. Use Case dan Problem Statement
Sistem ini dirancang menggunakan pendekatan *temporal fact-checking* (Use Case C) untuk menjawab tantangan verifikasi informasi pada domain regulasi obat dan makanan yang diterbitkan oleh Jaringan Dokumentasi dan Informasi Hukum Badan Pengawas Obat dan Makanan (JDIH BPOM). Pemilihan *temporal fact-checking* didasarkan pada karakteristik unik korpus regulasi: suatu peraturan memiliki siklus hidup dinamis yang mencakup tanggal pengundangan, tanggal mulai berlaku efektif, pencabutan, serta perubahan sebagian (amandemen).

Target penggunanya mencakup pelaku usaha (UMKM pangan/kosmetik/obat tradisional/suplemen), tenaga profesional *regulatory affairs*, peneliti, serta masyarakat umum yang sering terpapar klaim ambigu atau disinformasi terkait ambang batas bahan, syarat **izin edar**, dan status keberlakuan aturan BPOM.

Batasan ruang lingkup sistem ditetapkan sebagai berikut:
1. Seluruh **300 dokumen** resmi JDIH BPOM tetap diindeks sebagai basis pencarian, dengan fokus evaluasi benchmark pada **57 dokumen tema Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik** (`focus_theme_docs.csv`).
2. Sistem mengevaluasi kebenaran klaim secara ketat berdasarkan tanggal acuan **`as_of` (`YYYY-MM-DD`)** yang diinputkan pada setiap kueri, bukan sekadar status peraturan saat ini.
3. Sistem berfungsi sebagai verifikator berbasis bukti dan tidak menggantikan keputusan administratif **resmi** atau fatwa hukum dari BPOM.

### 1.2. Spesifikasi Input/Output & Kontrak Schema
Seluruh konfigurasi pembanding (**B0–B6**) mematuhi kontrak input dan output JSON (`FactCheckOutput` pada `src/bpomcheck/config.py`) yang seragam:

- **Input:**
  - `query_id` (`string`): Identitas unik kueri (mis. `"Q032"`).
  - `claim` (`string`): Pernyataan regulasi yang diuji.
  - `as_of` (`string`, `YYYY-MM-DD`): Tanggal acuan evaluasi kebenaran klaim.
- **Output JSON Contract:**
  ```json
  {
    "query_id": "Q032",
    "as_of": "2025-04-23",
    "verdict": "SUPPORTED",
    "claim_decomposition": [
      "PerBPOM Nomor 25 Tahun 2023 mengatur kriteria dan tata laksana registrasi obat bahan alam.",
      "PerBPOM Nomor 25 Tahun 2023 berlaku aktif pada tanggal 2025-04-23."
    ],
    "evidence_for": [
      {
        "evidence_id": "BPOM_347685949501a476#p1",
        "quote": "Peraturan Badan Pengawas Obat dan Makanan Nomor 25 Tahun 2023..."
      }
    ],
    "evidence_against": [],
    "citations": ["BPOM_347685949501a476#p1"],
    "rationale": "PerBPOM No. 25/2023 efektif sejak 2023-10-13 dan baru dicabut pada 2026-11-03, sehingga aktif pada 2025-04-23.",
    "abstained": false,
    "abstain_reason": null
  }
  ```
  *(Untuk klaim tanpa bukti memadai, `verdict` wajib bernilai `"NOT_ENOUGH_EVIDENCE"` dengan `"abstained": true` dan `"abstain_reason"` terisi).*

### 1.3. Research Questions
1. Seberapa besar peningkatan kinerja pencarian bukti (`Recall@k`, `nDCG@10`, `MRR@10`, dan *Temporal Accuracy*) yang dihasilkan oleh kombinasi *hybrid retrieval* (BM25 + *dense semantic search* + *reranker*) serta *temporal filtering & status enrichment* (menyaring dokumen `BELUM_BERLAKU` dan menandai dokumen `TIDAK_BERLAKU` pada `as_of`) dibandingkan *baseline dense retrieval* tanpa sadar-waktu?
2. Seberapa signifikan pengaruh penambahan modul **LLM-based Independent Claim Verifier** (`B4`) serta adaptasi domain **QLoRA** (`B5`) dalam membedakan klaim `SUPPORTED` dan `REFUTED` serta menjaga validitas sitasi pada kasus perubahan/pencabutan regulasi lintas tahun?
3. Seberapa efektif mekanisme *abstain* (`NOT_ENOUGH_EVIDENCE`) yang dikalibrasi oleh prompt terstruktur (`B1`), verifikator (`B4`), dan *guarded tool calling* (`B6`) dalam menekan *False-Confident Verdict Rate* pada kueri *out-of-scope* maupun kueri dengan tanggal `as_of` sebelum peraturan diterbitkan?

---

## 2. Data Corpus, Benchmark & Anotasi

### 2.1. Data Provenance & Corpus Audit
*(Tabel 2.1 dari draf awal dipertahankan, ditambah audit lanjutan Stage 2 di bawah ini).*

| Metrik Audit Lanjutan (`build_manifests.py`) | Jumlah / Nilai | Keterangan / Sumber Bukti |
|---|---|---|
| Total Korpus Bersih Terkunci | **300 dokumen** | `corpus_manifest_v1.json` (`aggregate SHA-256: 129ca1d26b86ca4a...`) |
| Dokumen Tema Fokus | **57 dokumen** | Obat Bahan Alam, Suplemen Kesehatan, Kosmetik (`focus_theme_docs.csv`); **29** memiliki relasi pencabutan/perubahan aktif |
| Anomali Tanggal Portal Terdeteksi | **18 dokumen** | `tanggal_diundangkan < tanggal_disahkan` (mis. PerBPOM 18/2026 & 19/2026 swap `MM/DD` `11 Mar 2026` → `2026-11-03`), dicatat & diperbaiki di `validity.csv` |
| Relasi Pencabutan Tertaut | **98 relasi** | Tautan timbal-balik `revoked_by_doc_ids`, `revokes_doc_ids`, dan `revoked_on` di `validity.csv` |
| Lisensi & Hak Penggunaan | UU No. 28/2014 Ps. 43 huruf a | Peraturan perundang-undangan publik Pemerintah RI (JDIH BPOM) untuk penelitian akademik |

### 2.2. Konstruksi Benchmark & Split
Sebanyak **105 klaim** dibangun dari dokumen tema fokus dan dikelompokkan ke dalam 4 *slice* uji:
- `easy_single_pasal`: **30 klaim** (verifikasi ketentuan/angka/kewajiban dari satu pasal).
- `temporal_conflict`: **30 klaim** (uji status aktif, sudah dicabut, atau belum berlaku pada `as_of`).
- `unanswerable_nei`: **25 klaim** (klaim di luar cakupan regulasi BPOM, mis. tarif bea cukai, HET, BPJS, pasal fiktif).
- `multi_hop`: **20 klaim** (rantai pencabutan aturan lama ↔ aturan baru atau gabungan lintas pasal).

Dataset dibagi secara berstrata berdasarkan `(slice, gold_verdict)` dan dikunci di `benchmark/split_manifest.json`:
- **`train.jsonl`:** **20 klaim** (`sha256: 7eae40086732c474...`) — khusus *few-shot* & pelatihan QLoRA.
- **`dev.jsonl`:** **25 klaim** (`sha256: 80adaf3e5b95e80b...`) — khusus evaluasi pemilihan konfigurasi & Ablation A1–A7.
- **`test.jsonl`:** **60 klaim** (`sha256: 965b90a3f26828d2...`) — *locked test* akhir.
- **`qrels_pages.tsv`:** Qrels level halaman (`BPOM_xxx#pN`, relevansi `2`) hanya untuk klaim *answerable*; klaim `NOT_ENOUGH_EVIDENCE` tidak diberi qrels buatan.
- **Distribusi Label Final (105 klaim):** `SUPPORTED`: **40**, `NOT_ENOUGH_EVIDENCE`: **33**, `REFUTED`: **32**.
- **Near-Duplicate Check:** Maksimum *5-gram Jaccard* antara `(train+dev)` vs `test` = `0.6216`.

### 2.3. Human Review & Adjudication
- **Blind Annotation:** 105 klaim dilabeli secara independen oleh 2 annotator (`annotator_1_sasi.csv` & `annotator_2_teman.csv`) tanpa saling melihat label.
- **Inter-Annotator Agreement:** *Raw Agreement* = **54,29%** (`57/105` sama), **Cohen's κ = 0.3026**.
- **Adjudication:** Seluruh **48 perbedaan label** diputuskan oleh Anggota 3 (Adjudicator) dengan catatan resolusi pada `benchmark/annotation/disagreement_log.csv`.

---

## 3. Arsitektur Sistem & Keputusan Desain

### 3.1. Diagram Arsitektur End-to-End
```mermaid
flowchart LR
  D[300 Dokumen JDIH BPOM] --> C[Chunking A1]
  C --> B[(BM25 Lokal)]
  C --> Q[(Qdrant Cloud 384-dim)]
  V[(validity.csv & TemporalRegistry)] --> F
  IN[Klaim + as_of] --> P[Query Planner / B4]
  P --> B & Q --> F[RRF Fusion + Temporal Filter & Badge + Reranker bge-v2-m3]
  F --> G[Qwen2.5-3B-Instruct / +QLoRA B5]
  G --> VER[Independent Verifier] --> OUT[FactCheckOutput JSON]
  OUT --> API[FastAPI /check + Trace JSONL] --> UI[Streamlit UI]
```

### 3.2. Architecture Decision Records (ADR)
Berdasarkan [001-stack-and-theme.md](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/docs/adr/001-stack-and-theme.md) (status `SETARA` sesuai `NLP_IR.pdf` §1.1):
1. **Base Generator Seragam (`Qwen/Qwen2.5-3B-Instruct` 4-bit NF4):** Open-weight kelas 3B, mendukung Bahasa Indonesia dan JSON schema, serta muat di GPU T4 Google Colab untuk inferensi B0–B6 dan training QLoRA (`r=16`).
2. **Dense Index & Embedder (`bpom_regulations` + `paraphrase-multilingual-MiniLM-L12-v2`):** 31.365 chunk sudah terindeks di Qdrant Cloud; verifikasi kecocokan vektor menghasilkan `cosine_sim = 0.999998`.
3. **Custom In-Memory BM25Okapi Lokal (`src/bpomcheck/bm25_index.py`):** Tokenisasi mempertahankan format nomor peraturan (`19/2026`, `32/2022`) dan angka desimal tanpa membebani kuota Qdrant Cloud.
4. **Korpus 300 Dokumen + Fokus 1 Tema:** Memenuhi syarat wajib ≥300 dokumen sekaligus memfokuskan kurasi temporal pada 57 dokumen tema fokus.

### 3.3. Model, Prompt & Index Registry
- **Prompt Registry (`prompts/` + `src/bpomcheck/prompts.py`):**
  - `b0_v1.yaml` (`sha256: 64729a8a38cadc8b`), `b1_v1.yaml` (`5d83f03faab280ac`), `rag_v1.yaml` (`72a73450c05e2cfc`), `planner_v1.yaml` (`8174c1a8ccb988a2`), `verifier_v1.yaml` (`8b23b57b66d9b3f9`), `agent_b6_v1.yaml` (`5a6b500034b12a2d`).
- **Index Registry:** Qdrant `bpom_regulations` (31.365 dense vectors, 384-dim Cosine) + 3 index BM25 lokal (`bm25_fixed.pkl`, `bm25_heading.pkl`, `bm25_hierarchical.pkl`).

---

## 4. Hasil Eksperimen Utama: B0 – B6

> **Catatan:** Tabel di bawah ini menampilkan hasil **`dev.jsonl` (25 klaim)** untuk **B0–B3** (Anggota 1). Kolom **B4–B6** dan tabel **Final Locked Test (`test.jsonl`, 60 klaim)** serta **4.3 Repeatability (3 run)** akan dilengkapi setelah eksperimen Anggota 2 & 3 selesai.

### 4.1 & 4.2. Tabel Komparasi B0 – B3 (`dev`, 25 Klaim) & Metrik Temporal

| Config | Accuracy | Macro-F1 | Temporal Acc | False-Confident | False-Refusal | Citation Prec | Evidence Recall | JSON Valid | p50 / p95 (ms) | Mean Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **B0** (Direct LLM) | 0.3200 | 0.2051 | 0.2857 | 1.0000 | 0.1111 | 0.0000 | 0.0000 | 0.88 | 22.156 / 31.714 | 577,4 |
| **B1** (Structured Prompt) | 0.2800 | 0.1458 | 0.1429 | **0.0000** | 1.0000 | 0.0000 | 0.0000 | **1.00** | 18.176 / 25.258 | 1.533,6 |
| **B2** (Naive Dense RAG) | **0.4800** | **0.4779** | 0.4286 | 0.4286 | 0.3333 | **0.2222** | 0.2778 | 0.68 | 40.979 / 48.666 | 2.686,4 |
| **B3** (Hybrid + Temporal) | 0.4400 | 0.3996 | **0.5714** | 0.7143 | 0.2222 | 0.2018 | **0.3333** | 0.48 | 40.657 / 50.525 | 2.913,0 |
| **B4** (Self-Corrective) | `[MENUNGGU ANGGOTA 2]` | | | | | | | | | |
| **B5** (B4 + QLoRA) | `[MENUNGGU ANGGOTA 3]` | | | | | | | | | |
| **B6** (Guarded Agent) | `[MENUNGGU ANGGOTA 3]` | | | | | | | | | |

### 4.3. Repeatability & Variance
`[MENUNGGU LOCKED TEST — 3 run independen pada subset test.jsonl]`

---

## 5. Hasil Eksperimen Ablation: A1 – A7 (`dev`)

### 5.1. A1: Strategi Chunking (18 Query Qrels)
| Strategi | Chunks | Index Size | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | Mean Latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| `fixed` | 29.234 | 40,87 MB | 0.5278 | 0.5278 | 0.4708 | 0.4722 | 85,86 ms |
| **`heading`** | **28.588** | **39,03 MB** | **0.5278** | **0.5556** | **0.5114** | **0.5190** | **82,56 ms** |
| `hierarchical` | 56.786 | 93,61 MB | 0.5278 | 0.5278 | 0.4819 | 0.4861 | 189,45 ms |

**Kesimpulan A1:** Chunking `heading`-aware (batas `BAB`/`Pasal`) unggul di seluruh metrik sekaligus paling ringkas dan cepat (`82,56 ms`).

### 5.2. A2: Metode Retrieval (18 Query Qrels)
| Mode | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | Mean Latency |
|---|---:|---:|---:|---:|---:|
| `dense` (Qdrant MiniLM) | 0.2778 | 0.3056 | 0.2686 | 0.2579 | 123,43 ms |
| **`bm25` (Lokal)** | **0.5278** | **0.5278** | **0.4708** | **0.4722** | **82,25 ms** |
| `hybrid` (RRF 50:50) | 0.4722 | 0.5278 | 0.4376 | 0.4292 | 162,72 ms |
| `hybrid_rerank` (+ `bge-reranker-v2-m3`) | 0.4722 | 0.5278 | 0.4630 | 0.4514 | 925,22 ms |

**Kesimpulan A2:** `dense` MiniLM tertinggal karena sering tertukar nomor peraturan; `bm25` unggul di `dev`, dan penambahan `bge-reranker-v2-m3` berhasil mengangkat kembali `nDCG@10` (`0.4376 -> 0.4630`) dan `MRR@10` (`0.4292 -> 0.4514`) dibanding `hybrid` tanpa reranker.

### 5.3 – 5.7. Ablation A3 – A7
- **5.3 (A3: Verifier & Bounded Repair):** `[MENUNGGU ANGGOTA 2]`
- **5.4 (A4: PEFT / LoRA-QLoRA):** `[MENUNGGU ANGGOTA 3]`
- **5.5 (A5: Agentic Tool Calling):** `[MENUNGGU ANGGOTA 3]`
- **5.6 (A6: Retrieval Policy):** `[MENUNGGU ANGGOTA 2]`
- **5.7 (A7: Token/Context Budget):** `[MENUNGGU ANGGOTA 2]`

---

## 6. Analisis Error, Audit Halusinasi, Keamanan & Etika

### 6.1. Taksonomi & Analisis Error (Temuan B0–B3 pada `dev`)
1. **Temporal / Source Filtering (`B2` gagal, `B3` benar — `Q032`):** Pada `as_of=2025-04-23`, `B2` salah memvonis `REFUTED` akibat menarik dokumen pencabut tahun 2026 (*future leakage*), sedangkan `B3` menyaring dokumen `BELUM_BERLAKU` melalui `TemporalRegistry` dan menjawab benar `SUPPORTED` (`temporal_accuracy` naik `0.4286 -> 0.5714`).
2. **Prompt / Generation Format Error (`Q010`, `Q028` pada `B3`):** Panjang konteks rata-rata `B3` (`2.913` token) menyebabkan model 3B lebih sering menghasilkan JSON terpotong/tidak valid (`json_valid_rate` turun menjadi `0.48`), memotivasi perlunya Verifier+Repair (`B4`) dan QLoRA (`B5`).
3. **Reasoning / Over-Confidence pada NEI (`Q006`):** `B2` dan `B3` memvonis `REFUTED` pada klaim sertifikasi halal oleh Kepala BPOM, alih-alih `NOT_ENOUGH_EVIDENCE`, karena keliru menganggap penyebutan lembaga lain sebagai bantahan langsung.
4. **Retrieval Limitation (`dense` A2):** `Recall@10 = 0.3056` menunjukkan pencarian vektor padat saja belum mampu membedakan nomor peraturan yang mirip.

### 6.2 & 6.3. Hallucination Audit & Red-Teaming Evaluation
`[MENUNGGU HASIL B4–B6 & 20 KASUS RED-TEAM DARI ANGGOTA 3]`

### 6.4. Privasi, Fairness & Etika
- Seluruh dokumen berasal dari portal publik resmi JDIH BPOM (UU No. 28/2014 Ps. 43a) tanpa data pribadi/PII.
- Seluruh model dijalankan dengan bobot terbuka (*open-weight* `Qwen2.5-3B-Instruct`), sehingga tidak ada data yang dikirim ke penyedia LLM eksternal komersial.
- Pemisahan ketat `train/dev/test` dijaga lewat SHA-256 (`split_manifest.json`) dan *zero leakage* pada *few-shot* maupun pelatihan.

---

## 7. Implementasi Sistem, Demo & Kontribusi

### 7.1. Dokumentasi API, UI & Observability
- **FastAPI (`api/main.py`):** Menyediakan endpoint `GET /health` dan `POST /check` (input JSON `{claim, as_of, mode, top_k}`), dilengkapi *graceful fallback* ke BM25 lokal + heuristik temporal deterministik saat GPU/Qdrant tidak tersedia, serta pencatatan trace lengkap ke `data/logs/serving_traces.jsonl`.
- **Streamlit UI (`ui/app.py`):** Antarmuka interaktif untuk menguji klaim dan tanggal `as_of`, memilih mode retrieval, melihat badge status temporal, kutipan pasal, dan rincian latensi trace.
- `[MENUNGGU SCREENSHOT LIVE DEMO SAAT FINALISASI]`

### 7.2. Panduan Reproducibility
1. **Lokal:** `conda activate bpom && pip install -r requirements.txt`, lalu `python scripts/step3_manifests_and_bm25/build_bm25.py --strategies fixed heading hierarchical`.
2. **Google Colab (GPU T4):** Jalankan `notebooks/part1_sasi_b0_to_b3_and_a1_a2.ipynb` (menggunakan `QDRANT_URL` & `QDRANT_API_KEY` dari Colab Secrets, hasil otomatis tersimpan ke Google Drive).
3. **Demo API & UI:** Jalankan `uvicorn api.main:app --port 8000` dan `streamlit run ui/app.py`.

### 7.3. Matriks Kontribusi Individu
| Nama & NIM | Peran & Kontribusi Teknis |
|---|---|
| **Sasi Kirana Hardianti (L0223043)** *(Anggota 1)* | Audit data & tabel temporal (`validity.csv`, `corpus_manifest_v1.json`), modul `chunking.py`, `bm25_index.py`, `temporal.py`, `retrieval.py`, `prompts/`, `metrics.py`, `llm.py`, implementasi & eksperimen **B0–B3** dan **A1–A2** (`dev`), **FastAPI + Streamlit UI**, Annotator 1 (105 klaim). |
| **Piero Muharoja Anantra (L0223035)** *(Anggota 2 / 3 — sesuaikan)* | `[ISI SESUAI PERAN: Pengumpulan/Qdrant + B4 + A3/A6/A7 atau B5–B6 + Red-Team + Annotator 2 / Adjudicator]` |
| **Salma Fatila Ghaisani (L0223040)** *(Anggota 2 / 3 — sesuaikan)* | `[ISI SESUAI PERAN: Upload Qdrant `bpom_regulations` + B4 + A3/A6/A7 atau B5–B6 + Red-Team + Annotator 2 / Adjudicator]` |
