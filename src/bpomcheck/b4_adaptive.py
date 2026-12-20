"""
B4 Self-Corrective / Adaptive RAG Pipeline (Anggota 2).

Implements the 4-stage adaptive fact-checking pipeline over BPOMRetriever & LocalQwenRunner:
  1. Query Planner (`prompts/planner_v1.yaml`): decomposes complex/multi-hop claims.
     - Toggle `adaptive=False` -> Ablation A6 (Rigid single-shot retrieval).
  2. Evidence Sufficiency Scorer + Bounded Retrieval Retry (`max_retries=2`):
     - Re-queries if score < 0.7; abstains early if hits are empty or score < 0.45 after retries.
  3. Token-Budgeted Draft Generator (`prompts/rag_v1.yaml`):
     - Toggle `max_context_tokens` (e.g. 2000 vs 4500) -> Ablation A7 (Token budget).
  4. Independent Claim Verifier + Bounded Repair (`prompts/verifier_v1.yaml`, `max_repair=1`):
     - Toggle `use_verifier=False` -> Ablation A3 (No-verifier vs Independent Verifier).
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Protocol

from .config import FactCheckOutput
from .llm import extract_json_object, normalize_factcheck_output
from .prompts import PromptRegistry
from .retrieval import BPOMRetriever


class LLMProtocol(Protocol):
    tokenizer: Any

    def generate(
        self,
        messages: list[dict[str, str]],
        max_new_tokens: int = 512,
        temperature: float = 0.0,
        seed: int = 42,
    ) -> dict[str, Any]: ...


def _safe_float(val: Any, default: float) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _make_token_counter(llm: Any) -> Callable[[str], int]:
    """Use the model tokenizer when available; fall back to ~3.8 chars/token."""
    tok = getattr(llm, "tokenizer", None)
    if tok is not None and hasattr(tok, "encode"):
        def _count(text: str) -> int:
            return len(tok.encode(text, add_special_tokens=False))
        return _count

    def _approx_count(text: str) -> int:
        return max(1, (len(text) + 3) // 4) if text else 0

    return _approx_count


def format_context_block(
    hits: list[dict[str, Any]],
    max_tokens: int = 4500,
    token_counter: Callable[[str], int] | None = None,
) -> tuple[str, list[str]]:
    """Pack retrieved passages with temporal badges under a strict token budget."""
    count_fn = token_counter or (lambda s: max(1, (len(s) + 3) // 4) if s else 0)
    blocks: list[str] = []
    used_ids: list[str] = []
    total_tokens = 0
    sep_tokens = count_fn("\n\n---\n\n")

    for h in hits:
        eid = h.get("evidence_id", "")
        badge = h.get("temporal_badge", "")
        title = h.get("title", "")[:120]
        text = h.get("text", "")
        entry = f"[{eid}] {badge}\nJudul: {title}\nIsi: {text}"
        entry_tokens = count_fn(entry) + (sep_tokens if blocks else 0)

        if total_tokens + entry_tokens > max_tokens:
            if not blocks:
                # Ensure at least 1 top passage fits even on very tight budgets
                approx_chars = max(200, max_tokens * 3)
                entry = entry[:approx_chars]
                blocks.append(entry)
                if eid and eid not in used_ids:
                    used_ids.append(eid)
            break

        blocks.append(entry)
        if eid and eid not in used_ids:
            used_ids.append(eid)
        total_tokens += entry_tokens

    return "\n\n---\n\n".join(blocks), used_ids


def merge_hits(
    existing: list[dict[str, Any]],
    new_hits: list[dict[str, Any]],
    top_k: int = 12,
) -> list[dict[str, Any]]:
    """Deduplicate hits by evidence_id, preserving the highest rerank/rrf/raw score."""
    by_eid: dict[str, dict[str, Any]] = {}
    for h in existing + new_hits:
        eid = h.get("evidence_id", "")
        if not eid:
            continue
        score = _safe_float(h.get("rerank_score", h.get("rrf_score", h.get("score", 0.0))), 0.0)
        prev = by_eid.get(eid)
        prev_score = (
            _safe_float(prev.get("rerank_score", prev.get("rrf_score", prev.get("score", 0.0))), 0.0)
            if prev is not None
            else float("-inf")
        )
        if prev is None or score > prev_score:
            by_eid[eid] = h
    merged = sorted(
        by_eid.values(),
        key=lambda x: _safe_float(x.get("rerank_score", x.get("rrf_score", x.get("score", 0.0))), 0.0),
        reverse=True,
    )
    return merged[:top_k]


def _deterministic_citation_issues(draft: dict[str, Any], ctx_eids: set[str]) -> list[str]:
    """Verify non-abstained drafts cite at least one valid evidence_id present in context."""
    if draft.get("verdict") == "NOT_ENOUGH_EVIDENCE":
        return []
    issues: list[str] = []
    cits = [c.strip() for c in draft.get("citations", []) if isinstance(c, str) and c.strip()]
    if not cits:
        issues.append("Verdict bukan NOT_ENOUGH_EVIDENCE tetapi daftar `citations` kosong.")
        return issues

    invalid = [c for c in cits if c not in ctx_eids]
    if invalid:
        issues.append(f"Sitasi tidak ada di [KONTEKS DOKUMEN]: {invalid}")

    for field in ("evidence_for", "evidence_against"):
        for item in draft.get(field, []) or []:
            eid = item.get("evidence_id") if isinstance(item, dict) else None
            if eid and eid not in ctx_eids:
                issues.append(f"`{field}` merujuk evidence_id di luar konteks: {eid}")
    return issues


class B4AdaptivePipeline:
    """Self-Corrective / Adaptive RAG (B4) with clean ablation toggles for A3, A6, A7."""

    def __init__(
        self,
        retriever: BPOMRetriever,
        llm: LLMProtocol,
        prompts: PromptRegistry | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.prompts = prompts or PromptRegistry()
        self._count_tokens = _make_token_counter(llm)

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
        max_context_tokens: int = 4500,
        top_k: int = 10,
        sufficiency_threshold: float = 0.7,
        early_abstain_threshold: float = 0.45,
        temperature: float = 0.0,
        seed: int = 42,
    ) -> dict[str, Any]:
        """Run B4 (or an A3/A6/A7 ablation variant) on a single claim."""
        t0 = time.perf_counter()
        total_tokens = 0
        trace: dict[str, Any] = {
            "adaptive": adaptive,
            "use_verifier": use_verifier,
            "max_context_tokens": max_context_tokens,
            "top_k": top_k,
            "retries_used": 0,
            "repair_used": 0,
            "queries_issued": [],
        }

        planner_spec = self.prompts.get("planner_v1.yaml")
        rag_spec = self.prompts.get("rag_v1.yaml")
        verifier_spec = self.prompts.get("verifier_v1.yaml")

        # 1. Query Planning (skipped when adaptive=False for A6 rigid baseline)
        sub_queries = [claim]
        if adaptive:
            plan_msgs = [
                {"role": "system", "content": planner_spec.raw["planner_system"].strip()},
                {"role": "user", "content": planner_spec.raw["planner_user"].format(as_of=as_of, claim=claim)},
            ]
            plan_res = self.llm.generate(plan_msgs, max_new_tokens=180, temperature=temperature, seed=seed)
            total_tokens += int(plan_res.get("total_tokens", 0))
            plan_obj = extract_json_object(plan_res.get("text", "")) or {}
            if plan_obj.get("is_complex") and isinstance(plan_obj.get("sub_queries"), list):
                cleaned = [str(q).strip() for q in plan_obj["sub_queries"] if str(q).strip()]
                if cleaned:
                    sub_queries = cleaned[:2]
        trace["queries_issued"].extend(sub_queries)

        # Initial Hybrid + Rerank retrieval
        all_hits: list[dict[str, Any]] = []
        pool_k = max(top_k, 12)
        for sq in sub_queries:
            r = self.retriever.retrieve(sq, as_of=as_of, mode="hybrid_rerank", top_k=top_k)
            all_hits = merge_hits(all_hits, r.get("hits", []), top_k=pool_k)

        # 2. Evidence Sufficiency Scoring + Bounded Retry (max 2x when adaptive=True)
        suff_score = 1.0
        if adaptive and all_hits:
            for _ in range(max_retries):
                ctx_preview, _ = format_context_block(
                    all_hits,
                    max_tokens=min(max_context_tokens, 2500),
                    token_counter=self._count_tokens,
                )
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
                total_tokens += int(suff_res.get("total_tokens", 0))
                suff_obj = extract_json_object(suff_res.get("text", "")) or {}
                suff_score = _safe_float(suff_obj.get("score"), 0.8)
                if suff_score >= sufficiency_threshold or suff_obj.get("sufficient") is True:
                    break
                rewritten = str(suff_obj.get("rewritten_query", "")).strip()
                if not rewritten or rewritten in trace["queries_issued"]:
                    break
                trace["retries_used"] += 1
                trace["queries_issued"].append(rewritten)
                r_retry = self.retriever.retrieve(rewritten, as_of=as_of, mode="hybrid_rerank", top_k=top_k)
                all_hits = merge_hits(all_hits, r_retry.get("hits", []), top_k=pool_k)

        context_block, ctx_eids = format_context_block(
            all_hits,
            max_tokens=max_context_tokens,
            token_counter=self._count_tokens,
        )
        retrieved_eids = [h["evidence_id"] for h in all_hits if h.get("evidence_id")]
        trace["sufficiency_score"] = suff_score
        trace["context_tokens_est"] = self._count_tokens(context_block)

        # Early abstain if no hits or clearly insufficient after exhausting retries
        if not all_hits or (adaptive and trace["retries_used"] >= max_retries and suff_score < early_abstain_threshold):
            reason = (
                "Tidak ada potongan regulasi yang ditemukan."
                if not all_hits
                else f"Skor kecukupan bukti tetap rendah ({suff_score:.2f}) setelah {trace['retries_used']}x pencarian ulang."
            )
            out = FactCheckOutput(
                query_id=query_id,
                as_of=as_of,
                verdict="NOT_ENOUGH_EVIDENCE",
                claim_decomposition=[claim],
                rationale="Bukti regulasi yang relevan belum mencukupi untuk menyimpulkan klaim secara sah.",
                abstained=True,
                abstain_reason=reason,
            ).model_dump()
            out.update({
                "_json_valid": True,
                "_context_evidence_ids": ctx_eids,
                "_retrieved_evidence_ids": retrieved_eids,
                "total_tokens": total_tokens,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                "trace": trace,
            })
            return out

        # 3. Draft Generation under configured context token budget
        gen_msgs = rag_spec.render_messages(
            query_id=query_id, as_of=as_of, claim=claim, context_block=context_block
        )
        gen_res = self.llm.generate(gen_msgs, max_new_tokens=512, temperature=temperature, seed=seed)
        total_tokens += int(gen_res.get("total_tokens", 0))
        draft, json_valid = normalize_factcheck_output(gen_res.get("text", ""), query_id, as_of)

        ctx_eid_set = set(ctx_eids)

        # 4. Independent Claim Verifier + Bounded Repair (Ablation A3)
        if use_verifier and draft["verdict"] != "NOT_ENOUGH_EVIDENCE":
            for _ in range(max_repair + 1):
                det_issues = _deterministic_citation_issues(draft, ctx_eid_set)
                ver_msgs = verifier_spec.render_messages(
                    as_of=as_of,
                    claim=claim,
                    context_block=context_block,
                    draft_json=json.dumps(draft, ensure_ascii=False),
                )
                ver_res = self.llm.generate(ver_msgs, max_new_tokens=220, temperature=temperature, seed=seed)
                total_tokens += int(ver_res.get("total_tokens", 0))
                ver_obj = extract_json_object(ver_res.get("text", "")) or {"passed": True}

                llm_passed = bool(ver_obj.get("passed", True))
                passed = llm_passed and not det_issues
                trace["verifier_passed"] = passed
                if det_issues:
                    trace["deterministic_issues"] = det_issues

                if passed:
                    break

                if trace["repair_used"] >= max_repair:
                    # Exhausted bounded repair -> fail-safe abstain
                    all_issues = det_issues + [str(x) for x in ver_obj.get("issues", [])]
                    draft = FactCheckOutput(
                        query_id=query_id,
                        as_of=as_of,
                        verdict="NOT_ENOUGH_EVIDENCE",
                        claim_decomposition=draft.get("claim_decomposition") or [claim],
                        rationale=(
                            "Draf ditahan oleh Independent Verifier karena sitasi/konsistensi bukti "
                            "belum sepenuhnya tervalidasi setelah perbaikan."
                        ),
                        abstained=True,
                        abstain_reason="; ".join(all_issues)[:240] or "Verifier failed after bounded repair",
                    ).model_dump()
                    break

                # Perform 1 bounded repair attempt
                trace["repair_used"] += 1
                repair_parts = det_issues + (
                    [str(ver_obj["repair_instruction"])]
                    if ver_obj.get("repair_instruction")
                    else [str(x) for x in ver_obj.get("issues", [])]
                )
                repair_note = "; ".join(p for p in repair_parts if p)
                repair_msgs = gen_msgs + [
                    {"role": "assistant", "content": json.dumps(draft, ensure_ascii=False)},
                    {
                        "role": "user",
                        "content": (
                            f"Auditor menemukan masalah pada draf Anda: {repair_note}\n"
                            "Perbaiki jawaban JSON Anda agar 100% memakai `evidence_id` yang ada di "
                            "`[KONTEKS DOKUMEN]` dan konsisten dengan `as_of`, atau pilih `NOT_ENOUGH_EVIDENCE` "
                            "jika bukti memang tidak cukup."
                        ),
                    },
                ]
                rep_res = self.llm.generate(repair_msgs, max_new_tokens=512, temperature=temperature, seed=seed)
                total_tokens += int(rep_res.get("total_tokens", 0))
                draft, json_valid = normalize_factcheck_output(rep_res.get("text", ""), query_id, as_of)
                if draft["verdict"] == "NOT_ENOUGH_EVIDENCE":
                    trace["verifier_passed"] = True
                    break

        # Final sanitization of citations to valid context IDs (never silently drop without logging)
        if draft["verdict"] != "NOT_ENOUGH_EVIDENCE":
            draft["citations"] = [c for c in draft.get("citations", []) if c in ctx_eid_set]

        draft.update({
            "_json_valid": json_valid,
            "_context_evidence_ids": ctx_eids,
            "_retrieved_evidence_ids": retrieved_eids,
            "total_tokens": total_tokens,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "trace": trace,
        })
        return draft
