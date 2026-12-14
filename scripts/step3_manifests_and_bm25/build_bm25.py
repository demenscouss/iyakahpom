"""Build and smoke-test local BM25 index(es) for BPOMCheck."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from bpomcheck.bm25_index import LocalBM25Index, build_and_save_bm25
from bpomcheck.temporal import TemporalRegistry


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--strategies",
        nargs="+",
        default=["fixed"],
        choices=["fixed", "heading", "hierarchical"],
    )
    args = parser.parse_args()

    for strat in args.strategies:
        t0 = time.perf_counter()
        out_path = build_and_save_bm25(strategy=strat)
        dt = time.perf_counter() - t0
        idx = LocalBM25Index.load(out_path)
        size_mb = out_path.stat().st_size / (1024 * 1024)
        print(f"[{strat}] Built {len(idx.chunks)} chunks, vocab={len(idx.idf)} terms in {dt:.2f}s -> {out_path.name} ({size_mb:.1f} MB)")

    # Smoke test: BM25 + TemporalRegistry on a real Suplemen Kesehatan temporal query
    idx = LocalBM25Index.load(ROOT / "data" / "indexes" / f"bm25_{args.strategies[0]}.pkl")
    reg = TemporalRegistry()

    query = "Kriteria dan Tata Laksana Registrasi Suplemen Kesehatan Nomor 32 Tahun 2022"
    t0 = time.perf_counter()
    hits = idx.search(query, top_k=3)
    q_ms = (time.perf_counter() - t0) * 1000
    print(f"\nSmoke Test Query ({q_ms:.1f} ms): {query!r}")
    for rank, h in enumerate(hits, 1):
        badge_2024 = reg.format_context_badge(h["document_id"], "2024-01-15")
        badge_2026 = reg.format_context_badge(h["document_id"], "2026-12-01")
        print(f"  #{rank} [{h['score']:.2f}] {h['evidence_id']} | {h['title'][:65]}")
        print(f"       as_of 2024-01-15 -> {badge_2024}")
        print(f"       as_of 2026-12-01 -> {badge_2026}")


if __name__ == "__main__":
    main()
