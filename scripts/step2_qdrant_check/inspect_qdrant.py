"""Ringkas isi Qdrant Cloud: koleksi, jumlah point, konfigurasi vektor, contoh payload."""
import os
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
c = QdrantClient(url=os.getenv("QDRANT_URL"), api_key=os.getenv("QDRANT_API_KEY"), timeout=30)

for col in c.get_collections().collections:
    info = c.get_collection(col.name)
    print(f"\n=== {col.name} | points={info.points_count}")
    print("dense  :", info.config.params.vectors)
    print("sparse :", info.config.params.sparse_vectors)
    print("indexes:", list((info.payload_schema or {}).keys()))
    pts, _ = c.scroll(col.name, limit=2, with_payload=True)
    for p in pts:
        print(" id", p.id, {k: str(v)[:120] for k, v in p.payload.items()})
