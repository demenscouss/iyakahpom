"""
Streamlit Demo UI for BPOMCheck Temporal Fact-Checking.
Run locally:
  1. uvicorn api.main:app --port 8000
  2. streamlit run ui/app.py
"""

from __future__ import annotations

import httpx
import streamlit as st

st.set_page_config(page_title="BPOMCheck — Temporal Fact-Checking", page_icon="🧪", layout="wide")

st.title("🧪 BPOMCheck — Temporal Fact-Checking Regulasi BPOM")
st.caption("Fokus Tema: Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik | Corpus: 300 Dokumen JDIH BPOM")

API_URL = st.sidebar.text_input("FastAPI Endpoint", "http://127.0.0.1:8000")
mode = st.sidebar.selectbox("Mode Retrieval", ["hybrid", "bm25", "dense"], index=0)
top_k = st.sidebar.slider("Jumlah Bukti (Top-K)", min_value=1, max_value=10, value=5)

st.sidebar.markdown("---")
st.sidebar.markdown("**Contoh Klaim Uji:**")
if st.sidebar.button("Contoh 1: Suplemen Kesehatan 32/2022 (as_of 2026-12-01)"):
    st.session_state["claim"] = "Pada tanggal 2026-12-01, Peraturan BPOM Nomor 32 Tahun 2022 tentang Registrasi Suplemen Kesehatan masih berlaku aktif."
    st.session_state["as_of"] = "2026-12-01"
if st.sidebar.button("Contoh 2: Suplemen Kesehatan 32/2022 (as_of 2024-01-15)"):
    st.session_state["claim"] = "Pada tanggal 2024-01-15, Peraturan BPOM Nomor 32 Tahun 2022 tentang Registrasi Suplemen Kesehatan masih berlaku aktif."
    st.session_state["as_of"] = "2024-01-15"

col1, col2 = st.columns([3, 1])
with col1:
    claim = st.text_area(
        "Klaim Regulasi BPOM",
        value=st.session_state.get(
            "claim",
            "Pada tanggal 2026-12-01, Peraturan BPOM Nomor 32 Tahun 2022 tentang Kriteria dan Tata Laksana Registrasi Suplemen Kesehatan masih berlaku aktif.",
        ),
        height=90,
    )
with col2:
    as_of = st.text_input("Tanggal Acuan (`as_of`)", value=st.session_state.get("as_of", "2026-12-01"))

if st.button("Periksa Klaim", type="primary"):
    with st.spinner("Mengambil bukti & mengecek validitas temporal..."):
        try:
            resp = httpx.post(
                f"{API_URL}/check",
                json={"claim": claim, "as_of": as_of, "mode": mode, "top_k": top_k},
                timeout=30.0,
            )
            resp.raise_for_status()
            data = resp.json()

            st.subheader(f"Putusan: `{data['verdict_preview']}`")
            st.info(data["rationale"])

            c1, c2, c3 = st.columns(3)
            c1.metric("Request ID", data["request_id"])
            c2.metric("Mode", data["mode"])
            c3.metric("Total Latency", f"{data['trace']['api_total_ms']} ms")

            st.markdown("### Bukti & Status Temporal Teratas")
            for idx, ev in enumerate(data["evidences"], 1):
                with st.expander(f"#{idx} {ev['evidence_id']} — {ev['title'][:85]}", expanded=(idx == 1)):
                    st.markdown(f"**Status Temporal:** `{ev['temporal_badge']}`")
                    st.write(ev["text"])

            with st.expander("Lihat Trace JSON Lengkap"):
                st.json(data["trace"])
        except Exception as exc:
            st.error(f"Gagal terhubung ke FastAPI ({API_URL}): {exc}")
            st.caption("Jalankan server terlebih dahulu: `uvicorn api.main:app --port 8000`")
