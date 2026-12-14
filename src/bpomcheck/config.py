"""Central configuration and uniform output contract for B0-B6."""

from __future__ import annotations

from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
MANIFEST_DIR = DATA_DIR / "manifests"
INDEX_DIR = DATA_DIR / "indexes"
BENCHMARK_DIR = ROOT_DIR / "benchmark"
RUNS_DIR = ROOT_DIR / "runs"
PROMPTS_DIR = ROOT_DIR / "prompts"

DOCS_JSONL = MANIFEST_DIR / "documents.jsonl"
VALIDITY_CSV = MANIFEST_DIR / "validity.csv"
FOCUS_DOCS_CSV = MANIFEST_DIR / "focus_theme_docs.csv"
CORPUS_MANIFEST = MANIFEST_DIR / "corpus_manifest_v1.json"

# Locked Model & Collection Identifiers (B0-B6)
BASE_GENERATOR_MODEL = "Qwen/Qwen2.5-3B-Instruct"
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
QDRANT_COLLECTION = "bpom_regulations"
FOCUS_THEME_NAME = "Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik"

VerdictType = Literal["SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"]


class EvidenceItem(BaseModel):
    evidence_id: str = Field(..., description="Page-level ID e.g. BPOM_xxx#p4")
    quote: str = Field(..., description="Short verbatim quote from the passage")


class FactCheckOutput(BaseModel):
    """Uniform output contract enforced across all configurations B0-B6."""

    query_id: str
    as_of: str = Field(..., description="ISO date YYYY-MM-DD")
    verdict: VerdictType
    claim_decomposition: list[str] = Field(default_factory=list)
    evidence_for: list[EvidenceItem] = Field(default_factory=list)
    evidence_against: list[EvidenceItem] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    rationale: str = ""
    abstained: bool = False
    abstain_reason: str | None = None
