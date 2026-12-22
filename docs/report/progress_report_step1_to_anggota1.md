# Laporan Progres Proyek Akhir NLP & IR — BPOMCheck (Tahap 1 s.d. Bagian Anggota 1)

**Judul Proyek:** BPOMCheck — *Temporal Fact-Checking* Regulasi BPOM  
**Use Case (`NLP_IR.pdf`):** C. *Temporal Fact-Checking*  
**Tema Fokus Evaluasi:** Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik  
**Tanggal Laporan:** 17 Desember 2026  

---

## Ringkasan Eksekutif

Hingga 17 Desember 2026, seluruh fondasi sistem **BPOMCheck** dari pengumpulan 300 dokumen hukum BPOM, verifikasi Qdrant Cloud, pembangunan tabel validitas temporal, penguncian benchmark 105 klaim (lengkap dengan *blind annotation* 2 orang dan adjudikasi), infrastruktur bersama (`prompts/`, `metrics.py`, `llm.py`, FastAPI + Streamlit), hingga eksperimen **Anggota 1 (Ablation A1–A2 dan B0–B3 pada split `dev`)** telah **selesai dijalankan dan diverifikasi**.

```mermaid
flowchart LR
  S1["Step 1: 300 PDF BPOM ✅"] --> S2["Step 2: Qdrant 31.365 chunks ✅"]
  S2 --> S3["Step 3: Manifest + Validity + 3 BM25 ✅"]
  S3 --> S4["Step 4: 105 Klaim + 2 Annotator + Lock ✅"]
  S4 --> S5A["Step 5A: Anggota 1 (A1, A2, B0-B3, API/UI) ✅"]
  S5A --> S5BC["Step 5B/C: Anggota 2 (B4) & Anggota 3 (B5-B6, Red-Team) ⏳"]
  S5BC --> S6["Step 6: Locked Test (60 soal, 3x seed) & Demo 🎯"]
```

---

## Tahap 1 — Pengumpulan Korpus & Ekstraksi PDF (`step1_corpus_collection`)

- **Sumber Data:** Portal resmi JDIH BPOM (`https://jdih.pom.go.id`), dikumpulkan menggunakan [collect.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/scripts/step1_corpus_collection/collect.py) dengan mematuhi `robots.txt` dan *rate limit* (`delay = 2s`).
- **Hasil Pengumpulan ([collection_summary.json](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/collection_summary.json)):**
  - Target minimum `NLP_IR.pdf`: 300 dokumen → **Tercapai 300 PDF terverifikasi** (`success: true`, 66 percobaan gagal tercatat transparan di [failed_downloads.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/logs/failed_downloads.csv)).
  - Seluruh teks per halaman diekstrak ke [documents.jsonl](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/documents.jsonl) (300 dokumen, ~33 MB) dan diaudit kelengkapannya di [source_register.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/source_register.csv).

---

## Tahap 2 — Verifikasi Qdrant Cloud & Deteksi Embedder (`step2_qdrant_check`)

- Melalui [inspect_qdrant.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/scripts/step2_qdrant_check/inspect_qdrant.py), koleksi Qdrant Cloud `bpom_regulations` terkonfirmasi berisi **31.365 chunk** bervektor **384 dimensi (Cosine)** dengan payload lengkap (`document_id`, `evidence_id` berformat `BPOM_<hash>#p<page>`, `page`, `chunk_index`, `text`, `jenis`, `nomor`, `tahun`, `status_portal`, `sha256`).
- Melalui [detect_embedder.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/scripts/step2_qdrant_check/detect_embedder.py), model embedding pengunggah teridentifikasi pasti sebagai **`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (plain text)** dengan skor kemiripan **`cosine_sim = 0.999998`**.

---

## Tahap 3 — Audit Data, Kunci Korpus, Tabel Temporal & BM25 (`step3_manifests_and_bm25`)

1. **Kunci Korpus & Lisensi ([corpus_manifest_v1.json](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/corpus_manifest_v1.json)):**
   - 300 dokumen dikunci dengan *aggregate SHA-256* `129ca1d26b86ca4a...` serta catatan hak guna berdasarkan UU No. 28 Tahun 2014 Pasal 43 huruf a.
   - Keputusan arsitektur & substitusi *open-weight* (`Qwen/Qwen2.5-3B-Instruct`, BM25 lokal, strategi korpus 300 dokumen + fokus 1 tema) didokumentasikan pada [001-stack-and-theme.md](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/docs/adr/001-stack-and-theme.md).
2. **Audit Anomali Tanggal & Relasi Temporal ([validity.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/validity.csv)):**
   - Dipilih tema fokus **Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik** ([focus_theme_docs.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/data/manifests/focus_theme_docs.csv): **57 dokumen inti**, **29 di antaranya memiliki relasi pencabutan/perubahan aktif**), sementara 243 dokumen lain tetap di index sebagai *distractor* realistis agar syarat ≥300 dokumen terpenuhi.
   - Ditemukan dan diperbaiki **18 anomali tanggal portal JDIH** (mis. PerBPOM 18/2026 & 19/2026 yang tertulis `diundangkan: 11 Mar 2026` padahal `disahkan: 23 Okt 2026` akibat swap `MM/DD` → `2026-11-03`), serta ditautkan **98 relasi pencabutan timbal-balik**.
3. **Chunking & Index BM25 Lokal ([build_bm25.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/scripts/step3_manifests_and_bm25/build_bm25.py)):**
   - Dibangun 3 varian index BM25 lokal untuk Ablation A1 dan Hybrid RAG: `fixed` (29.234 chunks), `heading` (28.588 chunks), dan `hierarchical` (56.786 chunks).

---

## Tahap 4 — Benchmark 105 Klaim, Human Review & Penguncian Split (`step4_benchmark_prep`)

1. **Anotasi *Blind* oleh 2 Annotator:**
   - 105 klaim lintas 4 *slice* (`easy_single_pasal`: 30, `temporal_conflict`: 30, `unanswerable_nei`: 25, `multi_hop`: 20) dianotasi secara terpisah oleh Anggota 1 ([annotator_1_sasi.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/annotation/annotator_1_sasi.csv)) dan Anggota 2 ([annotator_2_teman.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/annotation/annotator_2_teman.csv)).
   - **Agreement awal:** **54,29%** (`57/105` sama), **Cohen's κ = 0.3026**.
2. **Adjudikasi & Kunci Split ([adjudicate_and_lock.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/scripts/step4_benchmark_prep/adjudicate_and_lock.py)):**
   - Seluruh **48 perbedaan label** diputuskan oleh Anggota 3 (Adjudicator) di [disagreement_log.csv](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/annotation/disagreement_log.csv).
   - Distribusi final 105 klaim: `SUPPORTED` (**40**), `NOT_ENOUGH_EVIDENCE` (**33**), `REFUTED` (**32**).
   - Dikunci di [split_manifest.json](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/benchmark/split_manifest.json):
     - `train.jsonl`: **20** klaim (`sha256: 7eae4008...`)
     - `dev.jsonl`: **25** klaim (`sha256: 80adaf3e...`)
     - `test.jsonl`: **60** klaim (`sha256: 965b90a3...`)
     - `qrels_pages.tsv`: qrels level halaman untuk klaim *answerable* (`sha256: 51129745...`).

---

## Tahap 5 — Infrastruktur Bersama & Hasil Eksperimen Anggota 1 (`dev`)

### A. Infrastruktur Bersama & Aplikasi Demo
- **Prompt Registry Berversi (`prompts/` + [prompts.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/prompts.py)):** 6 file YAML (`b0_v1`, `b1_v1`, `rag_v1`, `planner_v1`, `verifier_v1`, `agent_b6_v1`) tersegel SHA-256.
- **Evaluation Harness ([metrics.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/metrics.py)):** Menghitung `Recall@5/10`, `nDCG@10`, `MRR@10`, `Macro-F1`, `Temporal Accuracy`, `False-Confident/Refusal Rate`, `Citation Precision`, `Evidence Recall`, `Latency p50/p95`, dan `Repeatability Mean ± Std`.
- **LLM & Baselines ([llm.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/llm.py), [baselines.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/src/bpomcheck/baselines.py)):** Runner seragam `Qwen/Qwen2.5-3B-Instruct` 4-bit untuk B0–B3, dijalankan di Google Colab T4 ([part1_sasi_b0_to_b3_and_a1_a2.ipynb](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/notebooks/part1_sasi_b0_to_b3_and_a1_a2.ipynb)) dengan *auto-save* ke Google Drive.
- **Serving API & UI:** FastAPI `/check` dengan fallback lokal & logger JSONL ([main.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/api/main.py)) + antarmuka Streamlit ([app.py](file:///home/sasi/Documents/pribadi/kuliah/IR/projek/ui/app.py)).

### B. Hasil Ablation A1 — Strategi Chunking (`dev`, 18 Query Qrels)
| Strategi | Chunks | Index Size | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | Mean Latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| `fixed` | 29.234 | 40,87 MB | 0.5278 | 0.5278 | 0.4708 | 0.4722 | 85,86 ms |
| **`heading`** | **28.588** | **39,03 MB** | **0.5278** | **0.5556** | **0.5114** | **0.5190** | **82,56 ms** |
| `hierarchical` | 56.786 | 93,61 MB | 0.5278 | 0.5278 | 0.4819 | 0.4861 | 189,45 ms |

### C. Hasil Ablation A2 — Metode Retrieval (`dev`, 18 Query Qrels)
| Mode | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | Mean Latency |
|---|---:|---:|---:|---:|---:|
| `dense` (Qdrant MiniLM) | 0.2778 | 0.3056 | 0.2686 | 0.2579 | 123,43 ms |
| **`bm25` (Lokal)** | **0.5278** | **0.5278** | **0.4708** | **0.4722** | **82,25 ms** |
| `hybrid` (RRF 50:50) | 0.4722 | 0.5278 | 0.4376 | 0.4292 | 162,72 ms |
| `hybrid_rerank` (+ `bge-reranker-v2-m3`) | 0.4722 | 0.5278 | 0.4630 | 0.4514 | 925,22 ms |

### D. Hasil Perbandingan B0–B3 (`dev`, 25 Klaim)
| Config | Accuracy | Macro-F1 | Temporal Acc | False-Confident | False-Refusal | Citation Prec | Evidence Recall | JSON Valid | p50 / p95 (ms) | Mean Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **B0** | 0.3200 | 0.2051 | 0.2857 | 1.0000 | 0.1111 | 0.0000 | 0.0000 | 0.88 | 22.156 / 31.714 | 577,4 |
| **B1** | 0.2800 | 0.1458 | 0.1429 | **0.0000** | 1.0000 | 0.0000 | 0.0000 | **1.00** | 18.176 / 25.258 | 1.533,6 |
| **B2** | **0.4800** | **0.4779** | 0.4286 | 0.4286 | 0.3333 | **0.2222** | 0.2778 | 0.68 | 40.979 / 48.666 | 2.686,4 |
| **B3** | 0.4400 | 0.3996 | **0.5714** | 0.7143 | 0.2222 | 0.2018 | **0.3333** | 0.48 | 40.657 / 50.525 | 2.913,0 |

### E. Ringkasan Error Analysis (B0–B3)
- **Keberhasilan Filter Temporal (`Q032`):** Pada `as_of=2025-04-23`, `B2` salah menjawab `REFUTED` karena mengambil aturan pencabut tahun 2026 (*future leakage*), sedangkan `B3` menyingkirkan dokumen `BELUM_BERLAKU` dan menjawab **benar `SUPPORTED`** (`temporal_accuracy` naik `0.4286 -> 0.5714`).
- **Error Format JSON pada Konteks Panjang (`Q010`, `Q028`):** Rata-rata token `B3` (`2.913`) membuat model 3B lebih sering memotong output JSON (`json_valid_rate = 0.48`) → motivasi kuat untuk **Independent Verifier + Repair (B4)** dan **QLoRA (B5)**.
- **Over-Confidence pada NEI (`Q006`):** `B2` dan `B3` sama-sama menjawab `REFUTED` alih-alih `NOT_ENOUGH_EVIDENCE` saat menemukan teks terkait yang tidak membuktikan klaim secara langsung.

---

## Sisa Rencana Kerja Menuju Pengumpulan (18–20 Desember)

1. **Anggota 2:** Implementasi & run `dev` untuk **B4 (Self-Corrective RAG)** + Ablation **A3, A6, A7**.
2. **Anggota 3:** Implementasi & run `dev` untuk **B5 (QLoRA)** + **B6 (Guarded Agent)** + Ablation **A4, A5** + **20 Kasus Red-Team**.
3. **Final Locked Test (Tim):** Menjalankan B0–B6 pada `benchmark/test.jsonl` (60 klaim) + 3x repeatability run pada subset `test`.
4. **Demo & Finalisasi Laporan:** Pengambilan screenshot UI/API (`uvicorn` + `streamlit`), kompilasi laporan akhir, dan latihan demo.
