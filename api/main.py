"""
BPOMCheck FastAPI Serving Backend.

Endpoints:
  - GET  /       : API metadata & quick links
  - GET  /health : Service health, corpus stats, and active mode
  - POST /check  : Verify a BPOM regulation claim as of YYYY-MM-DD with temporal relations & trace logging
  - GET  /runs   : Summary metrics loaded dynamically from runs/
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "src"))
load_dotenv(ROOT_DIR / ".env")

# Support alternate .env key names transparently
if not os.getenv("QDRANT_URL") and os.getenv("CLUSTER_ENDPOINT_QDRANT"):
    os.environ["QDRANT_URL"] = os.environ["CLUSTER_ENDPOINT_QDRANT"]
if not os.getenv("QDRANT_API_KEY") and os.getenv("API_KEY_QDRANT"):
    os.environ["QDRANT_API_KEY"] = os.environ["API_KEY_QDRANT"]

from bpomcheck.agent_b6 import _redact_secrets, _sanitize_text, _validate_iso_date
from bpomcheck.bm25_index import LocalBM25Index
from bpomcheck.config import (
    BASE_GENERATOR_MODEL,
    FOCUS_THEME_NAME,
    FactCheckOutput,
    INDEX_DIR,
    ROOT_DIR as CFG_ROOT,
)
from bpomcheck.retrieval import BPOMRetriever
from bpomcheck.temporal import TemporalRegistry

TRACE_LOG = CFG_ROOT / "data" / "logs" / "api_trace.jsonl"
TRACE_LOG.parent.mkdir(parents=True, exist_ok=True)
RUNS_DIR = CFG_ROOT / "runs"
NUM_YEAR_RE = re.compile(r"Nomor\s+(\d+)\s+Tahun\s+(\d{4})", re.I)

app = FastAPI(
    title="BPOMCheck API",
    version="1.0.0",
    description=f"Temporal Fact-Checking Regulasi BPOM ({FOCUS_THEME_NAME})",
)

_temporal: TemporalRegistry | None = None
_retriever: BPOMRetriever | None = None
_bm25_only: LocalBM25Index | None = None


def _get_temporal() -> TemporalRegistry:
    global _temporal
    if _temporal is None:
        _temporal = TemporalRegistry()
    return _temporal


def _get_retriever() -> BPOMRetriever | None:
    global _retriever
    if _retriever is None:
        try:
            _retriever = BPOMRetriever(bm25_strategy="fixed", use_reranker=False)
        except Exception:
            _retriever = None
    return _retriever


def _get_bm25_only() -> LocalBM25Index | None:
    global _bm25_only
    if _bm25_only is None:
        idx = INDEX_DIR / "bm25_fixed.pkl"
        if idx.exists():
            try:
                _bm25_only = LocalBM25Index.load(idx)
            except Exception:
                _bm25_only = None
    return _bm25_only


def _append_trace(entry: dict[str, Any]) -> None:
    with TRACE_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


class CheckRequest(BaseModel):
    claim: str = Field(..., min_length=1, max_length=2000)
    as_of: str = Field(..., description="ISO date YYYY-MM-DD")
    mode: str = Field("b5_best", description="b5_best | b6_guarded | retrieval_fallback")


@app.get("/")
def root() -> dict[str, Any]:
    return {
        "service": "BPOMCheck API",
        "status": "ok",
        "docs": "/docs",
        "endpoints": {"health": "/health", "check": "POST /check", "runs": "/runs"},
    }


@app.get("/health")
def health() -> dict[str, Any]:
    reg = _get_temporal()
    focus_count = sum(1 for r in reg.records.values() if r.in_focus_theme)
    bm25_ready = (INDEX_DIR / "bm25_fixed.pkl").exists()
    qdrant_ready = bool(os.getenv("QDRANT_URL") and os.getenv("QDRANT_API_KEY"))
    return {
        "status": "ok",
        "focus_theme": FOCUS_THEME_NAME,
        "base_model": BASE_GENERATOR_MODEL,
        "recommended_config": "B5 (Self-Corrective Hybrid RAG + QLoRA)",
        "total_docs_in_registry": len(reg.records),
        "focus_theme_docs": focus_count,
        "bm25_ready": bm25_ready,
        "qdrant_configured": qdrant_ready,
        "active_serving_mode": "hybrid_retrieval_temporal" if (bm25_ready and qdrant_ready) else "local_bm25_temporal",
        "trace_log": str(TRACE_LOG.relative_to(ROOT_DIR)),
    }


@app.post("/check")
def check_claim(req: CheckRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    req_id = f"API_{uuid.uuid4().hex[:8]}"

    if not _validate_iso_date(req.as_of):
        raise HTTPException(status_code=400, detail="Format tanggal as_of harus YYYY-MM-DD yang valid.")

    safe_claim, inj_detected = _sanitize_text(req.claim.strip())
    if not safe_claim:
        out = FactCheckOutput(
            query_id=req_id,
            as_of=req.as_of,
            verdict="NOT_ENOUGH_EVIDENCE",
            rationale="Klaim kosong atau tidak valid setelah sanitasi.",
            abstained=True,
            abstain_reason="empty_claim",
        ).model_dump()
        _append_trace({"ts": datetime.now(timezone.utc).isoformat(), "request_id": req_id, "fallback": True, "injection_detected": inj_detected, "output": out})
        return {"request_id": req_id, "serving_mode": "guard_reject", "injection_detected": inj_detected, "result": out}

    temporal = _get_temporal()
    hits: list[dict[str, Any]] = []
    retrieval_error: str | None = None
    serving_mode = "local_bm25_temporal"

    # Try full Hybrid Retrieval (BM25 + Qdrant) first; fall back to local BM25
    retriever = _get_retriever()
    if retriever is not None:
        try:
            res = retriever.retrieve(
                query=safe_claim,
                as_of=req.as_of,
                mode="hybrid",
                top_k=5,
                apply_temporal_filter=True,
            )
            hits = res.get("hits", [])
            serving_mode = "hybrid_retrieval_temporal"
        except Exception as exc:
            retrieval_error = str(exc)

    if not hits:
        bm25 = _get_bm25_only()
        if bm25 is not None:
            try:
                hits = bm25.search(safe_claim, top_k=5)
                for h in hits:
                    h["temporal_badge"] = temporal.format_context_badge(h["document_id"], req.as_of)
                serving_mode = "local_bm25_temporal"
            except Exception as exc:
                retrieval_error = str(exc)

    # Check if the claim explicitly cites "Nomor X Tahun YYYY" for exact temporal lookup
    matched_doc_id: str | None = None
    m_ny = NUM_YEAR_RE.search(safe_claim)
    if m_ny:
        target_no, target_yr = m_ny.group(1), m_ny.group(2)
        for rec in temporal.records.values():
            if str(rec.nomor).strip() == target_no and str(rec.tahun).strip() == target_yr:
                matched_doc_id = rec.document_id
                break

    primary_did = matched_doc_id or (hits[0].get("document_id", "") if hits else "")
    top_citations: list[str] = []
    evidence_for: list[dict[str, str]] = []
    evidence_against: list[dict[str, str]] = []
    temporal_info: dict[str, Any] | None = None
    relations_info: dict[str, Any] | None = None
    verdict = "NOT_ENOUGH_EVIDENCE"
    rationale = "Belum ditemukan bukti regulasi BPOM yang cukup kuat untuk memverifikasi klaim ini."

    if primary_did:
        t_info = temporal.check_temporal_validity(primary_did, req.as_of)
        if "error" not in t_info:
            temporal_info = t_info
            rel = temporal.get_regulation_relations(primary_did)
            relations_info = None if "error" in rel else rel
            status = t_info.get("status_as_of", "UNKNOWN")
            primary_eid = f"{primary_did}#p1"
            quote_clean = ""
            if hits:
                top_citations = [h.get("evidence_id", "") for h in hits[:3] if h.get("evidence_id")]
                quote_clean, _ = _redact_secrets(str(hits[0].get("text", ""))[:220].replace("\n", " "))
                if not matched_doc_id:
                    primary_eid = hits[0].get("evidence_id", primary_eid)
            if primary_eid not in top_citations:
                top_citations.insert(0, primary_eid)

            if status in {"TIDAK_BERLAKU", "BELUM_BERLAKU"}:
                verdict = "REFUTED"
                evidence_against.append({"evidence_id": primary_eid, "quote": quote_clean or t_info.get("explanation", "")})
                rationale = t_info.get("explanation", rationale)
            elif status == "BERLAKU":
                verdict = "SUPPORTED"
                evidence_for.append({"evidence_id": primary_eid, "quote": quote_clean or t_info.get("explanation", "")})
                rationale = t_info.get("explanation", rationale)
            else:
                rationale = t_info.get("explanation", rationale)

    rationale, pii_redacted = _redact_secrets(rationale)
    result = FactCheckOutput(
        query_id=req_id,
        as_of=req.as_of,
        verdict=verdict,  # type: ignore[arg-type]
        claim_decomposition=[safe_claim],
        evidence_for=evidence_for,
        evidence_against=evidence_against,
        citations=top_citations[:4],
        rationale=rationale,
        abstained=(verdict == "NOT_ENOUGH_EVIDENCE"),
        abstain_reason="insufficient_evidence_or_unknown_status" if verdict == "NOT_ENOUGH_EVIDENCE" else None,
    ).model_dump()

    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    payload = {
        "request_id": req_id,
        "requested_mode": req.mode,
        "serving_mode": serving_mode,
        "latency_ms": latency_ms,
        "injection_detected": inj_detected,
        "pii_redacted": pii_redacted,
        "retrieval_error": retrieval_error,
        "temporal_info": temporal_info,
        "relations": relations_info,
        "retrieved_hits": [
            {
                "evidence_id": h.get("evidence_id", ""),
                "document_id": h.get("document_id", ""),
                "title": str(h.get("title", ""))[:140],
                "temporal_badge": h.get("temporal_badge", ""),
                "score": h.get("rrf_score", h.get("score", 0.0)),
                "snippet": str(h.get("text", ""))[:320],
            }
            for h in hits
        ],
        "result": result,
    }
    _append_trace(
        {
            "ts": datetime.now(timezone.utc).isoformat(),
            "request_id": req_id,
            "as_of": req.as_of,
            "verdict": result["verdict"],
            "citations": result["citations"],
            "latency_ms": latency_ms,
            "injection_detected": inj_detected,
            "pii_redacted": pii_redacted,
            "serving_mode": serving_mode,
        }
    )
    return payload


@app.get("/runs")
def get_runs_summary() -> dict[str, Any]:
    summary: dict[str, Any] = {"dev_runs": {}, "ablations": {}, "redteam": None, "locked_test": None}
    for name in (
        "b0_dev", "b1_dev", "b2_dev", "b3_dev", "b4_dev", "b5_dev", "b6_dev",
        "a3_no_verifier_dev", "a4_b5_ood", "a5_b6_no_tools_dev", "a6_rigid_single_shot_dev", "a7_budget_2k_dev",
    ):
        mp = RUNS_DIR / name / "metrics.json"
        if mp.exists():
            summary["dev_runs"][name] = json.loads(mp.read_text(encoding="utf-8"))
    for key, fname in (("a4", "a4_comparison.json"), ("a5", "a5_summary_dev.json"), ("b5_training_log", "b5_training_log.json")):
        fp = RUNS_DIR / fname
        if fp.exists():
            summary["ablations"][key] = json.loads(fp.read_text(encoding="utf-8"))
    rt = RUNS_DIR / "redteam_report" / "summary.json"
    if rt.exists():
        summary["redteam"] = json.loads(rt.read_text(encoding="utf-8"))
    lt = RUNS_DIR / "locked_test" / "locked_test_summary.json"
    if lt.exists():
        summary["locked_test"] = json.loads(lt.read_text(encoding="utf-8"))
    return summary
