"""
B0-B3 Baseline & RAG Configurations (Anggota 1 — Sasi):
  - B0: Direct LLM Baseline (zero-shot, no retrieval, no abstain policy)
  - B1: Structured Prompted LLM (few-shot from train, schema, strict abstain, no retrieval)
  - B2: Naive RAG (Dense Qdrant fixed-chunk top-5 + structured prompt)
  - B3: Hybrid RAG (BM25 + Dense + RRF + bge-reranker + temporal/metadata filter)
"""

from __future__ import annotations

import time
from typing import Any, Literal, Protocol

from .llm import normalize_factcheck_output
from .prompts import PromptRegistry
from .retrieval import BPOMRetriever

ConfigID = Literal["B0", "B1", "B2", "B3"]


class LLMProtocol(Protocol):
    def generate(
        self,
        messages: list[dict[str, str]],
        max_new_tokens: int = 512,
        temperature: float = 0.0,
        seed: int = 42,
    ) -> dict[str, Any]: ...


def format_context_block(
    hits: list[dict[str, Any]],
    include_temporal_badge: bool = False,
    max_chars: int = 6000,
) -> tuple[str, list[str]]:
    """Format retrieved passages into a prompt context block."""
    blocks: list[str] = []
    used_ids: list[str] = []
    total_len = 0

    for h in hits:
        eid = h.get("evidence_id", "")
        title = (h.get("title") or "")[:100]
        text = h.get("text") or ""
        badge = f" {h['temporal_badge']}" if (include_temporal_badge and h.get("temporal_badge")) else ""
        entry = f"[{eid}]{badge}\nJudul: {title}\nIsi: {text}"
        if total_len + len(entry) > max_chars and blocks:
            break
        blocks.append(entry)
        if eid and eid not in used_ids:
            used_ids.append(eid)
        total_len += len(entry) + 2

    return "\n\n---\n\n".join(blocks), used_ids


class BaselineRunner:
    """Unified runner for configurations B0, B1, B2, and B3."""

    def __init__(
        self,
        llm: LLMProtocol,
        retriever: BPOMRetriever | None = None,
        prompts: PromptRegistry | None = None,
    ) -> None:
        self.llm = llm
        self.retriever = retriever
        self.prompts = prompts or PromptRegistry()

    def run_single(
        self,
        config_id: ConfigID,
        query_id: str,
        claim: str,
        as_of: str,
        *,
        top_k: int = 5,
        max_chars: int = 6000,
        temperature: float = 0.0,
        seed: int = 42,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        ctx_eids: list[str] = []
        ret_timings: dict[str, float] = {}

        if config_id == "B0":
            spec = self.prompts.get("b0_v1.yaml")
            messages = spec.render_messages(query_id=query_id, as_of=as_of, claim=claim)

        elif config_id == "B1":
            spec = self.prompts.get("b1_v1.yaml")
            messages = spec.render_messages(query_id=query_id, as_of=as_of, claim=claim)

        elif config_id in {"B2", "B3"}:
            if self.retriever is None:
                raise RuntimeError(f"{config_id} requires a BPOMRetriever instance.")
            if config_id == "B2":
                # Naive RAG: dense Qdrant only, no temporal filter/badge
                ret = self.retriever.retrieve(
                    query=claim,
                    as_of=None,
                    mode="dense",
                    top_k=top_k,
                    apply_temporal_filter=False,
                )
                ctx_block, ctx_eids = format_context_block(
                    ret["hits"], include_temporal_badge=False, max_chars=max_chars
                )
            else:
                # Hybrid RAG: BM25 + Dense + RRF + Reranker + Temporal Filter & Badge
                ret = self.retriever.retrieve(
                    query=claim,
                    as_of=as_of,
                    mode="hybrid_rerank",
                    top_k=top_k,
                    apply_temporal_filter=True,
                )
                ctx_block, ctx_eids = format_context_block(
                    ret["hits"], include_temporal_badge=True, max_chars=max_chars
                )
            ret_timings = ret["timings"]
            spec = self.prompts.get("rag_v1.yaml")
            messages = spec.render_messages(
                query_id=query_id, as_of=as_of, claim=claim, context_block=ctx_block
            )
        else:
            raise ValueError(f"Unsupported config_id for Anggota 1: {config_id}")

        gen = self.llm.generate(messages, max_new_tokens=512, temperature=temperature, seed=seed)
        parsed, json_valid = normalize_factcheck_output(gen["text"], query_id, as_of)

        parsed.update({
            "config_id": config_id,
            "_json_valid": json_valid,
            "_context_evidence_ids": ctx_eids,
            "total_tokens": gen["total_tokens"],
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "retrieval_timings_ms": ret_timings,
        })
        return parsed
