"""
Three-variant Chunking Module for Ablation A1:
  1. fixed        : Fixed character window with overlap (mirrors Qdrant baseline)
  2. heading      : Pasal / BAB / Lampiran heading-aware chunking
  3. hierarchical : Parent (BAB/Pasal header context) + Child (Ayat/paragraph) chunking

All variants preserve page-level `evidence_id` (e.g. `BPOM_xxx#p12`) so a single
locked page-level Qrels set can fairly evaluate all three strategies in A1.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterator, Literal

from .config import DOCS_JSONL

ChunkStrategy = Literal["fixed", "heading", "hierarchical"]

HEADING_SPLIT_RE = re.compile(
    r"(?=(?:^|\n)\s*(?:BAB\s+[IVXLC]+|Bagian\s+Ke\w+|Pasal\s+\d+[A-Z]?|LAMPIRAN\s+[IVXLC0-9]*)\b)",
    flags=re.MULTILINE,
)
AYAT_SPLIT_RE = re.compile(r"(?=(?:^|\n)\s*\(\d+\)\s+)", flags=re.MULTILINE)


def normalize_ws(text: str) -> str:
    return re.sub(r"[ \t]+", " ", (text or "").replace("\r\n", "\n")).strip()


def chunk_fixed(
    text: str, chunk_size: int = 1000, overlap: int = 150
) -> list[dict[str, str]]:
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return []
    chunks = []
    start = 0
    step = max(1, chunk_size - overlap)
    while start < len(clean):
        piece = clean[start : start + chunk_size].strip()
        if piece:
            chunks.append({"text": piece, "section_heading": ""})
        if start + chunk_size >= len(clean):
            break
        start += step
    return chunks


def chunk_heading(
    text: str, max_chars: int = 1400, overlap: int = 150
) -> list[dict[str, str]]:
    clean = normalize_ws(text)
    if not clean:
        return []
    segments = [s.strip() for s in HEADING_SPLIT_RE.split(clean) if s.strip()]
    chunks: list[dict[str, str]] = []
    for seg in segments:
        first_line = seg.split("\n", 1)[0][:120].strip()
        if len(seg) <= max_chars:
            chunks.append({"text": seg, "section_heading": first_line})
        else:
            for sub in chunk_fixed(seg, chunk_size=max_chars, overlap=overlap):
                chunks.append({"text": sub["text"], "section_heading": first_line})
    return chunks


def chunk_hierarchical(
    text: str, max_child_chars: int = 650, overlap: int = 100
) -> list[dict[str, str]]:
    """
    Parent-child chunking:
      - Parent = BAB/Pasal section
      - Child  = Ayat `(1)`, `(2)`, ... prefixed with parent heading for retrieval clarity
    """
    clean = normalize_ws(text)
    if not clean:
        return []
    parents = [s.strip() for s in HEADING_SPLIT_RE.split(clean) if s.strip()]
    chunks: list[dict[str, str]] = []
    for parent in parents:
        header = parent.split("\n", 1)[0][:120].strip()
        children = [c.strip() for c in AYAT_SPLIT_RE.split(parent) if c.strip()]
        for child in children:
            body = child if child.startswith(header) else f"{header}\n{child}"
            if len(body) <= max_child_chars:
                chunks.append({
                    "text": body,
                    "section_heading": header,
                    "parent_text": parent[:1800],
                })
            else:
                for sub in chunk_fixed(child, chunk_size=max_child_chars, overlap=overlap):
                    chunks.append({
                        "text": f"{header}\n{sub['text']}",
                        "section_heading": header,
                        "parent_text": parent[:1800],
                    })
    return chunks


def iter_chunks(
    strategy: ChunkStrategy = "fixed",
    docs_path: Path = DOCS_JSONL,
    doc_ids_filter: set[str] | None = None,
) -> Iterator[dict[str, Any]]:
    """Stream chunk dictionaries from documents.jsonl with stable IDs."""
    with docs_path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            doc = json.loads(line)
            did = doc["document_id"]
            if doc_ids_filter is not None and did not in doc_ids_filter:
                continue
            meta = doc["metadata"]
            for p in doc.get("pages", []):
                page_num = p.get("page")
                raw_text = p.get("text", "")
                if not raw_text or len(raw_text.strip()) < 20:
                    continue

                if strategy == "fixed":
                    pieces = chunk_fixed(raw_text)
                elif strategy == "heading":
                    pieces = chunk_heading(raw_text)
                elif strategy == "hierarchical":
                    pieces = chunk_hierarchical(raw_text)
                else:
                    raise ValueError(f"Unknown chunk strategy: {strategy}")

                evidence_id = f"{did}#p{page_num}"
                for idx, piece in enumerate(pieces):
                    rec: dict[str, Any] = {
                        "chunk_id": f"{evidence_id}#c{idx}",
                        "evidence_id": evidence_id,
                        "document_id": did,
                        "page": page_num,
                        "chunk_index": idx,
                        "strategy": strategy,
                        "title": meta.get("title", ""),
                        "jenis": meta.get("jenis", ""),
                        "nomor": str(meta.get("nomor", "")),
                        "tahun": str(meta.get("tahun", "")),
                        "section_heading": piece.get("section_heading", ""),
                        "text": piece["text"],
                    }
                    if "parent_text" in piece:
                        rec["parent_text"] = piece["parent_text"]
                    yield rec
