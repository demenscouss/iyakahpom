"""
Step 4B — Human Review Agreement, Adjudication & Benchmark Locking.

Workflow:
  1. Reads `benchmark/annotation/annotator_1_sasi.csv` & `annotator_2_teman.csv`.
  2. Computes percentage agreement & Cohen's Kappa (kappa).
  3. If disagreements exist and `disagreement_log.csv` does not yet have `final_verdict` filled:
       writes `benchmark/annotation/disagreement_log.csv` for Teman 2 (Adjudicator) and exits.
  4. Once all disagreements are resolved (or 0 disagreements):
       - Splits 105 claims stratified by (slice, verdict) into:
           train.jsonl (20) | dev.jsonl (25) | test.jsonl (60)
       - Writes TREC-style `benchmark/qrels/qrels_pages.tsv` for answerable claims
         (NOT_ENOUGH_EVIDENCE claims have NO fabricated qrels, per NLP_IR.pdf).
       - Runs near-duplicate / n-gram overlap check across train/dev vs test.
       - Writes `benchmark/split_manifest.json` with SHA-256 hashes & agreement stats.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from bpomcheck.config import BENCHMARK_DIR

VALID_VERDICTS = {"SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"}
SEED = 42


def normalize_verdict(raw: str) -> str:
    s = re.sub(r"[\s-]+", "_", (raw or "").strip().upper())
    return s


def cohen_kappa(y1: list[str], y2: list[str], labels: list[str]) -> float:
    n = len(y1)
    if n == 0:
        return 0.0
    p_o = sum(a == b for a, b in zip(y1, y2)) / n
    c1 = Counter(y1)
    c2 = Counter(y2)
    p_e = sum((c1[k] / n) * (c2[k] / n) for k in labels)
    if abs(1.0 - p_e) < 1e-12:
        return 1.0 if abs(p_o - 1.0) < 1e-12 else 0.0
    return (p_o - p_e) / (1.0 - p_e)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def word_ngrams(text: str, n: int = 5) -> set[tuple[str, ...]]:
    toks = re.findall(r"[a-z0-9]+", (text or "").lower())
    if len(toks) < n:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def main() -> None:
    ann_dir = BENCHMARK_DIR / "annotation"
    p1 = ann_dir / "annotator_1_sasi.csv"
    p2 = ann_dir / "annotator_2_teman.csv"

    r1 = {r["query_id"]: r for r in csv.DictReader(p1.open("r", encoding="utf-8-sig"))}
    r2 = {r["query_id"]: r for r in csv.DictReader(p2.open("r", encoding="utf-8-sig"))}

    qids = sorted(r1.keys())
    assert qids == sorted(r2.keys()), "Query IDs between annotator_1 and annotator_2 do not match!"

    # Validate completeness
    missing_1 = [q for q in qids if normalize_verdict(r1[q]["verdict"]) not in VALID_VERDICTS]
    missing_2 = [q for q in qids if normalize_verdict(r2[q]["verdict"]) not in VALID_VERDICTS]
    if missing_1 or missing_2:
        print(f"[!] Anotasi belum lengkap.")
        print(f"    Annotator 1 (Sasi)  kurang {len(missing_1)} baris: {missing_1[:10]}")
        print(f"    Annotator 2 (Teman) kurang {len(missing_2)} baris: {missing_2[:10]}")
        sys.exit(1)

    y1 = [normalize_verdict(r1[q]["verdict"]) for q in qids]
    y2 = [normalize_verdict(r2[q]["verdict"]) for q in qids]
    agree_pct = sum(a == b for a, b in zip(y1, y2)) / len(qids)
    kappa = cohen_kappa(y1, y2, sorted(VALID_VERDICTS))

    print(f"Total claims       : {len(qids)}")
    print(f"Raw Agreement      : {agree_pct * 100:.2f}% ({sum(a == b for a, b in zip(y1, y2))}/{len(qids)})")
    print(f"Cohen's Kappa      : {kappa:.4f}")

    disagreements = [q for q, a, b in zip(qids, y1, y2) if a != b]
    dis_path = ann_dir / "disagreement_log.csv"

    adjudicated_map: dict[str, dict[str, str]] = {}
    if disagreements:
        if dis_path.exists():
            existing = {r["query_id"]: r for r in csv.DictReader(dis_path.open("r", encoding="utf-8-sig"))}
            unresolved = [
                q for q in disagreements
                if q not in existing or normalize_verdict(existing[q].get("final_verdict", "")) not in VALID_VERDICTS
            ]
            if not unresolved:
                adjudicated_map = existing
            else:
                print(f"[!] Masih ada {len(unresolved)} konflik belum diputuskan di {dis_path.name}: {unresolved[:10]}")
                sys.exit(1)
        else:
            fields = [
                "query_id", "slice", "claim", "as_of",
                "candidate_passage_excerpt",
                "annotator_1_verdict", "annotator_2_verdict",
                "candidate_evidence_id",
                "final_verdict", "final_evidence_ids", "resolution_note",
            ]
            with dis_path.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=fields, quoting=csv.QUOTE_ALL)
                w.writeheader()
                for q in disagreements:
                    w.writerow({
                        "query_id": q,
                        "slice": r1[q]["slice"],
                        "claim": r1[q]["claim"],
                        "as_of": r1[q]["as_of"],
                        "candidate_passage_excerpt": r1[q]["candidate_passage_excerpt"],
                        "annotator_1_verdict": normalize_verdict(r1[q]["verdict"]),
                        "annotator_2_verdict": normalize_verdict(r2[q]["verdict"]),
                        "candidate_evidence_id": r1[q]["candidate_evidence_id"],
                        "final_verdict": "",
                        "final_evidence_ids": r1[q]["confirmed_evidence_ids"],
                        "resolution_note": "",
                    })
            print(f"[!] Ditemukan {len(disagreements)} perbedaan label. File wasit dibuat: {dis_path}")
            print("    Minta Teman 2 mengisi kolom `final_verdict` & `resolution_note`, lalu jalankan ulang script ini.")
            sys.exit(0)

    # Assemble final adjudicated dataset
    records: list[dict[str, Any]] = []
    for q in qids:
        v1 = normalize_verdict(r1[q]["verdict"])
        v2 = normalize_verdict(r2[q]["verdict"])
        if v1 == v2:
            final_v = v1
            ev_raw = r1[q]["confirmed_evidence_ids"] or r2[q]["confirmed_evidence_ids"]
            adjudicated = False
            res_note = ""
        else:
            adj = adjudicated_map[q]
            final_v = normalize_verdict(adj["final_verdict"])
            ev_raw = adj.get("final_evidence_ids") or r1[q]["confirmed_evidence_ids"]
            adjudicated = True
            res_note = adj.get("resolution_note", "")

        ev_ids = [] if final_v == "NOT_ENOUGH_EVIDENCE" else [
            e.strip() for e in (ev_raw or "").split("|") if e.strip()
        ]
        records.append({
            "query_id": q,
            "slice": r1[q]["slice"],
            "claim": r1[q]["claim"],
            "as_of": r1[q]["as_of"],
            "gold_verdict": final_v,
            "evidence_ids": ev_ids,
            "annotator_1": v1,
            "annotator_2": v2,
            "adjudicated": adjudicated,
            "resolution_note": res_note,
        })

    # Stratified split: train=20, dev=25, test=60
    rng = random.Random(SEED)
    by_bucket: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for rec in records:
        by_bucket.setdefault((rec["slice"], rec["gold_verdict"]), []).append(rec)

    train_set, dev_set, test_set = [], [], []
    # Proportional allocation per bucket
    for bucket in by_bucket.values():
        rng.shuffle(bucket)
        n = len(bucket)
        n_test = max(1, round(n * (60 / 105))) if n >= 2 else n
        n_dev = max(0, round(n * (25 / 105)))
        if n_test + n_dev > n:
            n_dev = max(0, n - n_test)
        test_set.extend(bucket[:n_test])
        dev_set.extend(bucket[n_test : n_test + n_dev])
        train_set.extend(bucket[n_test + n_dev :])

    # Rebalance exact counts (20 / 25 / 60) deterministically if rounding shifted by 1-2
    rng.shuffle(train_set)
    rng.shuffle(dev_set)
    rng.shuffle(test_set)
    while len(test_set) > 60:
        dev_set.append(test_set.pop())
    while len(test_set) < 60 and dev_set:
        test_set.append(dev_set.pop())
    while len(dev_set) > 25:
        train_set.append(dev_set.pop())
    while len(dev_set) < 25 and train_set:
        dev_set.append(train_set.pop())

    for split_name, subset in [("train", train_set), ("dev", dev_set), ("test", test_set)]:
        subset.sort(key=lambda x: x["query_id"])
        out_p = BENCHMARK_DIR / f"{split_name}.jsonl"
        with out_p.open("w", encoding="utf-8") as f:
            for item in subset:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    # Write TREC-style qrels for answerable claims across all splits (dev + test + train)
    qrels_dir = BENCHMARK_DIR / "qrels"
    qrels_dir.mkdir(parents=True, exist_ok=True)
    qrels_path = qrels_dir / "qrels_pages.tsv"
    with qrels_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["query_id", "split", "evidence_id", "relevance"])
        for split_name, subset in [("train", train_set), ("dev", dev_set), ("test", test_set)]:
            for item in subset:
                if item["gold_verdict"] == "NOT_ENOUGH_EVIDENCE":
                    continue
                for eid in item["evidence_ids"]:
                    w.writerow([item["query_id"], split_name, eid, 2])

    # Near-duplicate / leakage check: max 5-gram Jaccard between (train+dev) and test
    train_dev_grams = [word_ngrams(x["claim"], 5) for x in train_set + dev_set]
    max_jaccard = 0.0
    for t in test_set:
        tg = word_ngrams(t["claim"], 5)
        for tdg in train_dev_grams:
            if tg and tdg:
                jac = len(tg & tdg) / len(tg | tdg)
                if jac > max_jaccard:
                    max_jaccard = jac

    manifest = {
        "locked_utc": datetime.now(timezone.utc).isoformat(),
        "total_claims": len(records),
        "splits": {
            "train": {"count": len(train_set), "sha256": sha256_file(BENCHMARK_DIR / "train.jsonl")},
            "dev": {"count": len(dev_set), "sha256": sha256_file(BENCHMARK_DIR / "dev.jsonl")},
            "test": {"count": len(test_set), "sha256": sha256_file(BENCHMARK_DIR / "test.jsonl")},
        },
        "qrels_sha256": sha256_file(qrels_path),
        "human_review": {
            "raw_agreement": round(agree_pct, 4),
            "cohens_kappa": round(kappa, 4),
            "disagreements_count": len(disagreements),
            "adjudicated": True,
        },
        "verdict_distribution": dict(Counter(r["gold_verdict"] for r in records)),
        "slice_distribution": dict(Counter(r["slice"] for r in records)),
        "max_5gram_jaccard_traindev_vs_test": round(max_jaccard, 4),
    }
    (BENCHMARK_DIR / "split_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("\n=== BENCHMARK LOCKED ===")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
