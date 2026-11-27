"""Chunk extracted BPOM corpus (including OCR text) and upload vectors to Qdrant Cloud.

Reads credentials from .env (CLUSTER_ENDPOINT_QDRANT, API_KEY_QDRANT) and
corpus pages from data/manifests/documents.jsonl.
"""
import argparse
import json
import os
import re
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PayloadSchemaType, PointStruct, VectorParams

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "data" / "manifests" / "documents.jsonl"
DEFAULT_COLLECTION = "bpom_regulations"
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def clean_text(text: str) -> str:
    """Collapse excessive PDF layout whitespace into single spaces."""
    return re.sub(r"\s+", " ", text or "").strip()


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> list[str]:
    """Split text into overlapping chunks along word boundaries."""
    text = clean_text(text)
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    step_back = max(0, min(overlap, chunk_size // 2))
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            # Prefer breaking at a sentence or word boundary near the end
            split_at = text.rfind(". ", start + chunk_size // 2, end)
            if split_at != -1:
                end = split_at + 1
            else:
                space_at = text.rfind(" ", start + chunk_size // 2, end)
                if space_at != -1:
                    end = space_at
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        next_start = end - step_back
        if next_start <= start:
            next_start = end
        start = next_start
    return chunks


def build_points_data(corpus_path: Path, chunk_size: int, overlap: int) -> list[dict]:
    """Load documents.jsonl and build chunk records with page & document metadata."""
    records: list[dict] = []
    with corpus_path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            doc = json.loads(line)
            doc_id = doc["document_id"]
            meta = doc.get("metadata", {})
            base_payload = {
                "document_id": doc_id,
                "title": meta.get("title", ""),
                "jenis": meta.get("jenis", ""),
                "nomor": meta.get("nomor", ""),
                "tahun": meta.get("tahun", ""),
                "status_portal": meta.get("status_portal", ""),
                "tanggal_disahkan": meta.get("tanggal_disahkan", ""),
                "tanggal_diundangkan": meta.get("tanggal_diundangkan", ""),
                "detail_url": meta.get("detail_url", ""),
                "pdf_url": meta.get("pdf_url", ""),
                "sha256": meta.get("sha256", ""),
            }
            for page_obj in doc.get("pages", []):
                page_num = int(page_obj["page"])
                page_chunks = chunk_text(page_obj.get("text", ""), chunk_size, overlap)
                for idx, text in enumerate(page_chunks):
                    point_id = str(
                        uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}_p{page_num}_c{idx}")
                    )
                    payload = {
                        **base_payload,
                        "evidence_id": f"{doc_id}#p{page_num}",
                        "page": page_num,
                        "chunk_index": idx,
                        "text": text,
                    }
                    records.append({"id": point_id, "payload": payload})
    return records


def ensure_collection(
    client: QdrantClient, collection: str, vector_size: int, recreate: bool
) -> None:
    """Create or recreate the Qdrant collection and payload indexes."""
    exists = client.collection_exists(collection)
    if exists and recreate:
        client.delete_collection(collection)
        exists = False

    if not exists:
        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )
        for field in ("document_id", "tahun", "jenis", "evidence_id"):
            client.create_payload_index(
                collection_name=collection,
                field_name=field,
                field_schema=PayloadSchemaType.KEYWORD,
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload BPOM corpus to Qdrant Cloud")
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--chunk-size", type=int, default=1000)
    parser.add_argument("--overlap", type=int, default=200)
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--start", type=int, default=0, help="Resume from chunk index")
    parser.add_argument("--recreate", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    url = os.getenv("CLUSTER_ENDPOINT_QDRANT", "").strip()
    api_key = os.getenv("API_KEY_QDRANT", "").strip()
    if not url or not api_key:
        raise SystemExit("CLUSTER_ENDPOINT_QDRANT / API_KEY_QDRANT not found in .env")
    if not CORPUS_PATH.exists():
        raise SystemExit(f"Corpus file not found: {CORPUS_PATH}")

    print(f"Loading and chunking {CORPUS_PATH} ...", flush=True)
    records = build_points_data(CORPUS_PATH, args.chunk_size, args.overlap)
    print(f"Total chunks ready: {len(records)}", flush=True)
    if args.dry_run:
        return

    print(f"Loading FastEmbed model: {args.model} ...", flush=True)
    embedder = TextEmbedding(model_name=args.model)
    sample_vec = next(embedder.embed(["test"]))
    vector_size = len(sample_vec)

    client = QdrantClient(url=url, api_key=api_key, timeout=120)
    ensure_collection(client, args.collection, vector_size, args.recreate)
    print(
        f"Collection '{args.collection}' ready (dim={vector_size}). Uploading from {args.start} ...",
        flush=True,
    )

    total = len(records)
    for start in range(args.start, total, args.batch_size):
        batch = records[start : start + args.batch_size]
        texts = [item["payload"]["text"] for item in batch]
        vectors = list(embedder.embed(texts, batch_size=32))
        points = [
            PointStruct(id=item["id"], vector=vec.tolist(), payload=item["payload"])
            for item, vec in zip(batch, vectors)
        ]
        for attempt in range(5):
            try:
                client.upsert(collection_name=args.collection, points=points, wait=True)
                break
            except Exception as exc:
                if attempt == 4:
                    raise
                wait_sec = 2 ** attempt
                print(
                    f"  Retry {attempt + 1}/5 at {start} after error: {exc} (sleep {wait_sec}s)",
                    flush=True,
                )
                time.sleep(wait_sec)
        done = min(start + len(batch), total)
        if done % 1000 == 0 or done == total:
            print(f"  Uploaded {done}/{total} chunks ({done * 100 // total}%)", flush=True)

    info = client.get_collection(args.collection)
    print(f"DONE. Qdrant '{args.collection}' points_count={info.points_count}", flush=True)


if __name__ == "__main__":
    main()
