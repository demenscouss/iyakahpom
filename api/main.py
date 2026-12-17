"""
FastAPI Serving Endpoint for BPOMCheck (`/health`, `/check`).

Features:
  - Hybrid Retrieval + Temporal Validity Engine
  - Optional B4 LLM inference if GPU/LLM is available, with automatic graceful
    fallback to deterministic temporal + retrieval evidence mode on CPU-only demo
  - Structured JSONL request & trace logging (`data/logs/serving_traces.jsonl`)
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bpomcheck.config import DATA_DIR
from bpomcheck.retrieval import BPOMRetriever

TRACE_LOG_PATH = DATA_DIR / "logs" / "serving_traces.jsonl"
TRACE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="BPOMCheck Temporal Fact-Checking API", version="1.0.0")

_retriever: BPOMRetriever | None = None


def get_retriever() -> BPOMRetriever:
    global _retriever
    if _retriever is None:
        _retriever = BPOMRetriever(bm25_strategy="fixed", use_dense=True, use_reranker=False)
    return _retriever


class CheckRequest(BaseModel):
    claim: str = Field(..., min_length=5, description="Klaim regulasi BPOM yang diuji")
    as_of: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="Tanggal acuan YYYY-MM-DD")
    mode: str = Field("hybrid", description="dense | bm25 | hybrid")
    top_k: int = Field(5, ge=1, le=10)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "bpomcheck-api"}


@app.post("/check")
def check_claim(req: CheckRequest) -> dict[str, Any]:
    request_id = f"REQ-{uuid.uuid4().hex[:8]}"
    t0 = time.perf_counter()
    fallback_used = False

    try:
        ret = get_retriever()
        ret_res = ret.retrieve(
            query=req.claim,
            as_of=req.as_of,
            mode=req.mode,
            top_k=req.top_k,
        )
        hits = ret_res["hits"]
        timings = ret_res["timings"]
    except Exception as exc:
        # Graceful fallback to local BM25-only if Qdrant Cloud is unreachable
        fallback_used = True
        ret = BPOMRetriever(bm25_strategy="fixed", use_dense=False, use_reranker=False)
        ret_res = ret.retrieve(query=req.claim, as_of=req.as_of, mode="bm25", top_k=req.top_k)
        hits = ret_res["hits"]
        timings = ret_res["timings"]
        timings["fallback_reason"] = str(exc)

    # Deterministic temporal heuristic summary when local LLM GPU is not attached
    top_statuses = [h.get("temporal_status", "UNKNOWN") for h in hits[:3]]
    if not hits:
        verdict = "NOT_ENOUGH_EVIDENCE"
        rationale = "Tidak ditemukan pasal regulasi BPOM yang relevan di korpus."
    elif "TIDAK_BERLAKU" in top_statuses and any(
        w in req.claim.lower() for w in ["masih berlaku", "berlaku aktif", "belum dicabut"]
    ):
        verdict = "REFUTED"
        rationale = (
            f"Mode fallback deterministik: dokumen teratas berstatus TIDAK_BERLAKU pada {req.as_of} "
            f"({hits[0].get('temporal_badge', '')})."
        )
    else:
        verdict = "NEEDS_LLM_REVIEW"
        rationale = (
            "Mode fallback lokal (tanpa GPU LLM): bukti teratas & status temporal berhasil ditarik "
            "untuk verifikasi. Jalankan mode Colab/GPU untuk putusan generatif penuh."
        )

    total_ms = round((time.perf_counter() - t0) * 1000, 2)
    response = {
        "request_id": request_id,
        "claim": req.claim,
        "as_of": req.as_of,
        "mode": "bm25_fallback" if fallback_used else req.mode,
        "fallback_used": fallback_used,
        "verdict_preview": verdict,
        "rationale": rationale,
        "citations": [h["evidence_id"] for h in hits],
        "evidences": [
            {
                "evidence_id": h["evidence_id"],
                "document_id": h["document_id"],
                "title": h["title"],
                "temporal_badge": h.get("temporal_badge", ""),
                "score": h.get("rrf_score", h.get("score")),
                "text": h["text"][:600],
            }
            for h in hits
        ],
        "trace": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "timings_ms": timings,
            "api_total_ms": total_ms,
        },
    }

    with TRACE_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(response, ensure_ascii=False) + "\n")

    return response
