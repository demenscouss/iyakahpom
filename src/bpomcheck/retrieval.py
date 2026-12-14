"""
Unified Retrieval Pipeline for B2, B3, B4, B5, B6 and Ablation A2:
  - Dense retrieval via Qdrant Cloud (`bpom_regulations` + MiniLM 384-dim plain)
  - Sparse retrieval via LocalBM25Index (fixed / heading / hierarchical)
  - Reciprocal Rank Fusion (RRF, k=60)
  - Optional Cross-Encoder Reranker (`BAAI/bge-reranker-v2-m3`)
  - Temporal filtering & status badge injection via TemporalRegistry
  - Page window lookup (`get_page_context`) from documents.jsonl for B6 Agent
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .bm25_index import LocalBM25Index
from .config import (
    DOCS_JSONL,
    EMBEDDING_MODEL,
    INDEX_DIR,
    QDRANT_COLLECTION,
    RERANKER_MODEL,
    ROOT_DIR,
)
from .temporal import TemporalRegistry


class PageStore:
    """Fast lookup of full page text from data/manifests/documents.jsonl (for B6 get_page_context)."""

    def __init__(self, docs_path: Path = DOCS_JSONL) -> None:
        self.pages: dict[str, dict[int, str]] = {}
        self.titles: dict[str, str] = {}
        with docs_path.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                did = d["document_id"]
                self.titles[did] = d["metadata"].get("title", "")
                self.pages[did] = {int(p["page"]): p.get("text", "") for p in d.get("pages", [])}

    def get_page_context(self, evidence_id: str, window: int = 1) -> dict[str, Any]:
        """Return text of page N plus optional neighbor pages [N-window .. N+window]."""
        if "#p" not in evidence_id:
            return {"error": f"Invalid evidence_id format (expected BPOM_xxx#pN): {evidence_id}"}
        did, p_str = evidence_id.split("#p", 1)
        if not p_str.isdigit() or did not in self.pages:
            return {"error": f"Document or page not found: {evidence_id}"}
        center = int(p_str)
        doc_pages = self.pages[did]
        out_pages = []
        for pno in range(max(1, center - window), center + window + 1):
            if pno in doc_pages:
                out_pages.append({
                    "evidence_id": f"{did}#p{pno}",
                    "page": pno,
                    "text": doc_pages[pno][:2500],
                })
        return {
            "document_id": did,
            "title": self.titles.get(did, ""),
            "center_evidence_id": evidence_id,
            "pages": out_pages,
        }


def rrf_fuse(
    ranked_lists: list[list[dict[str, Any]]],
    k: int = 60,
    top_n: int = 20,
    dedup_key: str = "evidence_id",
) -> list[dict[str, Any]]:
    """
    Reciprocal Rank Fusion across multiple retriever outputs.
    Deduplicates by `dedup_key` (default `evidence_id`, keeping highest-ranked text).
    """
    rrf_scores: dict[str, float] = {}
    best_item: dict[str, dict[str, Any]] = {}
    sources: dict[str, set[str]] = {}

    for rlist in ranked_lists:
        seen_in_list: set[str] = set()
        rank = 0
        for item in rlist:
            key = item.get(dedup_key) or item.get("chunk_id")
            if not key or key in seen_in_list:
                continue
            seen_in_list.add(key)
            rank += 1
            rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (k + rank)
            sources.setdefault(key, set()).add(item.get("retriever", "unknown"))
            if key not in best_item:
                best_item[key] = dict(item)

    ordered = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:top_n]
    fused: list[dict[str, Any]] = []
    for key, score in ordered:
        item = dict(best_item[key])
        item["rrf_score"] = round(score, 6)
        item["retrievers"] = sorted(sources[key])
        fused.append(item)
    return fused


class BPOMRetriever:
    """
    Configurable retriever supporting:
      - mode="dense"           (B2 / A2)
      - mode="bm25"            (A2)
      - mode="hybrid"          (A2)
      - mode="hybrid_rerank"   (B3-B6 / A2)
    """

    def __init__(
        self,
        bm25_strategy: str = "fixed",
        use_dense: bool = True,
        use_reranker: bool = False,
        env_path: Path | None = None,
    ) -> None:
        self.temporal = TemporalRegistry()
        bm25_path = INDEX_DIR / f"bm25_{bm25_strategy}.pkl"
        self.bm25 = LocalBM25Index.load(bm25_path) if bm25_path.exists() else None
        self.qdrant = None
        self.embedder = None
        self.reranker = None

        if use_dense:
            load_dotenv(env_path or (ROOT_DIR / ".env"))
            from qdrant_client import QdrantClient
            from sentence_transformers import SentenceTransformer

            url = os.getenv("QDRANT_URL")
            api_key = os.getenv("QDRANT_API_KEY")
            if not url or not api_key:
                raise RuntimeError("QDRANT_URL / QDRANT_API_KEY missing in .env")
            self.qdrant = QdrantClient(url=url, api_key=api_key, timeout=30)
            self.embedder = SentenceTransformer(EMBEDDING_MODEL)

        if use_reranker:
            from sentence_transformers import CrossEncoder
            self.reranker = CrossEncoder(RERANKER_MODEL)

    def search_dense(
        self,
        query: str,
        top_k: int = 30,
        jenis: str | None = None,
        tahun: str | None = None,
        document_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if self.qdrant is None or self.embedder is None:
            raise RuntimeError("Dense retriever not initialized (set use_dense=True).")
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        must = []
        if jenis:
            must.append(FieldCondition(key="jenis", match=MatchValue(value=jenis)))
        if tahun:
            must.append(FieldCondition(key="tahun", match=MatchValue(value=str(tahun))))
        if document_id:
            must.append(FieldCondition(key="document_id", match=MatchValue(value=document_id)))
        q_filter = Filter(must=must) if must else None

        vec = self.embedder.encode(query, normalize_embeddings=True).tolist()
        resp = self.qdrant.query_points(
            collection_name=QDRANT_COLLECTION,
            query=vec,
            query_filter=q_filter,
            limit=top_k,
            with_payload=True,
        )
        out = []
        for pt in resp.points:
            p = pt.payload or {}
            out.append({
                "chunk_id": f"{p.get('evidence_id')}#c{p.get('chunk_index', 0)}",
                "evidence_id": p.get("evidence_id", ""),
                "document_id": p.get("document_id", ""),
                "page": int(p.get("page", 0)) if str(p.get("page", "")).isdigit() else 0,
                "chunk_index": int(p.get("chunk_index", 0)) if str(p.get("chunk_index", "")).isdigit() else 0,
                "title": p.get("title", ""),
                "jenis": p.get("jenis", ""),
                "nomor": str(p.get("nomor", "")),
                "tahun": str(p.get("tahun", "")),
                "text": p.get("text", ""),
                "score": round(float(pt.score), 6),
                "retriever": "dense",
            })
        return out

    def retrieve(
        self,
        query: str,
        as_of: str | None = None,
        mode: str = "hybrid_rerank",
        top_k: int = 5,
        candidate_k: int = 30,
        rerank_k: int = 20,
        apply_temporal_filter: bool = True,
        jenis: str | None = None,
        tahun: str | None = None,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        """Run retrieval and return hits + latency breakdown for research logging."""
        t0 = time.perf_counter()
        timings: dict[str, float] = {}

        if mode == "dense":
            t_d = time.perf_counter()
            hits = self.search_dense(query, top_k=top_k, jenis=jenis, tahun=tahun, document_id=document_id)
            timings["dense_ms"] = round((time.perf_counter() - t_d) * 1000, 2)
        elif mode == "bm25":
            if self.bm25 is None:
                raise RuntimeError("BM25 index not loaded.")
            t_b = time.perf_counter()
            hits = self.bm25.search(query, top_k=top_k, jenis=jenis, tahun=tahun, document_id=document_id)
            timings["bm25_ms"] = round((time.perf_counter() - t_b) * 1000, 2)
        elif mode in {"hybrid", "hybrid_rerank"}:
            if self.bm25 is None:
                raise RuntimeError("BM25 index not loaded.")
            t_b = time.perf_counter()
            bm25_hits = self.bm25.search(query, top_k=candidate_k, jenis=jenis, tahun=tahun, document_id=document_id)
            timings["bm25_ms"] = round((time.perf_counter() - t_b) * 1000, 2)

            t_d = time.perf_counter()
            dense_hits = self.search_dense(query, top_k=candidate_k, jenis=jenis, tahun=tahun, document_id=document_id)
            timings["dense_ms"] = round((time.perf_counter() - t_d) * 1000, 2)

            hits = rrf_fuse([bm25_hits, dense_hits], k=60, top_n=rerank_k)

            # Optional temporal filter: exclude docs not yet effective on `as_of`
            if as_of and apply_temporal_filter:
                filtered = []
                for h in hits:
                    val = self.temporal.check_temporal_validity(h["document_id"], as_of)
                    h["temporal_status"] = val.get("status_as_of", "UNKNOWN")
                    h["temporal_badge"] = self.temporal.format_context_badge(h["document_id"], as_of)
                    # Keep BERLAKU & TIDAK_BERLAKU (so revoked docs + revoking docs are both visible!),
                    # only drop BELUM_BERLAKU (future leakage relative to as_of).
                    if h["temporal_status"] != "BELUM_BERLAKU":
                        filtered.append(h)
                hits = filtered or hits  # safe fallback if all filtered

            if mode == "hybrid_rerank" and self.reranker is not None and hits:
                t_r = time.perf_counter()
                pairs = [(query, f"{h.get('title', '')}\n{h.get('text', '')}") for h in hits]
                scores = self.reranker.predict(pairs)
                for h, sc in zip(hits, scores):
                    h["rerank_score"] = round(float(sc), 6)
                hits.sort(key=lambda x: x["rerank_score"], reverse=True)
                timings["rerank_ms"] = round((time.perf_counter() - t_r) * 1000, 2)

            hits = hits[:top_k]
        else:
            raise ValueError(f"Unsupported retrieval mode: {mode}")

        # Attach temporal badge if as_of provided (even if not filtered, e.g. for inspection)
        if as_of:
            for h in hits:
                if "temporal_badge" not in h:
                    h["temporal_badge"] = self.temporal.format_context_badge(h["document_id"], as_of)

        timings["total_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return {"query": query, "as_of": as_of, "mode": mode, "timings": timings, "hits": hits}
