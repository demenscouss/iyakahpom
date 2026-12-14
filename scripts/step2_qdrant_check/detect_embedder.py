"""
Identifikasi model embedding 384-dimensi yang digunakan di koleksi Qdrant bpom_regulations.
Menguji kesamaan cosine antara vektor tersimpan di Qdrant dan hasil encoding beberapa kandidat model 384-dim.
"""
import os
from pathlib import Path
import numpy as np
from dotenv import load_dotenv
from qdrant_client import QdrantClient

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
c = QdrantClient(url=os.getenv("QDRANT_URL"), api_key=os.getenv("QDRANT_API_KEY"), timeout=30)

pts, _ = c.scroll("bpom_regulations", limit=5, with_payload=True, with_vectors=True)
if not pts:
    print("Koleksi kosong!")
    exit(1)

sample_texts = [p.payload["text"] for p in pts]
stored_vecs = np.array([p.vector for p in pts])

print(f"Mengambil {len(pts)} sample chunk dari Qdrant.")
for i, p in enumerate(pts[:2]):
    print(f"  Sample {i}: len={len(p.payload['text'])} chars | evidence_id={p.payload.get('evidence_id')} | chunk_idx={p.payload.get('chunk_index')}")

candidates = [
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "intfloat/multilingual-e5-small",
    "sentence-transformers/all-MiniLM-L6-v2",
    "BAAI/bge-small-en-v1.5",
]

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    print("\n[!] sentence-transformers belum terinstall di env ini. Install dengan: pip install sentence-transformers")
    exit(1)

def cos_sim(a, b):
    a_norm = a / np.linalg.norm(a, axis=1, keepdims=True)
    b_norm = b / np.linalg.norm(b, axis=1, keepdims=True)
    return np.mean(np.sum(a_norm * b_norm, axis=1))

results = []
print("\nMenguji kandidat model 384-dim:")
for model_name in candidates:
    try:
        model = SentenceTransformer(model_name)
        emb_plain = model.encode(sample_texts, normalize_embeddings=True, show_progress_bar=False)
        sim_plain = cos_sim(stored_vecs, emb_plain)
        results.append((f"{model_name} (plain)", sim_plain))

        if "e5" in model_name:
            emb_pass = model.encode(["passage: " + t for t in sample_texts], normalize_embeddings=True, show_progress_bar=False)
            sim_pass = cos_sim(stored_vecs, emb_pass)
            results.append((f"{model_name} (passage:)", sim_pass))

        # Test juga format title + text (sering dipakai saat indexing RAG)
        titled_texts = [f"{p.payload.get('title', '')}\n{p.payload['text']}" for p in pts]
        emb_title = model.encode(titled_texts, normalize_embeddings=True, show_progress_bar=False)
        sim_title = cos_sim(stored_vecs, emb_title)
        results.append((f"{model_name} (title+text)", sim_title))
        if "e5" in model_name:
            emb_epass = model.encode(["passage: " + t for t in titled_texts], normalize_embeddings=True, show_progress_bar=False)
            results.append((f"{model_name} (passage: title+text)", cos_sim(stored_vecs, emb_epass)))
    except Exception as e:
        results.append((model_name, f"GAGAL ({e})"))

print("\n" + "=" * 65)
print("RINGKASAN HASIL DETEKSI EMBEDDER:")
print("=" * 65)
for name, score in results:
    if isinstance(score, float):
        mark = "  <-- COCOK!" if score > 0.98 else ""
        print(f"  {score:.6f} | {name}{mark}")
    else:
        print(f"  {score} | {name}")
