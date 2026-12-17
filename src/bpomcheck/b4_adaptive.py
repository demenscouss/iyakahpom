"""
B4 Self-Corrective / Adaptive RAG Pipeline (Anggota 1 — Sasi).

Features & Ablation Toggles:
  1. Query Planner (`prompts/planner_v1.yaml`): decomposes complex/multi-hop claims.
     - Toggle `adaptive=False` -> Ablation A6 (Fixed single-shot retrieval).
  2. Evidence Sufficiency Scorer + Bounded Retrieval Retry (`max_retries=2`):
     - Re-queries if score < 0.7; abstains early if still < 0.5 after retries.
  3. Draft Generator (`prompts/rag_v1.yaml`) with configurable `context_char_budget`
     - Toggle `context_char_budget` (e.g. 5000 vs 11000 chars ~ 2k vs 4k+ tokens) -> Ablation A7.
  4. Independent Claim Verifier + Bounded Repair (`prompts/verifier_v1.yaml`, `max_repair=1`):
     - Toggle `use_verifier=False` -> Ablation A3 (No-verifier vs Independent Verifier).
"""

from __future__ import annotations

import json
import time
from typing import Any, Protocol

from .config import FactCheckOutput
from .llm import extract_json_object, normalize_factcheck_output
from .prompts import PromptRegistry
from .retrieval import BPOMRetriever


class LLMProtocol(Protocol):
    def generate(
        self,
        messages: list[dict[str, str]],
        max_new_tokens: int = 512,
        temperature: float = 0.0,
        seed: int = 42,
    ) -> dict[str, Any]: ...


def format_context_block(hits: list[dict[str, Any]], max_chars: int = 6000) -> tuple[str, list[str]]:
    """Format retrieved chunks with temporal badges under a strict character/token budget."""
    blocks: list[str] = []
    used_ids: list[str] = []
    total_len = 0

    for h in hits:
        eid = h.get("evidence_id", "")
        badge = h.get("temporal_badge", "")
        title = h.get("title", "")[:100]
        text = h.get("text", "")
        entry = f"[{eid}] {badge}\nJudul: {title}\nIsi: {text}"
        if total_len + len(entry) > max_chars and blocks:
            break
        blocks.append(entry)
        if eid and eid not in used_ids:
            used_ids.append(eid)
        total_len += len(entry) + 2

    return "\n\n---\n\n".join(blocks), used_ids


def merge_hits(existing: list[dict[str, Any]], new_hits: list[dict[str, Any]], top_k: int = 7) -> list[dict[str, Any]]:
    """Deduplicate hits by evidence_id, keeping highest rerank/rrf/raw score."""
    by_eid: dict[str, dict[str, Any]] = {}
    for h in existing + new_hits:
        eid = h.get("evidence_id", "")
        if not eid:
            continue
        score = h.get("rerank_score", h.get("rrf_score", h.get("score", 0.0)))
        prev = by_eid.get(eid)
        if prev is None or score > prev.get("rerank_score", prev.get("rrf_score", prev.get("score", 0.0))):
            by_eid[eid] = h
    merged = sorted(
        by_eid.values(),
        key=lambda x: x.get("rerank_score", x.get("rrf_score", x.get("score", 0.0))),
        reverse=True,
    )
    return merged[:top_k]


class B4AdaptivePipeline:
    """Self-Corrective / Adaptive RAG (B4) with clean toggles for A3, A6, A7."""

    def __init__(
        self,
        retriever: BPOMRetriever,
        llm: LLMProtocol,
        prompts: PromptRegistry | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.prompts = prompts or PromptRegistry()

    def run_single(
        self,
        query_id: str,
        claim: str,
        as_of: str,
        *,
        adaptive: bool = True,
        use_verifier: bool = True,
        max_retries: int = 2,
        max_repair: int = 1,
        context_char_budget: int = 6000,
        top_k: int = 5,
        temperature: float = 0.0,
        seed: int = 42,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        total_tokens = 0
        trace: dict[str, Any] = {
            "adaptive": adaptive,
            "use_verifier": use_verifier,
            "context_char_budget": context_char_budget,
            "retries_used": 0,
            "repair_used": 0,
            "queries_issued": [],
        }

        planner_spec = self.prompts.get("planner_v1.yaml")
        rag_spec = self.prompts.get("rag_v1.yaml")
        verifier_spec = self.prompts.get("verifier_v1.yaml")

        # Step 1: Query Planning (if adaptive=True)
        sub_queries = [claim]
        if adaptive:
            plan_msgs = [
                {"role": "system", "content": planner_spec.raw["planner_system"].strip()},
                {"role": "user", "content": planner_spec.raw["planner_user"].format(as_of=as_of, claim=claim)},
            ]
            plan_res = self.llm.generate(plan_msgs, max_new_tokens=180, temperature=temperature, seed=seed)
            total_tokens += plan_res["total_tokens"]
            plan_obj = extract_json_object(plan_res["text"]) or {}
            if plan_obj.get("is_complex") and isinstance(plan_obj.get("sub_queries"), list):
                cleaned = [str(q).strip() for q in plan_obj["sub_queries"] if str(q).strip()]
                if cleaned:
                    sub_queries = cleaned[:2]
        trace["queries_issued"].extend(sub_queries)

        # Initial Hybrid + Rerank retrieval
        all_hits: list[dict[str, Any]] = []
        for sq in sub_queries:
            r = self.retriever.retrieve(sq, as_of=as_of, mode="hybrid_rerank", top_k=top_k)
            all_hits = merge_hits(all_hits, r["hits"], top_k=max(top_k, 6))

        # Step 2: Evidence Sufficiency Check + Bounded Retry (if adaptive=True)
        suff_score = 1.0
        if adaptive:
            for attempt in range(max_retries):
                ctx_preview, _ = format_context_block(all_hits, max_chars=min(context_char_budget, 4500))
                suff_msgs = [
                    {"role": "system", "content": planner_spec.raw["sufficiency_system"].strip()},
                    {
                        "role": "user",
                        "content": planner_spec.raw["sufficiency_user"].format(
                            as_of=as_of, claim=claim, context_block=ctx_preview
                        ),
                    },
                ]
                suff_res = self.llm.generate(suff_msgs, max_new_tokens=180, temperature=temperature, seed=seed)
                total_tokens += suff_res["total_tokens"]
                suff_obj = extract_json_object(suff_res["text"]) or {}
                suff_score = float(suff_obj.get("score", 0.8))
                if suff_score >= 0.7 or suff_obj.get("sufficient") is True:
                    break
                rewritten = str(suff_obj.get("rewritten_query", "")).strip()
                if not rewritten or rewritten in trace["queries_issued"]:
                    break
                trace["retries_used"] += 1
                trace["queries_issued"].append(rewritten)
                r_retry = self.retriever.retrieve(rewritten, as_of=as_of, mode="hybrid_rerank", top_k=top_k)
                all_hits = merge_hits(all_hits, r_retry["hits"], top_k=max(top_k, 7))

        context_block, ctx_eids = format_context_block(all_hits, max_chars=context_char_budget)
        trace["sufficiency_score"] = suff_score

        # Early abstain if evidence remains clearly insufficient after retries
        if adaptive and trace["retries_used"] >= max_retries and suff_score < 0.45:
            out = FactCheckOutput(
                query_id=query_id,
                as_of=as_of,
                verdict="NOT_ENOUGH_EVIDENCE",
                claim_decomposition=[claim],
                rationale="Setelah pencarian ulang terbatas, bukti regulasi yang relevan belum mencukupi.",
                abstained=True,
                abstain_reason=f"Low sufficiency score ({suff_score:.2f}) after {trace['retries_used']} retries",
            ).model_dump()
            out.update({
                "_json_valid": True,
                "_context_evidence_ids": ctx_eids,
                "total_tokens": total_tokens,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                "trace": trace,
            })
            return out

        # Step 3: Draft Generation
        gen_msgs = rag_spec.render_messages(
            query_id=query_id, as_of=as_of, claim=claim, context_block=context_block
        )
        gen_res = self.llm.generate(gen_msgs, max_new_tokens=512, temperature=temperature, seed=seed)
        total_tokens += gen_res["total_tokens"]
        draft, json_valid = normalize_factcheck_output(gen_res["text"], query_id, as_of)

        # Deterministic ground-truth check on evidence_ids in context before LLM verifier
        if draft["verdict"] != "NOT_ENOUGH_EVIDENCE":
            valid_cits = [c for c in draft.get("citations", []) if c in ctx_eids]
            draft["citations"] = valid_cits

        # Step 4: Independent Claim Verifier + Bounded Repair (Ablation A3)
        if use_verifier and draft["verdict"] != "NOT_ENOUGH_EVIDENCE":
            for _ in range(max_repair):
                ver_msgs = verifier_spec.render_messages(
                    as_of=as_of,
                    claim=claim,
                    context_block=context_block,
                    draft_json=json.dumps(draft, ensure_ascii=False),
                )
                ver_res = self.llm.generate(ver_msgs, max_new_tokens=220, temperature=temperature, seed=seed)
                total_tokens += ver_res["total_tokens"]
                ver_obj = extract_json_object(ver_res["text"]) or {"passed": True}
                trace["verifier_passed"] = bool(ver_obj.get("passed", True))
                if trace["verifier_passed"]:
                    break

                # Bounded repair attempt
                trace["repair_used"] += 1
                repair_note = ver_obj.get("repair_instruction") or "; ".join(ver_obj.get("issues", []))
                repair_msgs = gen_msgs + [
                    {"role": "assistant", "content": json.dumps(draft, ensure_ascii=False)},
                    {
                        "role": "user",
                        "content": (
                            f"Auditor menemukan masalah pada draf Anda: {repair_note}\n"
                            "Perbaiki jawaban JSON Anda agar 100% sesuai `[KONTEKS DOKUMEN]` dan `as_of`, "
                            "atau pilih `NOT_ENOUGH_EVIDENCE` jika bukti memang tidak cukup."
                        ),
                    },
                ]
                rep_res = self.llm.generate(repair_msgs, max_new_tokens=512, temperature=temperature, seed=seed)
                total_tokens += rep_res["total_tokens"]
                draft, json_valid = normalize_factcheck_output(rep_res["text"], query_id, as_of)

        draft.update({
            "_json_valid": json_valid,
            "_context_evidence_ids": ctx_eids,
            "total_tokens": total_tokens,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "trace": trace,
        })
        return draft
