# BPOMCheck — Stage 1: Corpus JDIH BPOM

Target: **minimum 300 distinct source regulation documents**, valid PDF, metadata, hash, text extractable, with source and access audit. Not 300 chunks.

## Run locally (Python 3.11+ recommended)

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python scripts/collect.py --target 300 --visible
python scripts/extract.py
python scripts/audit.py
```

Collector resumes if re-run. It does **not** guarantee 300: if the website blocks automation, robots.txt is inaccessible, pagination is dynamic-only, a PDF is unavailable, or a PDF isn't actually a PDF, it stops or logs the issue. **Do not bypass restrictions.** Respect the website's terms. If robots.txt blocks crawling, do not run this collector; use an authorized official export or manual download.

The collector intentionally requests robots.txt before accessing any page; failures halt collection. Default delay 2 sec. DO NOT reduce aggressively. Browser structure may change; inspect `data/logs/listing_debug.html`, `data/logs/failed_downloads.csv` and change selectors if necessary. May need to update pagination if the site uses dynamic-only controls. No unverified API paths are embedded.

## Files and destinations

| File | Purpose |
|---|---|
| `scripts/collect.py` | Discover regulation pages, follow public PDF URLs, download 300 distinct PDF files |
| `data/raw_pdf/BPOM_<hash>.pdf` | Original binary files; never edit |
| `data/manifests/source_register.csv` | Provenance, regulation information, observed status, SHA-256, URL |
| `data/manifests/collection_summary.json` | Download completion and counts |
| `data/logs/failed_downloads.csv` | Failed attempts and reasons |
| `scripts/extract.py` | PDF-to-text retaining page boundaries |
| `data/extracted_text/*.txt` | Clean-ish extracted text, for manual inspection |
| `data/manifests/documents.jsonl` | Searchable page-level corpus for chunking |
| `data/manifests/extraction_audit.csv` | Review OCR failures and format errors |
| `scripts/audit.py` | Check extracted document count >=300 |

## Scientific constraints from NLP_IR.pdf

- Do not count supplementary PDF/attachments as extra primary documents unless they truly are independent works.
- Store **original source**, year, and temporal status; relation notes in this Stage 1 are auto-extracted heuristically and require manual verification.
- Website 'Berlaku' status is observed **today**; it does not mean the rule was effective at arbitrary historical dates. Record effective dates when building temporal benchmark.
- The current site offers >300 listing records but this is **not** proof of >300 downloadable, legally reusable and successfully extracted PDFs. The collector/audit must establish that.
- Separate **corpus** from **test gold labels**. A corpus may contain evidence passages; don't index benchmark answer keys or qrels. Dedup across splits and freeze test set.
- Source documents' legal reuse and automated access permissions are distinct; log both. This project does not claim unrestricted scraping rights.

## Required NEXT stages (not yet implemented)

1. Validate metadata and content; manual status/relations audit; decide which documents are relevant. Create locked source manifest with sha256 and version.
2. Build ≥100 claims: evidence qrels, supported/refuted/not-enough-evidence, `as_of`, claim decomposition, independent blinded annotation by 2 reviewers plus disagreement/adjudication notes.
3. Set up one **same base generator for B0–B5**; implement B0 plain, B1 prompt, B2 dense RAG, B3 hybrid BM25+dense+fusion+reranker+metadata filter, B4 adaptive/verification/abstain, B5 B4 + LoRA/QLoRA, B6 guarded agent comparing same parent B4 or B5.
4. Ablations A1 chunking, A2 retrievers, A3 verifier, A4 adapters, A5 tools, A6 adaptive retrieval, A7 token budgets. One principal variable at a time.
5. Evaluation: Recall@5/10, nDCG@10, MRR@10, macro-F1, citation precision/evidence recall, temporal accuracy, false confident verdict, hallucination/bias/privacy and failure categories; run 3 independent seeds per configuration on subset test; 20 red-team attacks in 4 groups of 5.
6. Add prompt registry, reproducible configs, FastAPI serving, Streamlit UI, fallback, logs, traces, latency/tokens, dev-only selection, final locked test.

## Recommended benchmark record

```json
{"query_id":"Q001","claim":"...","as_of":"2024-01-01","gold_verdict":"SUPPORTED","claim_parts":["..."],"evidence_ids":["BPOM_xxx#p2"],"annotator_a":"...","annotator_b":"...","adjudicated":true}
```

For `NOT_ENOUGH_EVIDENCE`, do not fabricate qrels; record no-answer ground truth. For real annotation keep individual blinded reviewer files separate.
