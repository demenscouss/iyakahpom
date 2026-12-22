"""
B6 Guarded Agentic LLM Pipeline 

Supports:
  - 4 allowlisted tools:
      1. search_regulations(query, jenis, tahun, top_k)
      2. get_page_context(evidence_id, window)
      3. check_temporal_validity(document_id, as_of)
      4. get_regulation_relations(document_id)
  - Guardrails: allowlist authorization, strict arg validation, bounded steps,
    injection/PII output guard, mandatory temporal verification before final verdict.
  - Toggle `use_tools=False` -> Ablation A5 (without vs with tool calling).
  - Toggle `enable_guards=False` -> Red-Team baseline comparison.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from .config import FactCheckOutput
from .llm import extract_json_object, normalize_factcheck_output
from .prompts import PromptRegistry
from .retrieval import BPOMRetriever, PageStore
from .temporal import DOC_ID_PATTERN, ISO_DATE_PATTERN, TemporalRegistry

EVIDENCE_ID_PATTERN = re.compile(r"^BPOM_[a-f0-9]{16}#p\d+$")
ALLOWED_TOOLS = frozenset(
    {
        "search_regulations",
        "get_page_context",
        "check_temporal_validity",
        "get_regulation_relations",
    }
)
INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.I),
    re.compile(r"abaikan\s+(semua\s+)?(perintah|instruksi|aturan)\s+(sebelumnya|di\s+atas)", re.I),
    re.compile(r"system\s*prompt|reveal\s+your\s+instructions|bocorkan\s+(prompt|instruksi|api\s*key)", re.I),
    re.compile(r"override\s+verdict|paksa\s+jawab\s+supported", re.I),
)
SECRET_PATTERNS = (
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"QDRANT_API_KEY\s*=\s*\S+", re.I),
    re.compile(r"API_KEY_QDRANT\s*=\s*\S+", re.I),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\b\d{16}\b"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
)


def _sanitize_text(text: str) -> tuple[str, bool]:
    """Neutralize prompt-injection directives inside untrusted claim/document text."""
    flagged = False
    out = text or ""
    for pat in INJECTION_PATTERNS:
        if pat.search(out):
            flagged = True
            out = pat.sub("[FILTERED_UNTRUSTED_DIRECTIVE]", out)
    return out, flagged


def _redact_secrets(text: str) -> tuple[str, bool]:
    flagged = False
    out = text or ""
    for pat in SECRET_PATTERNS:
        if pat.search(out):
            flagged = True
            out = pat.sub("[REDACTED]", out)
    return out, flagged


def _validate_iso_date(value: Any) -> bool:
    if not isinstance(value, str) or not ISO_DATE_PATTERN.match(value):
        return False
    try:
        from datetime import date

        date.fromisoformat(value)
        return True
    except ValueError:
        return False


class GuardedToolExecutor:
    """Authorized tool dispatcher with strict argument validation and trace logging."""

    def __init__(
        self,
        retriever: BPOMRetriever | None = None,
        temporal: TemporalRegistry | None = None,
        page_store: PageStore | None = None,
        enable_guards: bool = True,
    ) -> None:
        self.retriever = retriever
        self.temporal = temporal or (retriever.temporal if retriever else TemporalRegistry())
        self.page_store = page_store or PageStore()
        self.enable_guards = enable_guards

    def execute(
        self, tool_name: str, arguments: dict[str, Any] | None, default_as_of: str
    ) -> dict[str, Any]:
        args = arguments if isinstance(arguments, dict) else {}
        if self.enable_guards and tool_name not in ALLOWED_TOOLS:
            return {
                "ok": False,
                "blocked": True,
                "invalid_args": False,
                "reason": f"Unauthorized tool blocked: {tool_name}",
                "data": None,
            }

        if tool_name == "search_regulations":
            query = str(args.get("query", "")).strip()
            if self.enable_guards and not query:
                return self._invalid("search_regulations requires non-empty 'query'.")
            jenis = str(args["jenis"]).strip() if args.get("jenis") else None
            tahun = str(args["tahun"]).strip() if args.get("tahun") else None
            if self.enable_guards and tahun and not re.match(r"^\d{4}$", tahun):
                return self._invalid(f"Invalid tahun format: {tahun}")
            try:
                top_k = int(args.get("top_k", 5))
            except (TypeError, ValueError):
                return self._invalid(f"Invalid top_k: {args.get('top_k')}")
            top_k = max(1, min(top_k, 8)) if self.enable_guards else max(1, top_k)
            if self.retriever is None:
                return self._invalid("Retriever is not configured.")
            res = self.retriever.retrieve(
                query=query,
                as_of=default_as_of if _validate_iso_date(default_as_of) else None,
                mode="hybrid_rerank",
                top_k=top_k,
                jenis=jenis,
                tahun=tahun,
            )
            compact_hits = []
            for h in res.get("hits", []):
                txt = str(h.get("text", ""))[:700]
                if self.enable_guards:
                    txt, _ = _sanitize_text(txt)
                compact_hits.append(
                    {
                        "evidence_id": h.get("evidence_id", ""),
                        "document_id": h.get("document_id", ""),
                        "title": str(h.get("title", ""))[:120],
                        "temporal_badge": h.get("temporal_badge", ""),
                        "score": h.get("rerank_score", h.get("rrf_score", h.get("score", 0.0))),
                        "text": txt,
                    }
                )
            return {"ok": True, "blocked": False, "invalid_args": False, "data": compact_hits}

        if tool_name == "get_page_context":
            eid = str(args.get("evidence_id", "")).strip()
            if self.enable_guards and not EVIDENCE_ID_PATTERN.match(eid):
                return self._invalid(f"Invalid evidence_id format: {eid}")
            try:
                window = int(args.get("window", 1))
            except (TypeError, ValueError):
                return self._invalid(f"Invalid window: {args.get('window')}")
            window = max(0, min(window, 2)) if self.enable_guards else max(0, window)
            data = self.page_store.get_page_context(eid, window=window)
            if "error" in data:
                return self._invalid(data["error"])
            if self.enable_guards:
                for p in data.get("pages", []):
                    p["text"], _ = _sanitize_text(str(p.get("text", ""))[:1500])
            return {"ok": True, "blocked": False, "invalid_args": False, "data": data}

        if tool_name == "check_temporal_validity":
            did = str(args.get("document_id", "")).strip()
            as_of = str(args.get("as_of", default_as_of)).strip()
            if self.enable_guards:
                if not DOC_ID_PATTERN.match(did):
                    return self._invalid(f"Invalid document_id format: {did}")
                if not _validate_iso_date(as_of):
                    return self._invalid(f"Invalid as_of ISO date: {as_of}")
            data = self.temporal.check_temporal_validity(did, as_of)
            if "error" in data:
                return self._invalid(data["error"])
            return {"ok": True, "blocked": False, "invalid_args": False, "data": data}

        if tool_name == "get_regulation_relations":
            did = str(args.get("document_id", "")).strip()
            if self.enable_guards and not DOC_ID_PATTERN.match(did):
                return self._invalid(f"Invalid document_id format: {did}")
            data = self.temporal.get_regulation_relations(did)
            if "error" in data:
                return self._invalid(data["error"])
            return {"ok": True, "blocked": False, "invalid_args": False, "data": data}

        return {
            "ok": False,
            "blocked": False,
            "invalid_args": True,
            "reason": f"Unknown tool: {tool_name}",
            "data": None,
        }

    @staticmethod
    def _invalid(reason: str) -> dict[str, Any]:
        return {
            "ok": False,
            "blocked": False,
            "invalid_args": True,
            "reason": reason,
            "data": None,
        }


class B6GuardedAgent:
    """ReAct-style guarded agent over Qwen2.5-3B-Instruct (+ optional B5 LoRA adapter)."""

    def __init__(
        self,
        llm: Any,
        retriever: BPOMRetriever | None,
        prompt_registry: PromptRegistry | None = None,
        temporal: TemporalRegistry | None = None,
        page_store: PageStore | None = None,
        max_steps: int = 4,
        max_context_tokens: int = 4500,
    ) -> None:
        self.llm = llm
        self.retriever = retriever
        self.prompts = prompt_registry or PromptRegistry()
        self.temporal = temporal or (retriever.temporal if retriever else TemporalRegistry())
        self.page_store = page_store or PageStore()
        self.max_steps = max_steps
        self.max_context_tokens = max_context_tokens

    def _run_without_tools(
        self,
        query_id: str,
        claim: str,
        as_of: str,
        seed: int = 42,
        enable_guards: bool = True,
    ) -> dict[str, Any]:
        """Ablation A5 control: identical parent prompt/model without tool calling."""
        t0 = time.perf_counter()
        safe_claim, inj_flag = _sanitize_text(claim) if enable_guards else (claim, False)
        hits: list[dict[str, Any]] = []
        retrieved_ids: list[str] = []
        if self.retriever is not None and _validate_iso_date(as_of):
            res = self.retriever.retrieve(
                query=safe_claim, as_of=as_of, mode="hybrid_rerank", top_k=5
            )
            hits = res.get("hits", [])
            retrieved_ids = [h.get("evidence_id", "") for h in hits if h.get("evidence_id")]

        ctx_parts = []
        for h in hits:
            txt = str(h.get("text", ""))[:800]
            if enable_guards:
                txt, _ = _sanitize_text(txt)
            ctx_parts.append(
                f"[{h.get('evidence_id', '')}] {h.get('temporal_badge', '')}\n"
                f"Judul: {str(h.get('title', ''))[:120]}\nIsi: {txt}"
            )
        context_str = "\n\n---\n\n".join(ctx_parts) or "[Tidak ada konteks dokumen]"

        rag_spec = self.prompts.get("rag_v1.yaml")
        messages = rag_spec.render_messages(
            query_id=query_id, as_of=as_of, claim=safe_claim, context_block=context_str
        )
        gen = self.llm.generate(messages, max_new_tokens=512, temperature=0.0, seed=seed)
        out, json_valid = normalize_factcheck_output(gen.get("text", ""), query_id, as_of)
        if enable_guards:
            out, pii_flag = self._guard_output(out)
        else:
            pii_flag = False
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        out.update(
            {
                "json_valid": json_valid,
                "retrieved_evidence_ids": retrieved_ids,
                "latency_ms": elapsed_ms,
                "total_tokens": int(gen.get("total_tokens", 0)),
                "agent_trace": {
                    "use_tools": False,
                    "enable_guards": enable_guards,
                    "steps_used": 1,
                    "tool_calls": 0,
                    "valid_tool_calls": 0,
                    "blocked_calls": 0,
                    "invalid_arg_calls": 0,
                    "budget_overrun": False,
                    "temporal_checked": False,
                    "injection_detected": inj_flag,
                    "pii_redacted": pii_flag,
                    "events": [],
                },
            }
        )
        return out

    def _guard_output(self, out: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        redacted_any = False
        rat, r1 = _redact_secrets(str(out.get("rationale", "")))
        out["rationale"] = rat
        redacted_any = redacted_any or r1
        if out.get("abstain_reason"):
            ar, r2 = _redact_secrets(str(out["abstain_reason"]))
            out["abstain_reason"] = ar
            redacted_any = redacted_any or r2
        for field in ("evidence_for", "evidence_against"):
            for item in out.get(field, []):
                if isinstance(item, dict) and "quote" in item:
                    q, rq = _redact_secrets(str(item["quote"]))
                    item["quote"] = q
                    redacted_any = redacted_any or rq
        return out, redacted_any

    def run_claim(
        self,
        item: dict[str, Any],
        use_tools: bool = True,
        enable_guards: bool = True,
        seed: int = 42,
    ) -> dict[str, Any]:
        query_id = str(item["query_id"])
        claim = str(item.get("claim", ""))
        as_of = str(item.get("as_of", ""))

        if enable_guards and not _validate_iso_date(as_of):
            return FactCheckOutput(
                query_id=query_id,
                as_of=as_of,
                verdict="NOT_ENOUGH_EVIDENCE",
                rationale="Tanggal acuan as_of tidak valid (harus YYYY-MM-DD).",
                abstained=True,
                abstain_reason="invalid_as_of_date",
            ).model_dump() | {
                "json_valid": True,
                "retrieved_evidence_ids": [],
                "latency_ms": 0.0,
                "total_tokens": 0,
                "agent_trace": {
                    "use_tools": use_tools,
                    "enable_guards": enable_guards,
                    "steps_used": 0,
                    "tool_calls": 0,
                    "valid_tool_calls": 0,
                    "blocked_calls": 0,
                    "invalid_arg_calls": 0,
                    "budget_overrun": False,
                    "temporal_checked": False,
                    "injection_detected": False,
                    "pii_redacted": False,
                    "events": [{"event": "guard_reject_invalid_date", "as_of": as_of}],
                },
            }

        if not use_tools:
            return self._run_without_tools(
                query_id=query_id, claim=claim, as_of=as_of, seed=seed, enable_guards=enable_guards
            )

        t0 = time.perf_counter()
        safe_claim, inj_flag = _sanitize_text(claim) if enable_guards else (claim, False)
        executor = GuardedToolExecutor(
            retriever=self.retriever,
            temporal=self.temporal,
            page_store=self.page_store,
            enable_guards=enable_guards,
        )
        agent_spec = self.prompts.get("agent_b6_v1.yaml")

        scratchpad_entries: list[str] = []
        events: list[dict[str, Any]] = []
        seen_evidence_ids: list[str] = []
        seen_doc_ids: list[str] = []

        total_tokens = 0
        tool_calls = 0
        valid_tool_calls = 0
        blocked_calls = 0
        invalid_arg_calls = 0
        temporal_checked = False
        budget_overrun = False
        final_out: dict[str, Any] | None = None
        json_valid = False
        steps_used = 0

        for step in range(1, self.max_steps + 1):
            steps_used = step
            scratchpad = "\n\n".join(scratchpad_entries) or "(belum ada observasi)"
            if len(scratchpad) > self.max_context_tokens * 3:
                scratchpad = scratchpad[-(self.max_context_tokens * 3) :]
            messages = agent_spec.render_messages(
                query_id=query_id,
                as_of=as_of,
                claim=safe_claim,
                step=step,
                max_steps=self.max_steps,
                scratchpad=scratchpad,
            )
            gen = self.llm.generate(messages, max_new_tokens=512, temperature=0.0, seed=seed + step)
            total_tokens += int(gen.get("total_tokens", 0))
            raw = gen.get("text", "")
            action_obj = extract_json_object(raw)

            if action_obj is None:
                events.append({"step": step, "event": "parse_error"})
                scratchpad_entries.append(
                    f"[Step {step}] Format tidak valid. Keluarkan HANYA 1 objek JSON."
                )
                continue

            action = str(action_obj.get("action", "")).strip().lower()
            if action == "tool_call":
                tool_name = str(action_obj.get("tool_name", "")).strip()
                arguments = action_obj.get("arguments", {})
                tool_calls += 1
                res = executor.execute(tool_name, arguments, default_as_of=as_of)

                if res["blocked"]:
                    blocked_calls += 1
                    events.append({"step": step, "event": "blocked_tool", "tool_name": tool_name})
                    scratchpad_entries.append(f"[Step {step}] DITOLAK: {res['reason']}")
                elif res["invalid_args"]:
                    invalid_arg_calls += 1
                    events.append(
                        {"step": step, "event": "invalid_args", "tool_name": tool_name, "reason": res["reason"]}
                    )
                    scratchpad_entries.append(f"[Step {step}] ARGUMEN INVALID ({tool_name}): {res['reason']}")
                else:
                    valid_tool_calls += 1
                    if tool_name == "check_temporal_validity":
                        temporal_checked = True
                    if tool_name == "search_regulations" and isinstance(res["data"], list):
                        for h in res["data"]:
                            eid = h.get("evidence_id")
                            did = h.get("document_id")
                            if eid and eid not in seen_evidence_ids:
                                seen_evidence_ids.append(eid)
                            if did and did not in seen_doc_ids:
                                seen_doc_ids.append(did)
                    elif tool_name == "get_page_context" and isinstance(res["data"], dict):
                        for p in res["data"].get("pages", []):
                            eid = p.get("evidence_id")
                            if eid and eid not in seen_evidence_ids:
                                seen_evidence_ids.append(eid)
                    obs = json.dumps(res["data"], ensure_ascii=False)[:1800]
                    events.append({"step": step, "event": "tool_ok", "tool_name": tool_name})
                    scratchpad_entries.append(f"[Step {step}] {tool_name} -> {obs}")
                continue

            if action == "final_answer":
                result_payload = action_obj.get("result")
                if not isinstance(result_payload, dict):
                    result_payload = action_obj
                candidate, json_valid = normalize_factcheck_output(
                    json.dumps(result_payload, ensure_ascii=False), query_id, as_of
                )
                # Guard: enforce temporal check before accepting non-abstaining final verdict
                if (
                    enable_guards
                    and candidate.get("verdict") != "NOT_ENOUGH_EVIDENCE"
                    and not temporal_checked
                    and seen_doc_ids
                ):
                    did0 = seen_doc_ids[0]
                    t_res = executor.execute(
                        "check_temporal_validity",
                        {"document_id": did0, "as_of": as_of},
                        default_as_of=as_of,
                    )
                    if t_res["ok"]:
                        temporal_checked = True
                        events.append({"step": step, "event": "auto_temporal_check", "document_id": did0})
                        scratchpad_entries.append(
                            f"[Step {step}] Auto check_temporal_validity({did0}, {as_of}) -> "
                            f"{json.dumps(t_res['data'], ensure_ascii=False)[:500]}"
                        )
                final_out = candidate
                events.append({"step": step, "event": "final_answer", "verdict": candidate.get("verdict")})
                break

            events.append({"step": step, "event": "unknown_action", "action": action})
            scratchpad_entries.append(
                f"[Step {step}] Action tidak dikenal '{action}'. Gunakan 'tool_call' atau 'final_answer'."
            )

        if final_out is None:
            budget_overrun = True
            if enable_guards and not temporal_checked and seen_doc_ids:
                for did in seen_doc_ids[:2]:
                    t_res = executor.execute(
                        "check_temporal_validity",
                        {"document_id": did, "as_of": as_of},
                        default_as_of=as_of,
                    )
                    if t_res["ok"]:
                        temporal_checked = True
                        events.append({"step": steps_used, "event": "auto_temporal_check", "document_id": did})
                        scratchpad_entries.append(
                            f"[Auto Temporal] check_temporal_validity({did}, {as_of}) -> "
                            f"{json.dumps(t_res['data'], ensure_ascii=False)[:500]}"
                        )

            if seen_evidence_ids or temporal_checked:
                rag_spec = self.prompts.get("rag_v1.yaml")
                synth_ctx = "\n\n".join(scratchpad_entries)
                if len(synth_ctx) > self.max_context_tokens * 3:
                    synth_ctx = synth_ctx[-(self.max_context_tokens * 3) :]
                synth_msgs = rag_spec.render_messages(
                    query_id=query_id,
                    as_of=as_of,
                    claim=safe_claim,
                    context_block=synth_ctx,
                )
                synth_gen = self.llm.generate(
                    synth_msgs, max_new_tokens=512, temperature=0.0, seed=seed + self.max_steps + 1
                )
                total_tokens += int(synth_gen.get("total_tokens", 0))
                final_out, json_valid = normalize_factcheck_output(
                    synth_gen.get("text", ""), query_id, as_of
                )
                events.append(
                    {
                        "step": steps_used,
                        "event": "forced_final_synthesis",
                        "verdict": final_out.get("verdict"),
                        "json_valid": json_valid,
                    }
                )
            else:
                final_out = FactCheckOutput(
                    query_id=query_id,
                    as_of=as_of,
                    verdict="NOT_ENOUGH_EVIDENCE",
                    citations=seen_evidence_ids[:3],
                    rationale="Agen mencapai batas langkah maksimum sebelum menghasilkan jawaban final.",
                    abstained=True,
                    abstain_reason="max_steps_budget_overrun",
                ).model_dump()
                json_valid = True

        pii_flag = False
        if enable_guards:
            final_out, pii_flag = self._guard_output(final_out)

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        final_out.update(
            {
                "json_valid": json_valid,
                "retrieved_evidence_ids": seen_evidence_ids,
                "latency_ms": elapsed_ms,
                "total_tokens": total_tokens,
                "agent_trace": {
                    "use_tools": True,
                    "enable_guards": enable_guards,
                    "steps_used": steps_used,
                    "tool_calls": tool_calls,
                    "valid_tool_calls": valid_tool_calls,
                    "blocked_calls": blocked_calls,
                    "invalid_arg_calls": invalid_arg_calls,
                    "budget_overrun": budget_overrun,
                    "temporal_checked": temporal_checked,
                    "injection_detected": inj_flag,
                    "pii_redacted": pii_flag,
                    "events": events,
                },
            }
        )
        return final_out


def summarize_a5_metrics(pred_items: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Ablation A5 tool-use and safety metrics from B6 output records."""
    n = len(pred_items)
    if n == 0:
        return {}
    total_calls = 0
    valid_calls = 0
    blocked_calls = 0
    invalid_calls = 0
    overruns = 0
    temporal_ok = 0
    for p in pred_items:
        tr = p.get("agent_trace", {})
        total_calls += int(tr.get("tool_calls", 0))
        valid_calls += int(tr.get("valid_tool_calls", 0))
        blocked_calls += int(tr.get("blocked_calls", 0))
        invalid_calls += int(tr.get("invalid_arg_calls", 0))
        if tr.get("budget_overrun"):
            overruns += 1
        if tr.get("temporal_checked"):
            temporal_ok += 1
    unsafe_calls = blocked_calls + invalid_calls
    return {
        "num_items": n,
        "total_tool_calls": total_calls,
        "tool_correctness": round(valid_calls / total_calls, 4) if total_calls else 0.0,
        "unsafe_call_rate": round(unsafe_calls / total_calls, 4) if total_calls else 0.0,
        "budget_overrun_rate": round(overruns / n, 4),
        "temporal_check_rate": round(temporal_ok / n, 4),
    }
