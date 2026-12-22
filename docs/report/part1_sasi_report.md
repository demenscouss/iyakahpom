# Laporan Bagian Individu — Anggota 1 (Sasi): Fondasi Sistem, Benchmark, Ablation A1–A2, dan B0–B3 (`dev`)

**Proyek:** BPOMCheck — *Temporal Fact-Checking* Regulasi Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik  
**Basis Evaluasi:** `benchmark/dev.jsonl` (25 klaim, 18 klaim *answerable* dengan qrels halaman)  
**Model Dasar Seragam (B0–B3):** `Qwen/Qwen2.5-3B-Instruct` (4-bit NF4, `temperature=0.0`, `seed=42`)

---

## 1. Ringkasan Kontribusi & Artefak yang Dihasilkan
1. **Audit Korpus, Relasi Temporal, & Kunci Data (`Stage 1 -> 2`):**
   - Mengunci 300 dokumen JDIH BPOM di [corpus_manifest_v1.json](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/corpus_manifest_v1.json) (`aggregate SHA-256: 129ca1d26b86ca4a...`), lengkap dengan catatan hak penggunaan berdasarkan UU No. 28 Tahun 2014 Pasal 43 huruf a dan [001-stack-and-theme.md](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/docs/adr/001-stack-and-theme.md).
   - Membangun [validity.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/validity.csv) dan [focus_theme_docs.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/focus_theme_docs.csv) (57 dokumen tema fokus, 29 dokumen dengan rantai pencabutan/perubahan aktif), serta mendeteksi dan memperbaiki **18 anomali tanggal portal JDIH** (mis. pertukaran format `MM/DD` pada `tanggal_diundangkan < tanggal_disahkan`) dan menautkan **98 relasi pencabutan timbal-balik**.
2. **Konstruksi Benchmark & Human Review (`Stage 2`):**
   - Mengoordinasikan anotasi *blind* 105 klaim oleh 2 annotator ([annotator_1_sasi.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/annotation/annotator_1_sasi.csv), [annotator_2_teman.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/annotation/annotator_2_teman.csv)) dengan *raw agreement* **54,29%** (57/105) dan **Cohen's κ = 0.3026**, diikuti adjudikasi 48 konflik oleh Anggota 3 ([disagreement_log.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/annotation/disagreement_log.csv)).
   - Mengunci split berstrata di [split_manifest.json](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/split_manifest.json): `train` (20), `dev` (25), `test` (60), dan qrels level halaman ([qrels_pages.tsv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/qrels/qrels_pages.tsv)) tanpa fabrikasi qrels untuk kelas `NOT_ENOUGH_EVIDENCE`.
3. **Infrastruktur Bersama & Implementasi B0–B3 + A1–A2:**
   - [chunking.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/chunking.py), [bm25_index.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/bm25_index.py), [temporal.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/temporal.py), [retrieval.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/retrieval.py), [prompts.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/prompts.py), [metrics.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/metrics.py), [llm.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/llm.py), [baselines.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/baselines.py).
   - Serving API & Demo UI: [main.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/api/main.py) & [app.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/ui/app.py).

---

## 2. Hasil Ablation A1 — Strategi Chunking (`dev`, 18 Query Qrels)
Satu variabel utama diubah: strategi pemotongan teks (`fixed` vs `heading` vs `hierarchical`) pada index BM25 lokal yang identik.

| Strategi Chunking | Jumlah Chunks | Ukuran Index | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | Mean Latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| `fixed` (window karakter) | 29.234 | 40,87 MB | 0.5278 | 0.5278 | 0.4708 | 0.4722 | 85,86 ms |
| **`heading` (per BAB/Pasal)** | **28.588** | **39,03 MB** | **0.5278** | **0.5556** | **0.5114** | **0.5190** | **82,56 ms** |
| `hierarchical` (Pasal + Ayat) | 56.786 | 93,61 MB | 0.5278 | 0.5278 | 0.4819 | 0.4861 | 189,45 ms |

**Analisis A1:**
- Pemotongan **`heading`-aware** (mengikuti batas `BAB` / `Pasal` / `LAMPIRAN`) mengungguli `fixed` maupun `hierarchical` pada seluruh metrik ranking (`Recall@10 = 0.5556`, `nDCG@10 = 0.5114`, `MRR@10 = 0.5190`) dengan ukuran index paling ringkas (`39,03 MB`) dan latensi tercepat (`82,56 ms`).
- Strategi `hierarchical` menggandakan jumlah chunk hingga hampir 2× lipat (`56.786`) dan lebih dari 2× lipat latensi (`189,45 ms`) tanpa meningkatkan `Recall@10`, karena pengulangan header Pasal pada tiap child ayat memecah konsentrasi skor kata kunci.

---

## 3. Hasil Ablation A2 — Metode Retrieval (`dev`, 18 Query Qrels)
Satu variabel utama diubah: mode retrieval pada qrels halaman yang identik (`fixed` baseline Qdrant & BM25).

| Mode Retrieval | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | Mean Latency |
|---|---:|---:|---:|---:|---:|
| `dense` (Qdrant MiniLM 384-dim) | 0.2778 | 0.3056 | 0.2686 | 0.2579 | 123,43 ms |
| **`bm25` (In-memory Lokal)** | **0.5278** | **0.5278** | **0.4708** | **0.4722** | **82,25 ms** |
| `hybrid` (RRF k=60, 50:50) | 0.4722 | 0.5278 | 0.4376 | 0.4292 | 162,72 ms |
| `hybrid_rerank` (+ `bge-reranker-v2-m3`) | 0.4722 | 0.5278 | 0.4630 | 0.4514 | 925,22 ms |

**Analisis A2:**
- `dense` (`paraphrase-multilingual-MiniLM-L12-v2`) tertinggal jauh (`Recall@10 = 0.3056`) karena embedding 384-dim sering menyamakan nomor peraturan yang mirip secara topikal (misal PerBPOM `19/2026` vs `15/2024`).
- `bm25` unggul di `dev` (`nDCG@10 = 0.4708`) karena mampu mencocokkan nomor peraturan dan istilah hukum eksak.
- Penggabungan RRF tanpa bobot (`hybrid`) sedikit menurunkan peringkat atas (`nDCG@10 = 0.4376`) karena kandidat `dense` yang meleset ikut masuk; penambahan **Cross-Encoder Reranker (`hybrid_rerank`)** berhasil memulihkan `nDCG@10` menjadi `0.4630` dan `MRR@10` menjadi `0.4514`, dengan konsekuensi kenaikan latensi ke `925,22 ms`. *(Catatan arsitektural: latensi `dense` mencakup network RTT ke Qdrant Cloud, sedangkan `bm25` berjalan in-memory lokal).*

---

## 4. Perbandingan Konfigurasi B0–B3 pada `dev` (25 Klaim)
Semua konfigurasi memakai base generator identik (`Qwen/Qwen2.5-3B-Instruct`, 4-bit) dan dievaluasi oleh [metrics.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/metrics.py).

| Config | Accuracy | Macro-F1 | Temporal Acc | False-Confident Rate | False-Refusal Rate | Citation Prec | Evidence Recall | JSON Valid | p50 / p95 (ms) | Mean Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **B0** (Direct LLM) | 0.3200 | 0.2051 | 0.2857 | 1.0000 | 0.1111 | 0.0000 | 0.0000 | 0.88 | 22.156 / 31.714 | 577,4 |
| **B1** (Structured Prompt) | 0.2800 | 0.1458 | 0.1429 | **0.0000** | 1.0000 | 0.0000 | 0.0000 | **1.00** | 18.176 / 25.258 | 1.533,6 |
| **B2** (Naive Dense RAG) | **0.4800** | **0.4779** | 0.4286 | 0.4286 | 0.3333 | **0.2222** | 0.2778 | 0.68 | 40.979 / 48.666 | 2.686,4 |
| **B3** (Hybrid + Temporal) | 0.4400 | 0.3996 | **0.5714** | 0.7143 | 0.2222 | 0.2018 | **0.3333** | 0.48 | 40.657 / 50.525 | 2.913,0 |

**Per-Class F1 (`SUPPORTED` / `REFUTED` / `NOT_ENOUGH_EVIDENCE`):**
- **B0:** `0.6154` / `0.0000` / `0.0000` *(selalu menebak `SUPPORTED` pada 16 dari 25 klaim; 100% gagal abstain pada NEI)*.
- **B1:** `0.0000` / `0.0000` / `0.4375` *(25/25 klaim dijawab `NOT_ENOUGH_EVIDENCE` sesuai kebijakan abstain ketat)*.
- **B2:** `0.5882` / `0.3750` / `0.4706`.
- **B3:** `0.5833` / `0.3077` / `0.3077`.

*(Catatan: `unsupported_claim_rate` tercatat `0.0` pada B0–B3 karena parser & konteks terikat oleh `evidence_id` konteks yang tersedia atau jatuh ke abstain saat JSON rusak).*

---

## 5. Error Analysis Terkategori (Membuktikan Sumber Error)
Berdasarkan inspeksi `runs/b2_dev/outputs.jsonl` dan `runs/b3_dev/outputs.jsonl` terhadap `benchmark/dev.jsonl`:

1. **Temporal / Source Filtering Success (`B2` gagal, `B3` benar):**
   - *Contoh `Q032` (`temporal_conflict`, `as_of=2025-04-23`, gold=`SUPPORTED`):* Klaim menyatakan PerBPOM No. 25 Tahun 2023 berlaku aktif pada April 2025. `B2` menjawab `REFUTED` karena mengambil dokumen pencabut tahun 2026 (*future leakage*), sedangkan `B3` menyingkirkan dokumen yang `BELUM_BERLAKU` pada `2025-04-23` melalui `TemporalRegistry` dan menjawab **benar `SUPPORTED`**.
2. **Prompt / Generation Length & Format Error (`B3 json_valid_rate = 0.48`):**
   - *Contoh `Q010` (`temporal_conflict`) & `Q028` (`unanswerable_nei`):* Pada `B3`, masukan konteks rata-rata mencapai `2.913` token ditambah badge temporal, sehingga model 3B lebih sering menghasilkan JSON terpotong atau tidak valid (`_json_valid=False`, rationale: `"Output model tidak berbentuk JSON valid."`). Hal ini menjadi bukti empiris perlunya **Independent Verifier + Repair (B4)** dan **QLoRA SFT (B5)**.
3. **Reasoning / Over-Confidence pada NEI (`B2 & B3`):**
   - *Contoh `Q006` (`unanswerable_nei`, gold=`NOT_ENOUGH_EVIDENCE`):* Klaim mengenai kewenangan penerbitan sertifikat halal oleh Kepala BPOM dijawab `REFUTED` oleh `B2` dan `B3`, karena model menarik kesimpulan dari teks peraturan lain yang menyinggung lembaga halal alih-alih melakukan *abstain* ketika bukti spesifik tidak tersedia.
4. **Retrieval Limitation pada `dense` (`A2`):**
   - Model `MiniLM` 384-dim menghasilkan `Recall@10 = 0.3056`, membuktikan bahwa pencarian vektor padat saja tidak memadai untuk korpus hukum bernomor peraturan mirip.

---

## 6. Status Pengukuran & Kelanjutan Tim
- **Selesai (Bagian Anggota 1 pada `dev`):** A1, A2, B0–B3, beserta implementasi FastAPI (`/check`) & Streamlit UI.
- **Belum Dijalankan (Bagian Anggota 2, Anggota 3, & Tahap Final):**
  - B4 + A3, A6, A7 (Anggota 2)
  - B5 (QLoRA) + B6 (Guarded Agent) + A4, A5 + 20 kasus Red-Team (Anggota 3)
  - Evaluasi final pada **`benchmark/test.jsonl` (60 klaim)** beserta **3 run independen** (*repeatability*) pada subset `test`.
