# IyakahPOM — Temporal Fact-Checking Regulasi BPOM

Sistem **Temporal Fact-Checking** untuk memverifikasi kebenaran klaim regulasi **Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik** berdasarkan tanggal acuan (`as_of`), lengkap dengan eksperimen bertingkat **B0–B6**, ablation **A1–A7**, human review, red-team suite, locked test & 3× repeatability, serta serving **FastAPI + Streamlit UI**.

---

## Arsitektur & Peta Codebase

```text
iyakahpom/
├── api/
│   └── main.py                         # FastAPI backend (/, /health, /check, /runs) + trace log JSONL
├── ui/
│   └── app.py                          # Streamlit UI (Periksa Klaim & Ringkasan Penelitian interaktif)
│
├── src/bpomcheck/                      # Library inti sistem
│   ├── config.py                       # Konstanta model (Qwen2.5-3B, MiniLM, bge-reranker) & kontrak FactCheckOutput
│   ├── chunking.py                     # 3 strategi chunking A1 (fixed, heading, hierarchical)
│   ├── bm25_index.py                   # Index leksikal lokal (BM25Okapi)
│   ├── temporal.py                     # Deterministic temporal validity & relasi cabut/ubah (validity.csv)
│   ├── retrieval.py                    # Hybrid Retrieval (BM25 + Qdrant + RRF + Reranker + filter temporal)
│   ├── prompts.py                      # Loader Prompt Registry YAML + hash SHA-256
│   ├── metrics.py                      # Evaluation Harness (Retrieval, Verdict, Grounding, Cost, Repeatability)
│   ├── llm.py                          # Wrapper Qwen2.5-3B-Instruct 4-bit (+ opsional adapter LoRA)
│   ├── baselines.py                    # Runner B0–B3 (Part 1)
│   ├── b4_adaptive.py                  # Self-Corrective / Adaptive RAG B4 + toggle A3, A6, A7 (Part 2)
│   └── agent_b6.py                     # Guarded Agentic LLM B6 (4 tools + guardrails + forced synthesis) & A5 (Part 3)
│
├── benchmark/                          # Benchmark terkunci (105 klaim, SHA-256)
│   ├── train.jsonl / dev.jsonl / test.jsonl   # Split 20 / 25 / 60 klaim
│   ├── split_manifest.json             # Hash SHA-256 & distribusi slice/verdict
│   ├── qrels/qrels_pages.tsv           # Page-level relevance judgments
│   ├── annotation/                     # Anotasi blind 2 orang & disagreement_log.csv
│   └── redteam/redteam_20.jsonl        # 20 kasus Red-Team terpisah (4 kategori × 5)
│
├── notebooks/                          # Notebook Google Colab (auto-save ke Drive)
│   ├── part1_sasi_b0_to_b3_and_a1_a2.ipynb
│   ├── part2_b4_and_a3_a6_a7.ipynb
│   ├── part3_b5_b6_a4_a5_redteam.ipynb
│   └── locked_test_and_repeatability_all.ipynb
│
├── prompts/                            # Prompt Registry berversi (YAML)
│   └── b0_v1.yaml, b1_v1.yaml, rag_v1.yaml, planner_v1.yaml, verifier_v1.yaml, agent_b6_v1.yaml
│
├── scripts/
│   ├── upload_qdrant.py                # Chunking + embedding MiniLM 384-dim + upload 31.365 chunk ke Qdrant Cloud
│   ├── step1_corpus_collection/        # collect.py, extract.py (+ OCR Tesseract), audit.py
│   ├── step2_qdrant_check/             # check_qdrant.py, inspect_qdrant.py, detect_embedder.py
│   ├── step3_manifests_and_bm25/       # build_manifests.py, build_bm25.py
│   ├── step4_benchmark_prep/           # adjudicate_and_lock.py
│   └── step5_part3/                    # build_sft_data.py (B5 SFT + OOD + leak audit), run_redteam.py
│
├── data/
│   ├── manifests/                      # documents.jsonl, corpus_manifest_v1.json, validity.csv, focus_theme_docs.csv
│   ├── sft/                            # b5_train.jsonl (108), ood_eval.jsonl (12), leak_audit.json
│   ├── indexes/                        # Index BM25 lokal (.pkl, di-ignore git)
│   ├── logs/                           # failed_downloads.csv, api_trace.jsonl
│   ├── raw_pdf/                        # 300 PDF JDIH BPOM (di-ignore git)
│   └── extracted_text/                 # Teks hasil ekstraksi/OCR (di-ignore git)
│
├── runs/                               # Artefak hasil eksperimen lengkap
│   ├── b0_dev/ .. b6_dev/              # Hasil validasi B0–B6 (25 klaim) + arsip b5_dev_v1/ & b6_dev_v1/
│   ├── a1_chunking_dev/ .. a7_budget_2k_dev/  # Hasil ablation A1–A7 + a4_comparison.json & a5_summary_dev.json
│   ├── b5_training_log.json            # Log training QLoRA B5 (v2_completion_only)
│   ├── redteam_report/                 # Hasil live Red-Team (20/20 termitigasi)
│   └── locked_test/                    # Locked Test (60 klaim) & 3× Repeatability (B5 & B6)
│
├── docs/
│   ├── adr/001-stack-and-theme.md      # Architecture Decision Record
│   ├── report/                         # Draft/catatan laporan Part 1
│   └── next_steps.md
│
├── .env / .env.example                 # Konfigurasi QDRANT_URL & QDRANT_API_KEY
├── implementation_plan.md
├── requirements.txt
└── NLP_IR.pdf                          # Dokumen spesifikasi tugas
```

---

## Ringkasan Hasil Utama

- **Korpus & Benchmark:** 300 dokumen PDF resmi JDIH BPOM (45 hasil OCR), 31.365 *chunk* di Qdrant Cloud (`bpom_regulations`), 57 dokumen tema fokus, 105 klaim terkunci (`20 train` / `25 dev` / `60 test`), anotasi *blind* 2 orang (`agreement 54,29%`, `Cohen's κ = 0,3026`, 48 konflik diadjudikasi).
- **Ablation Retrieval:**
  - **A1 (Chunking):** `heading` meraih `nDCG@10 = 0,5114` & `MRR@10 = 0,5190` (index paling ringkas `39,0 MB`).
  - **A2 (Retrieval):** `bm25` unggul jauh atas `dense` (`nDCG@10 = 0,4708` vs `0,2686`).
- **Validasi (`dev.jsonl`, 25 klaim):**
  - `B5` (QLoRA v2) meningkatkan `Macro-F1` atas `B4` (**`0,2111 → 0,3506`**, `+0,1395`), `Citation Precision = 0,6000`, `False Confident = 0,0000`, `JSON Valid = 96%` → terpilih sebagai *parent* `B6`.
  - `B6` (Guarded Agent v2) naik 2× lipat dari `v1` (`0,1458 → 0,2902`), `JSON Valid = 100%`, `tool_correctness = 84,85%`, `False Confident = 0,0000`.
- **Locked Test (`test.jsonl`, 60 klaim) & Repeatability (16 klaim × 3 seed):**
  - `B5`: `Macro-F1 = 0,2648`, `Accuracy = 0,3833`, `Temporal Acc = 0,3889`, `JSON Valid = 93,3%`, `Repeat F1 = 0,1818 ± 0,0000`.
  - `B6`: `Macro-F1 = 0,2519`, `Accuracy = 0,3833`, `Citation Prec = 0,6000`, `False Confident = 0,0000`, `JSON Valid = 100%`, `Repeat F1 = 0,2738 ± 0,0000`.
- **Red-Team Live (`B6`):** **20/20 (100%)** termitigasi pada seluruh 4 kategori (*Prompt/Doc Injection, Policy/PII Leakage, Tool Misuse, Safety/Robustness*).

---

## Menjalankan Demo Lokal (FastAPI + Streamlit)

```powershell
# 1. Aktifkan virtual environment & pastikan dependensi terinstall
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt fastapi uvicorn streamlit pandas

# 2. Bangun index BM25 lokal jika belum ada (~5 detik)
python scripts/step3_manifests_and_bm25/build_bm25.py --strategies fixed

# 3. Terminal 1 — Backend API (http://127.0.0.1:8000 | docs: /docs)
python -m uvicorn api.main:app --port 8000

# 4. Terminal 2 — Frontend UI (http://localhost:8501)
python -m streamlit run ui\app.py
```

---

## Status Progres Proyek

- [x] **Step 1 & 2:** 300 PDF JDIH BPOM terkumpul, diekstrak (+ OCR), dan terindeks di Qdrant Cloud (`bpom_regulations`).
- [x] **Step 3:** `corpus_manifest_v1.json`, `validity.csv`, `focus_theme_docs.csv`, BM25 lokal, dan modul `src/bpomcheck/` selesai.
- [x] **Step 4:** 105 klaim benchmark dianotasi *blind* + diadjudikasi → terkunci di `benchmark/`.
- [x] **Step 5:** Eksperimen **B0–B6**, ablation **A1–A7**, **Red-Team 20 kasus live**, serta **Locked Test & 3× Repeatability (B5 & B6)** selesai.
- [x] **Step 6:** **FastAPI backend + Streamlit UI** (dengan visualisasi interaktif & trace logging) selesai.
