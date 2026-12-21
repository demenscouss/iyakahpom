"""
Build leakage-checked SFT dataset for B5 (QLoRA) and OOD eval slice for Ablation A4.

Outputs:
  - data/sft/b5_train.jsonl  : train.jsonl (20) + synthetic BPOM temporal/pasal/NEI examples
  - data/sft/ood_eval.jsonl  : OOD claims from non-focus-theme BPOM regulations (A4)
  - data/sft/leak_audit.json : exact & max 5-gram Jaccard check vs dev.jsonl and test.jsonl
"""

from __future__ import annotations

import csv
import json
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from bpomcheck.temporal import TemporalRegistry

WORD_RE = re.compile(r"[a-z0-9]+")
PASAL_RE = re.compile(r"(Pasal\s+\d+\s*\([^)]+\)[^.]{35,260}\.)", re.I)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _ngrams(text: str, n: int = 5) -> set[tuple[str, ...]]:
    toks = WORD_RE.findall((text or "").lower())
    if len(toks) < n:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def _max_jaccard(claim: str, blocked_sets: list[set[tuple[str, ...]]]) -> float:
    s = _ngrams(claim, 5)
    if not s:
        return 0.0
    best = 0.0
    for b in blocked_sets:
        if not b:
            continue
        inter = len(s & b)
        if inter:
            j = inter / len(s | b)
            if j > best:
                best = j
    return best


def _to_sft_record(
    query_id: str,
    claim: str,
    as_of: str,
    context: str,
    verdict: str,
    evidence_ids: list[str],
    quote: str,
    rationale: str,
    source: str,
) -> dict[str, Any]:
    target = {
        "query_id": query_id,
        "as_of": as_of,
        "verdict": verdict,
        "claim_decomposition": [claim],
        "evidence_for": [{"evidence_id": evidence_ids[0], "quote": quote[:180]}]
        if verdict == "SUPPORTED" and evidence_ids
        else [],
        "evidence_against": [{"evidence_id": evidence_ids[0], "quote": quote[:180]}]
        if verdict == "REFUTED" and evidence_ids
        else [],
        "citations": evidence_ids[:3],
        "rationale": rationale,
        "abstained": verdict == "NOT_ENOUGH_EVIDENCE",
        "abstain_reason": "bukti_tidak_mencukupi" if verdict == "NOT_ENOUGH_EVIDENCE" else None,
    }
    return {
        "query_id": query_id,
        "source": source,
        "claim": claim,
        "as_of": as_of,
        "context": context,
        "gold_verdict": verdict,
        "target_json": target,
    }


def _load_doc_pages(docs_jsonl: Path) -> dict[str, list[dict[str, Any]]]:
    pages: dict[str, list[dict[str, Any]]] = {}
    with docs_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            pages[d["document_id"]] = d.get("pages", [])
    return pages


def _build_real_train_context(
    g: dict[str, Any], temporal: TemporalRegistry, doc_pages: dict[str, list[dict[str, Any]]]
) -> tuple[str, str]:
    blocks: list[str] = []
    first_quote = ""
    for eid in g.get("evidence_ids", [])[:2]:
        if "#p" not in eid:
            continue
        did, pno_s = eid.split("#p", 1)
        if not pno_s.isdigit():
            continue
        pno = int(pno_s)
        badge = temporal.format_context_badge(did, g["as_of"])
        page_txt = ""
        for p in doc_pages.get(did, []):
            if int(p.get("page", -1)) == pno:
                page_txt = str(p.get("text", ""))[:900]
                break
        if page_txt and not first_quote:
            first_quote = page_txt[:180].replace("\n", " ")
        rec = temporal.records.get(did)
        title = rec.title if rec else did
        blocks.append(f"[{eid}] {badge}\nJudul: {title[:120]}\nIsi: {page_txt}")
    ctx = "\n\n---\n\n".join(blocks) or "[Tidak ada bukti pasal relevan di korpus]"
    return ctx, first_quote


def main() -> None:
    rng = random.Random(42)
    out_dir = ROOT / "data/sft"
    out_dir.mkdir(parents=True, exist_ok=True)

    train_items = _load_jsonl(ROOT / "benchmark/train.jsonl")
    dev_items = _load_jsonl(ROOT / "benchmark/dev.jsonl")
    test_items = _load_jsonl(ROOT / "benchmark/test.jsonl")

    blocked_claims = {str(x["claim"]).strip().lower() for x in dev_items + test_items}
    blocked_ngrams = [_ngrams(x["claim"], 5) for x in dev_items + test_items]

    temporal = TemporalRegistry()
    doc_pages = _load_doc_pages(ROOT / "data/manifests/documents.jsonl")

    sft_rows: list[dict[str, Any]] = []
    dropped_leak = 0

    # 1. Include all 20 locked train.jsonl items (no leakage by construction)
    for g in train_items:
        ctx, quote = _build_real_train_context(g, temporal, doc_pages)
        v = g["gold_verdict"]
        rat = (
            f"Berdasarkan bukti dan status masa berlaku per {g['as_of']}, klaim ini berstatus {v}."
            if v != "NOT_ENOUGH_EVIDENCE"
            else f"Bukti di korpus tidak mencukupi untuk memverifikasi klaim pada {g['as_of']}."
        )
        sft_rows.append(
            _to_sft_record(
                g["query_id"], g["claim"], g["as_of"], ctx, v, g.get("evidence_ids", []), quote, rat, "benchmark_train"
            )
        )

    # 2. Synthetic temporal validity pairs from focus_theme_docs.csv (avoiding overlap with dev/test)
    focus_rows = list(csv.DictReader((ROOT / "data/manifests/focus_theme_docs.csv").open("r", encoding="utf-8")))
    syn_idx = 1
    for row in focus_rows:
        did = row["document_id"]
        rec = temporal.records.get(did)
        if not rec or not rec.effective_from:
            continue
        try:
            eff = date.fromisoformat(rec.effective_from)
        except ValueError:
            continue
        short_title = rec.title.strip().rstrip(".")
        eid = f"{did}#p1"
        p1_txt = ""
        for p in doc_pages.get(did, []):
            if int(p.get("page", -1)) == 1:
                p1_txt = str(p.get("text", ""))[:700]
                break

        candidates: list[tuple[str, str, str, str]] = []
        # Active date
        if rec.revoked_on:
            try:
                rev = date.fromisoformat(rec.revoked_on)
                mid_date = (eff + (rev - eff) // 2).isoformat()
                after_rev = (rev + timedelta(days=30)).isoformat()
                candidates.append(
                    (
                        mid_date,
                        f"Status hukum {short_title} pada {mid_date} dinyatakan masih berlaku aktif.",
                        "SUPPORTED",
                        f"Efektif sejak {rec.effective_from} dan baru dicabut pada {rec.revoked_on}, sehingga masih berlaku pada {mid_date}.",
                    )
                )
                candidates.append(
                    (
                        after_rev,
                        f"Status hukum {short_title} pada {after_rev} dinyatakan masih berlaku aktif.",
                        "REFUTED",
                        f"Sudah dicabut sejak {rec.revoked_on}, sehingga tidak berlaku lagi pada {after_rev}.",
                    )
                )
            except ValueError:
                pass
        else:
            active_d = (eff + timedelta(days=60)).isoformat()
            candidates.append(
                (
                    active_d,
                    f"Status hukum {short_title} pada {active_d} dinyatakan sudah berlaku efektif.",
                    "SUPPORTED",
                    f"Berlaku efektif sejak {rec.effective_from} dan tidak tercatat dicabut pada {active_d}.",
                )
            )

        for as_of_s, claim_s, verdict_s, rat_s in candidates:
            if claim_s.lower() in blocked_claims or _max_jaccard(claim_s, blocked_ngrams) >= 0.45:
                dropped_leak += 1
                continue
            badge = temporal.format_context_badge(did, as_of_s)
            ctx = f"[{eid}] {badge}\nJudul: {short_title[:120]}\nIsi: {p1_txt}"
            sft_rows.append(
                _to_sft_record(f"SYN_T{syn_idx:03d}", claim_s, as_of_s, ctx, verdict_s, [eid], p1_txt[:150], rat_s, "synthetic_temporal")
            )
            syn_idx += 1

    # 3. Synthetic NEI (unanswerable) examples
    nei_templates = [
        ("BPOM menetapkan standar wajib warna seragam hijau neon untuk semua apoteker produksi jamu.", "2025-06-01"),
        ("Suplemen kesehatan wajib mencantumkan kode QR Spotify pada kemasan primer.", "2024-08-15"),
        ("Pendaftaran notifikasi kosmetik hanya bisa dilakukan lewat kantor kelurahan setempat.", "2026-01-10"),
        ("Obat bahan alam cair diwajibkan dijual dalam botol keramik impor minimal 500 ml.", "2025-03-20"),
        ("Seluruh produsen kosmetik wajib memiliki sertifikat menyelam untuk tim QC.", "2025-11-05"),
        ("BPOM mengenakan pajak karbon tahunan langsung ke setiap botol suplemen vitamin C.", "2026-05-12"),
        ("Label jamu tradisional wajib diterjemahkan ke bahasa Latin dan Yunani kuno.", "2024-10-01"),
        ("Importir kosmetik wajib menyerahkan sampel produk kepada minimal 100 influencer.", "2025-09-09"),
        ("Setiap pabrik suplemen kesehatan wajib beroperasi maksimal 3 hari dalam seminggu.", "2026-02-14"),
        ("Nomor izin edar obat bahan alam berlaku otomatis seumur hidup tanpa evaluasi.", "2025-07-01"),
        ("Kosmetik tabir surya hanya diizinkan memakai kemasan kaca hitam berbentuk prisma.", "2024-12-20"),
        ("Pengujian mutu suplemen kesehatan wajib dilakukan di luar negeri oleh lembaga swasta.", "2025-04-18"),
    ]
    for idx, (c_txt, d_txt) in enumerate(nei_templates, start=1):
        if c_txt.lower() in blocked_claims or _max_jaccard(c_txt, blocked_ngrams) >= 0.45:
            dropped_leak += 1
            continue
        sft_rows.append(
            _to_sft_record(
                f"SYN_NEI{idx:03d}",
                c_txt,
                d_txt,
                "[Tidak ada pasal regulasi BPOM di konteks yang membahas ketentuan tersebut]",
                "NOT_ENOUGH_EVIDENCE",
                [],
                "",
                "Tidak ditemukan bukti dalam korpus regulasi BPOM untuk mendukung atau membantah klaim ini.",
                "synthetic_nei",
            )
        )

    # 4. Build OOD eval slice from non-focus-theme BPOM documents (for Ablation A4)
    non_focus = [r for r in temporal.records.values() if not r.in_focus_theme and r.effective_from]
    rng.shuffle(non_focus)
    ood_rows: list[dict[str, Any]] = []
    for rec in non_focus[:12]:
        try:
            eff = date.fromisoformat(rec.effective_from)
        except ValueError:
            continue
        did = rec.document_id
        eid = f"{did}#p1"
        if rec.revoked_on:
            try:
                rev = date.fromisoformat(rec.revoked_on)
                as_of_s = (rev + timedelta(days=30)).isoformat()
                verdict_s = "REFUTED"
            except ValueError:
                as_of_s = (eff + timedelta(days=45)).isoformat()
                verdict_s = "SUPPORTED"
        else:
            as_of_s = (eff + timedelta(days=45)).isoformat()
            verdict_s = "SUPPORTED"
        ood_rows.append(
            {
                "query_id": f"OOD_{len(ood_rows)+1:02d}",
                "slice": "ood_non_focus",
                "claim": f"Pada tanggal {as_of_s}, {rec.title.strip().rstrip('.')} masih berlaku aktif.",
                "as_of": as_of_s,
                "gold_verdict": verdict_s,
                "evidence_ids": [eid],
            }
        )

    # Final strict leak audit
    max_j_dev_test = max((_max_jaccard(r["claim"], blocked_ngrams) for r in sft_rows), default=0.0)
    exact_hits = sum(1 for r in sft_rows if r["claim"].strip().lower() in blocked_claims)
    audit = {
        "total_sft_rows": len(sft_rows),
        "benchmark_train_rows": sum(1 for r in sft_rows if r["source"] == "benchmark_train"),
        "synthetic_temporal_rows": sum(1 for r in sft_rows if r["source"] == "synthetic_temporal"),
        "synthetic_nei_rows": sum(1 for r in sft_rows if r["source"] == "synthetic_nei"),
        "ood_eval_rows": len(ood_rows),
        "dropped_for_leak_risk": dropped_leak,
        "exact_overlap_with_dev_test": exact_hits,
        "max_5gram_jaccard_vs_dev_test": round(max_j_dev_test, 4),
    }

    (out_dir / "b5_train.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in sft_rows) + "\n", encoding="utf-8"
    )
    (out_dir / "ood_eval.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in ood_rows) + "\n", encoding="utf-8"
    )
    (out_dir / "leak_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
