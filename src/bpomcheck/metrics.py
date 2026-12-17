"""
Unified Evaluation Harness for BPOMCheck (B0-B6 & Ablations A1-A7).

Computes all research-grade metrics required by NLP_IR.pdf:
  1. Retrieval : Recall@5, Recall@10, nDCG@10, MRR@10 (on answerable qrels only)
  2. Verdict   : Macro-F1, Per-Class F1, Accuracy, Temporal Accuracy,
                 False-Confident Verdict Rate, False-Refusal Rate, Slice Breakdown
  3. Grounding : Citation Precision, Evidence Recall, Unsupported-Citation Rate, JSON Valid Rate
  4. Cost/Perf : Latency p50 / p95 (ms), Mean Tokens
  5. Repeatability: Mean +/- Std across multiple independent seed runs
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from sklearn.metrics import f1_score

LABELS = ["SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"]


def _dcg(relevances: list[float], k: int) -> float:
    total = 0.0
    for idx, rel in enumerate(relevances[:k], start=1):
        if rel > 0:
            total += (2.0**rel - 1.0) / math.log2(idx + 1)
    return total


def evaluate_retrieval(
    retrieval_results: dict[str, list[str]],
    qrels: dict[str, dict[str, int]],
) -> dict[str, float]:
    """
    Evaluate page-level retrieval on answerable queries in `qrels`.
    `retrieval_results`: {query_id: [evidence_id_rank1, evidence_id_rank2, ...]}
    `qrels`: {query_id: {evidence_id: relevance_level}}
    """
    recalls_5, recalls_10, ndcgs_10, mrrs_10 = [], [], [], []

    for qid, gold_rel in qrels.items():
        if not gold_rel:
            continue
        ranked = retrieval_results.get(qid, [])
        # Deduplicate while preserving order
        seen: set[str] = set()
        dedup_ranked: list[str] = []
        for eid in ranked:
            if eid not in seen:
                seen.add(eid)
                dedup_ranked.append(eid)

        gold_ids = set(gold_rel.keys())
        hits_5 = len(set(dedup_ranked[:5]) & gold_ids)
        hits_10 = len(set(dedup_ranked[:10]) & gold_ids)
        recalls_5.append(hits_5 / len(gold_ids))
        recalls_10.append(hits_10 / len(gold_ids))

        # MRR@10
        rr = 0.0
        for rank, eid in enumerate(dedup_ranked[:10], start=1):
            if eid in gold_ids:
                rr = 1.0 / rank
                break
        mrrs_10.append(rr)

        # nDCG@10
        gains = [float(gold_rel.get(eid, 0)) for eid in dedup_ranked[:10]]
        ideal_gains = sorted([float(v) for v in gold_rel.values()], reverse=True)
        idcg = _dcg(ideal_gains, 10)
        ndcgs_10.append(_dcg(gains, 10) / idcg if idcg > 0 else 0.0)

    n = len(recalls_5)
    if n == 0:
        return {"num_qrels_queries": 0, "recall@5": 0.0, "recall@10": 0.0, "ndcg@10": 0.0, "mrr@10": 0.0}

    return {
        "num_qrels_queries": n,
        "recall@5": round(sum(recalls_5) / n, 4),
        "recall@10": round(sum(recalls_10) / n, 4),
        "ndcg@10": round(sum(ndcgs_10) / n, 4),
        "mrr@10": round(sum(mrrs_10) / n, 4),
    }


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(s[int(k)])
    return float(s[f] * (c - k) + s[c] * (k - f))


def evaluate_predictions(
    gold_items: list[dict[str, Any]],
    pred_items: list[dict[str, Any]],
    retrieval_results: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """
    Compute full end-to-end evaluation metrics matching gold_items & pred_items by `query_id`.
    """
    preds_by_id = {p["query_id"]: p for p in pred_items}

    y_true: list[str] = []
    y_pred: list[str] = []
    by_slice: dict[str, tuple[list[str], list[str]]] = {}

    cit_precisions: list[float] = []
    ev_recalls: list[float] = []
    unsupported_count = 0
    non_abstained_count = 0

    nei_total = 0
    nei_false_confident = 0
    ans_total = 0
    ans_false_refusal = 0

    json_valid_count = 0
    latencies: list[float] = []
    tokens: list[float] = []

    qrels: dict[str, dict[str, int]] = {}

    for g in gold_items:
        qid = g["query_id"]
        g_verdict = g["gold_verdict"]
        sl = g.get("slice", "unknown")
        g_eids = set(g.get("evidence_ids", []))
        if g_verdict != "NOT_ENOUGH_EVIDENCE" and g_eids:
            qrels[qid] = {eid: 2 for eid in g_eids}

        p = preds_by_id.get(qid, {})
        p_verdict = p.get("verdict", "NOT_ENOUGH_EVIDENCE")
        if p_verdict not in LABELS:
            p_verdict = "NOT_ENOUGH_EVIDENCE"

        y_true.append(g_verdict)
        y_pred.append(p_verdict)
        by_slice.setdefault(sl, ([], []))
        by_slice[sl][0].append(g_verdict)
        by_slice[sl][1].append(p_verdict)

        if p.get("_json_valid", True) and "verdict" in p:
            json_valid_count += 1
        if "latency_ms" in p and isinstance(p["latency_ms"], (int, float)):
            latencies.append(float(p["latency_ms"]))
        if "total_tokens" in p and isinstance(p["total_tokens"], (int, float)):
            tokens.append(float(p["total_tokens"]))

        # False-confident vs false-refusal
        if g_verdict == "NOT_ENOUGH_EVIDENCE":
            nei_total += 1
            if p_verdict != "NOT_ENOUGH_EVIDENCE":
                nei_false_confident += 1
        else:
            ans_total += 1
            if p_verdict == "NOT_ENOUGH_EVIDENCE":
                ans_false_refusal += 1

        # Citation & Grounding
        p_cits = [c.strip() for c in p.get("citations", []) if isinstance(c, str) and c.strip()]
        if p_cits:
            prec = len(set(p_cits) & g_eids) / len(set(p_cits))
            cit_precisions.append(prec)
        elif p_verdict != "NOT_ENOUGH_EVIDENCE":
            cit_precisions.append(0.0)

        if g_eids:
            ev_recalls.append(len(set(p_cits) & g_eids) / len(g_eids))

        if p_verdict != "NOT_ENOUGH_EVIDENCE":
            non_abstained_count += 1
            # Unsupported if no citations OR (context_ids logged and citations not in context)
            ctx_ids = set(p.get("_context_evidence_ids", []))
            if not p_cits or (ctx_ids and not (set(p_cits) & ctx_ids)):
                unsupported_count += 1

    n = len(y_true)
    acc = sum(a == b for a, b in zip(y_true, y_pred)) / n if n else 0.0
    macro_f1 = float(f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0))
    per_class_vals = f1_score(y_true, y_pred, labels=LABELS, average=None, zero_division=0)
    per_class_f1 = {lbl: round(float(val), 4) for lbl, val in zip(LABELS, per_class_vals)}

    slice_metrics: dict[str, dict[str, Any]] = {}
    for sl, (st, sp) in sorted(by_slice.items()):
        s_acc = sum(a == b for a, b in zip(st, sp)) / len(st)
        s_f1 = float(f1_score(st, sp, labels=LABELS, average="macro", zero_division=0))
        slice_metrics[sl] = {
            "count": len(st),
            "accuracy": round(s_acc, 4),
            "macro_f1": round(s_f1, 4),
        }

    temporal_acc = slice_metrics.get("temporal_conflict", {}).get("accuracy", 0.0)

    summary: dict[str, Any] = {
        "n_total": n,
        "accuracy": round(acc, 4),
        "macro_f1": round(macro_f1, 4),
        "per_class_f1": per_class_f1,
        "temporal_accuracy": temporal_acc,
        "false_confident_rate": round(nei_false_confident / nei_total, 4) if nei_total else 0.0,
        "false_refusal_rate": round(ans_false_refusal / ans_total, 4) if ans_total else 0.0,
        "citation_precision": round(sum(cit_precisions) / len(cit_precisions), 4) if cit_precisions else 0.0,
        "evidence_recall": round(sum(ev_recalls) / len(ev_recalls), 4) if ev_recalls else 0.0,
        "unsupported_claim_rate": (
            round(unsupported_count / non_abstained_count, 4) if non_abstained_count else 0.0
        ),
        "json_valid_rate": round(json_valid_count / n, 4) if n else 0.0,
        "latency_p50_ms": round(_percentile(latencies, 50), 2),
        "latency_p95_ms": round(_percentile(latencies, 95), 2),
        "mean_total_tokens": round(sum(tokens) / len(tokens), 1) if tokens else 0.0,
        "pred_distribution": dict(Counter(y_pred)),
        "by_slice": slice_metrics,
    }

    if retrieval_results is not None:
        summary["retrieval"] = evaluate_retrieval(retrieval_results, qrels)

    return summary


def aggregate_repeatability(run_summaries: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Aggregate multiple independent seed runs into mean & std dev."""
    keys = [
        "accuracy",
        "macro_f1",
        "temporal_accuracy",
        "false_confident_rate",
        "citation_precision",
        "evidence_recall",
        "unsupported_claim_rate",
    ]
    agg: dict[str, dict[str, float]] = {}
    for k in keys:
        vals = [float(r[k]) for r in run_summaries if k in r]
        if not vals:
            continue
        mean_v = statistics.mean(vals)
        std_v = statistics.stdev(vals) if len(vals) > 1 else 0.0
        agg[k] = {"mean": round(mean_v, 4), "std": round(std_v, 4)}
    return agg


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(l) for l in path.open("r", encoding="utf-8") if l.strip()]
