"""
BPOMCheck Streamlit UI — Botanical-Regulatory Editorial Design (2026).
Fokus: Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT_DIR / "runs"
API_URL = os.getenv("BPOMCHECK_API_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="BPOMCheck — Verifikasi Regulasi BPOM",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# 2026 Botanical-Regulatory Editorial Palette:
# Linen #FAF9F6 | Paper #FFFFFF | Hairline #E5E1D8 | Forest #1B3B32 | Sage #4B6E61 | Amber #8A5E24 | Terracotta #8C352B
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

      /* Hide Streamlit chrome clutter */
      #MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }
      .stDeployButton { display: none; }

      html, body, .stApp {
        background-color: #F4F3EE;
        background-image:
          radial-gradient(at 8% 12%, rgba(75, 110, 97, 0.11) 0px, transparent 42%),
          radial-gradient(at 92% 18%, rgba(196, 174, 138, 0.14) 0px, transparent 44%),
          radial-gradient(at 78% 90%, rgba(46, 111, 87, 0.08) 0px, transparent 46%),
          radial-gradient(rgba(27, 59, 50, 0.045) 1px, transparent 1px);
        background-size: 100% 100%, 100% 100%, 100% 100%, 24px 24px;
        background-attachment: fixed;
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
        color: #1F2623;
      }
      .block-container {
        max-width: 1400px;
        padding: 1.5rem 2.2rem 2rem 2.2rem !important;
      }

      /* Rich Botanical Header with subtle geometric watermark */
      .brand-wrap {
        background: linear-gradient(125deg, #16332B 0%, #1F453A 62%, #295649 100%);
        border: 1px solid #16332B;
        border-radius: 10px;
        padding: 1.15rem 1.65rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 1.5rem;
        margin-bottom: 1.15rem;
        color: #FAF9F6;
        box-shadow: 0 6px 20px rgba(22, 51, 43, 0.12);
      }
      .brand-eyebrow {
        font-size: 0.68rem;
        font-weight: 600;
        letter-spacing: 0.13em;
        text-transform: uppercase;
        color: #B9D4C9;
        margin-bottom: 0.2rem;
      }
      .brand-title {
        font-family: 'Newsreader', Georgia, serif;
        font-size: 1.95rem;
        font-weight: 600;
        color: #FFFFFF;
        letter-spacing: -0.02em;
        line-height: 1.08;
        margin: 0;
      }
      .brand-desc {
        font-size: 0.86rem;
        color: rgba(250, 249, 246, 0.86);
        margin: 0.3rem 0 0 0;
        line-height: 1.45;
      }
      .brand-status {
        text-align: right;
        font-size: 0.8rem;
        color: rgba(250, 249, 246, 0.9);
        line-height: 1.6;
        white-space: nowrap;
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 8px;
        padding: 0.55rem 0.9rem;
      }
      .dot-ok { background-color: #6EE7B7; }
      .dot-off { background-color: #FCA5A5; }
      /* Visual Verdict Header with SVG Icon */
      .verdict-head {
        display: flex;
        align-items: center;
        gap: 0.85rem;
      }
      .v-icon {
        width: 40px;
        height: 40px;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
      }
      .vi-sup { background: #E4F2EC; color: #1E6B52; }
      .vi-ref { background: #F9E6E3; color: #8C352B; }
      .vi-nei { background: #FBF1DF; color: #8A5E24; }
      /* Visual Lifetime Timeline Bar */
      .life-bar-wrap {
        margin-top: 1rem;
        padding-top: 0.9rem;
        border-top: 1px solid #ECE8DF;
      }
      .life-track {
        position: relative;
        height: 6px;
        border-radius: 99px;
        background: #E5E1D8;
        margin: 0.7rem 0 0.45rem 0;
      }
      .life-seg-active {
        position: absolute;
        left: 0;
        top: 0;
        height: 100%;
        border-radius: 99px;
        background: #2E6F57;
      }
      .life-seg-revoked {
        position: absolute;
        top: 0;
        height: 100%;
        border-radius: 0 99px 99px 0;
        background: #B85245;
      }
      .life-dot {
        position: absolute;
        top: 50%;
        transform: translate(-50%, -50%);
        width: 13px;
        height: 13px;
        border-radius: 50%;
        border: 2.5px solid #FFFFFF;
        box-shadow: 0 1px 4px rgba(0,0,0,0.22);
      }
      .life-labels {
        display: flex;
        justify-content: space-between;
        font-size: 0.74rem;
        color: #5D6863;
      }
      .topic-icon {
        width: 30px;
        height: 30px;
        border-radius: 6px;
        background: #E8F0EC;
        color: #1B3B32;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        margin-right: 0.65rem;
        flex-shrink: 0;
      }
      .topic-row {
        display: flex;
        align-items: flex-start;
      }

      /* Tabs — force botanical pine, remove Streamlit default red */
      div[data-baseweb="tab-list"] {
        gap: 1.5rem;
        border-bottom: 1px solid #DCD7CC !important;
        margin-bottom: 1.15rem;
      }
      button[data-baseweb="tab"],
      button[data-baseweb="tab"] p {
        font-family: 'Plus Jakarta Sans', sans-serif !important;
        font-size: 0.9rem !important;
        font-weight: 500 !important;
        color: #6B7671 !important;
        background: transparent !important;
      }
      button[data-baseweb="tab"][aria-selected="true"],
      button[data-baseweb="tab"][aria-selected="true"] p {
        color: #1B3B32 !important;
        font-weight: 700 !important;
      }
      div[data-baseweb="tab-highlight"] {
        background-color: #1B3B32 !important;
        height: 2.5px !important;
      }
      div[data-baseweb="tab-border"] {
        background-color: transparent !important;
      }

      /* Form controls */
      .stTextArea textarea, .stSelectbox > div > div, .stDateInput input {
        background-color: #FFFFFF !important;
        border: 1px solid #D8D3C8 !important;
        border-radius: 6px !important;
        color: #1F2623 !important;
        font-size: 0.91rem !important;
      }
      .stTextArea textarea:focus {
        border-color: #1B3B32 !important;
        box-shadow: 0 0 0 1px #1B3B32 !important;
      }
      .stButton > button[kind="primary"] {
        background-color: #1B3B32 !important;
        color: #FAF9F6 !important;
        border: none !important;
        border-radius: 6px !important;
        font-weight: 600 !important;
        font-size: 0.92rem !important;
        padding: 0.62rem 1.25rem !important;
        letter-spacing: 0.01em;
        transition: background-color 0.15s ease;
      }
      .stButton > button[kind="primary"]:hover {
        background-color: #264F43 !important;
      }

      /* Cards & Surfaces */
      .panel {
        background: #FFFFFF;
        border: 1px solid #E5E1D8;
        border-radius: 8px;
        padding: 1.35rem 1.5rem;
        margin-bottom: 1.1rem;
      }
      .panel-sup { border-top: 3px solid #2E6F57; }
      .panel-ref { border-top: 3px solid #8C352B; }
      .panel-nei { border-top: 3px solid #9A6B29; }

      .verdict-eyebrow {
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.09em;
        text-transform: uppercase;
        color: #6B7671;
        margin-bottom: 0.25rem;
      }
      .verdict-title {
        font-family: 'Newsreader', Georgia, serif;
        font-size: 1.65rem;
        font-weight: 600;
        margin: 0;
        line-height: 1.2;
      }
      .t-sup { color: #225A45; }
      .t-ref { color: #8C352B; }
      .t-nei { color: #8A5E24; }
      .verdict-tag {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 0.76rem;
        font-weight: 500;
        color: #6B7671;
        margin-left: 0.5rem;
        vertical-align: middle;
      }
      .verdict-body {
        font-size: 0.94rem;
        color: #36403C;
        line-height: 1.6;
        margin: 0.7rem 0 0 0;
      }

      /* Temporal timeline strip */
      .timeline-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 1rem;
        margin-top: 1.1rem;
        padding-top: 1rem;
        border-top: 1px solid #ECE8DF;
      }
      .tl-label {
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #6B7671;
      }
      .tl-value {
        font-size: 0.95rem;
        font-weight: 600;
        color: #1F2623;
        margin-top: 0.15rem;
      }

      /* Section titles */
      .sec-title {
        font-family: 'Newsreader', Georgia, serif;
        font-size: 1.12rem;
        font-weight: 600;
        color: #1B3B32;
        margin: 1.4rem 0 0.65rem 0;
      }
      .sec-note {
        font-size: 0.84rem;
        color: #5D6863;
        margin: -0.45rem 0 0.8rem 0;
        line-height: 1.45;
      }

      /* Relation & evidence rows */
      .rel-card {
        background: #F4F2EC;
        border: 1px solid #E5E1D8;
        border-radius: 6px;
        padding: 0.8rem 1rem;
        margin-bottom: 0.55rem;
        font-size: 0.87rem;
        line-height: 1.48;
      }
      .rel-kind {
        font-size: 0.71rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.07em;
        color: #4B6E61;
        display: block;
        margin-bottom: 0.15rem;
      }
      .ev-item {
        background: #FFFFFF;
        border: 1px solid #E5E1D8;
        border-left: 3px solid #C5BEB0;
        border-radius: 6px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.6rem;
      }
      .ev-top {
        display: flex;
        justify-content: space-between;
        gap: 0.5rem;
        font-size: 0.76rem;
        color: #55605B;
        margin-bottom: 0.25rem;
      }
      .ev-code {
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        color: #1B3B32;
        font-weight: 600;
      }
      .ev-title {
        font-size: 0.88rem;
        font-weight: 600;
        color: #1F2623;
        margin: 0 0 0.25rem 0;
        line-height: 1.38;
      }
      .ev-text {
        font-size: 0.84rem;
        color: #4B5551;
        line-height: 1.52;
        margin: 0;
      }

      /* KPI row */
      .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 0.9rem;
        margin-bottom: 1.4rem;
      }
      .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E5E1D8;
        border-radius: 8px;
        padding: 1rem 1.15rem;
      }
      .kpi-label {
        font-size: 0.73rem;
        color: #6B7671;
        text-transform: uppercase;
        letter-spacing: 0.06em;
      }
      .kpi-val {
        font-family: 'Newsreader', Georgia, serif;
        font-size: 1.7rem;
        font-weight: 600;
        color: #1B3B32;
        margin: 0.2rem 0 0.1rem 0;
        line-height: 1.1;
      }
      .kpi-sub {
        font-size: 0.78rem;
        color: #5D6863;
      }

      /* Clean horizontal metric bars */
      .bar-card {
        background: #FFFFFF;
        border: 1px solid #E5E1D8;
        border-radius: 8px;
        padding: 1.1rem 1.3rem;
        margin-bottom: 1rem;
      }
      .bar-row {
        display: grid;
        grid-template-columns: 185px 1fr 56px;
        align-items: center;
        gap: 0.75rem;
        margin: 0.5rem 0;
        font-size: 0.84rem;
      }
      .bar-track {
        background: #ECE8DF;
        border-radius: 3px;
        height: 10px;
        overflow: hidden;
      }
      .bar-fill {
        background: #1B3B32;
        height: 100%;
        border-radius: 3px;
      }
      .bar-fill-sage { background: #4B6E61; }
      .bar-num {
        text-align: right;
        font-weight: 600;
        color: #1B3B32;
        font-variant-numeric: tabular-nums;
      }

      .helper-card {
        background: #F4F2EC;
        border: 1px solid #E5E1D8;
        border-radius: 8px;
        padding: 1.25rem 1.4rem;
        color: #3E4843;
        font-size: 0.9rem;
        line-height: 1.65;
      }
      .topic-strip {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.7rem;
        margin-top: 1rem;
      }
      .topic-item {
        background: #FFFFFF;
        border: 1px solid #E5E1D8;
        border-radius: 6px;
        padding: 0.7rem 0.85rem;
      }
      .topic-item b { display: block; font-size: 0.82rem; color: #1B3B32; margin-bottom: 0.15rem; }
      .topic-item span { font-size: 0.76rem; color: #5D6863; line-height: 1.35; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _load_json(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _check_health() -> dict[str, Any] | None:
    try:
        r = requests.get(f"{API_URL}/health", timeout=2.0)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def _friendly_verdict(verdict: str) -> tuple[str, str, str]:
    if verdict == "SUPPORTED":
        return "Terbukti Berlaku", "panel-sup", "t-sup"
    if verdict == "REFUTED":
        return "Tidak Berlaku / Bertentangan", "panel-ref", "t-ref"
    return "Bukti Belum Mencukupi", "panel-nei", "t-nei"


def _friendly_status(status: str) -> str:
    return {
        "BERLAKU": "Masih Berlaku",
        "BELUM_BERLAKU": "Belum Berlaku",
        "TIDAK_BERLAKU": "Sudah Dicabut",
        "TIDAK_BERLAKU_TANGGAL_TIDAK_TERTAUT": "Tidak Berlaku",
    }.get(status, "Belum Teridentifikasi")


def _friendly_badge(badge: str) -> str:
    if "TIDAK BERLAKU" in badge:
        return "Sudah dicabut"
    if "BELUM BERLAKU" in badge:
        return "Belum efektif"
    if "BERLAKU" in badge:
        return "Aktif berlaku"
    return "Status umum"


health = _check_health()
dot_cls = "dot-ok" if health else "dot-off"
sys_label = "Layanan aktif" if health else "Layanan belum dijalankan"
corpus_label = (
    f"{health.get('total_docs_in_registry')} peraturan ({health.get('focus_theme_docs')} fokus utama)"
    if health
    else "300 peraturan (57 fokus utama)"
)

st.markdown(
    f"""
    <div class="brand-wrap">
      <div>
        <div class="brand-eyebrow">Sistem Verifikasi Regulasi Lintas Waktu</div>
        <h1 class="brand-title">BPOMCheck</h1>
        <p class="brand-desc">
          Membantu memastikan apakah sebuah pernyataan mengenai peraturan <b>Obat Bahan Alam</b>,
          <b>Suplemen Kesehatan</b>, dan <b>Kosmetik</b> masih berlaku atau sudah dicabut pada tanggal tertentu.
        </p>
      </div>
      <div class="brand-status">
        <div><span class="status-dot {dot_cls}"></span><b>{sys_label}</b></div>
        <div>{corpus_label}</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if "history" not in st.session_state:
    st.session_state["history"] = []

tab_check, tab_eval = st.tabs(["Periksa Klaim", "Ringkasan Penelitian"])

with tab_check:
    examples = {
        "Tulis pernyataan sendiri...": ("", date(2026, 12, 3)),
        "[Obat Bahan Alam] PerBPOM 18/2026 Registrasi Obat Bahan Alam (2026-12-03)": (
            "Pada tanggal 2026-12-03, Peraturan Badan Pengawas Obat dan Makanan Nomor 18 Tahun 2026 tentang Kriteria dan Tata Laksana Registrasi Obat Bahan Alam berlaku aktif.",
            date(2026, 12, 3),
        ),
        "[Obat Bahan Alam] PerBPOM 25/2023 dicek setelah dicabut (2026-11-23)": (
            "Pada tanggal 2026-11-23, Peraturan Badan Pengawas Obat dan Makanan Nomor 25 Tahun 2023 tentang Registrasi Obat Bahan Alam masih berlaku aktif.",
            date(2026, 11, 23),
        ),
        "[Suplemen Kesehatan] PerBPOM 32/2022 dicek setelah dicabut (2026-11-23)": (
            "Pada tanggal 2026-11-23, Peraturan Badan Pengawas Obat dan Makanan Nomor 32 Tahun 2022 masih berlaku aktif dan belum dicabut.",
            date(2026, 11, 23),
        ),
        "[Suplemen Kesehatan] PerBPOM 32/2022 dicek saat masih aktif (2024-01-15)": (
            "Pada tanggal 2024-01-15, Peraturan Badan Pengawas Obat dan Makanan Nomor 32 Tahun 2022 masih berlaku aktif dan belum dicabut.",
            date(2024, 1, 15),
        ),
        "[Suplemen Kesehatan] PerBPOM 19/2026 terbaru (2026-12-03)": (
            "Pada tanggal 2026-12-03, Peraturan Badan Pengawas Obat dan Makanan Nomor 19 Tahun 2026 tentang Kriteria dan Tata Laksana Registrasi Suplemen Kesehatan berlaku aktif.",
            date(2026, 12, 3),
        ),
        "[Kosmetik] PerBPOM 20/2026 Notifikasi Kosmetik terbaru (2026-12-03)": (
            "Pada tanggal 2026-12-03, Peraturan Badan Pengawas Obat dan Makanan Nomor 20 Tahun 2026 tentang Tata Cara Pengajuan Notifikasi Kosmetik berlaku efektif.",
            date(2026, 12, 3),
        ),
        "[Kosmetik] PerBPOM 8/2026 Sertifikasi CPKB (2026-06-01)": (
            "Pada tanggal 2026-06-01, Peraturan Badan Pengawas Obat dan Makanan Nomor 8 Tahun 2026 tentang Sertifikasi Cara Pembuatan Kosmetik yang Baik sudah berlaku efektif.",
            date(2026, 6, 1),
        ),
        "[Kosmetik] KepKa BPOM 479/2023 dicek setelah dicabut (2025-12-31)": (
            "Pada tanggal 2025-12-31, Keputusan Kepala Badan Pengawas Obat dan Makanan Nomor 479 Tahun 2023 tentang Perubahan Bahan yang Diizinkan dalam Kosmetik masih berlaku aktif.",
            date(2025, 12, 31),
        ),
        "[Uji Abstain] Klaim di luar peraturan BPOM": (
            "BPOM mewajibkan setiap kemasan suplemen kesehatan mencantumkan kode QR DJP Online.",
            date(2026, 4, 1),
        ),
    }

    col_form, col_mid, col_ev = st.columns([0.95, 1.15, 1.1], gap="medium")
    with col_form:
        ex_key = st.selectbox("Contoh pernyataan", list(examples.keys()))
        ex_claim, ex_date = examples[ex_key]

        claim = st.text_area(
            "Pernyataan yang ingin diperiksa",
            value=ex_claim,
            height=115,
            placeholder="Contoh: Peraturan BPOM Nomor 32 Tahun 2022 masih berlaku aktif untuk registrasi suplemen kesehatan.",
        )
        c1, c2 = st.columns(2)
        with c1:
            as_of_val = st.date_input("Per tanggal", value=ex_date)
        with c2:
            mode_val = st.selectbox(
                "Metode pemeriksaan",
                ["b5_best", "b6_guarded", "retrieval_fallback"],
                format_func=lambda x: {
                    "b5_best": "B5 — Rekomendasi (QLoRA)",
                    "b6_guarded": "B6 — Agen Terkendali",
                    "retrieval_fallback": "Pencarian + Cek Tanggal",
                }[x],
            )
        submit = st.button("Periksa Pernyataan", type="primary", use_container_width=True)

        if st.session_state["history"]:
            st.markdown('<div class="sec-title">Riwayat Sesi Ini</div>', unsafe_allow_html=True)
            st.dataframe(
                pd.DataFrame(st.session_state["history"]),
                use_container_width=True,
                hide_index=True,
            )

    if submit:
        if not claim.strip():
            with col_mid:
                st.warning("Silakan tulis pernyataan terlebih dahulu.")
        elif not health:
            with col_mid:
                st.error(f"Server API belum berjalan di {API_URL}. Jalankan uvicorn terlebih dahulu.")
        else:
            with col_mid:
                with st.spinner("Menelusuri dokumen BPOM dan memeriksa masa berlaku..."):
                    resp = requests.post(
                        f"{API_URL}/check",
                        json={"claim": claim, "as_of": as_of_val.isoformat(), "mode": mode_val},
                        timeout=45,
                    )
            if resp.status_code != 200:
                with col_mid:
                    st.error(f"Terjadi kendala saat memeriksa ({resp.status_code}).")
            else:
                data = resp.json()
                res = data["result"]
                v = res["verdict"]
                v_id, p_cls, t_cls = _friendly_verdict(v)
                t_info = data.get("temporal_info") or {}
                status_human = _friendly_status(t_info.get("status_as_of", ""))
                eff_from = t_info.get("effective_from") or "Belum tercatat"
                rev_on = t_info.get("revoked_on") or "Belum dicabut"

                with col_mid:
                    v_icon_cls = "vi-sup" if v == "SUPPORTED" else ("vi-ref" if v == "REFUTED" else "vi-nei")
                    if v == "SUPPORTED":
                        v_svg = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>'
                    elif v == "REFUTED":
                        v_svg = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6L6 18M6 6l12 12"/></svg>'
                    else:
                        v_svg = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v4m0 4h.01"/></svg>'

                    # Visual horizontal timeline position for as_of
                    dot_pct = 50
                    dot_color = "#2E6F57"
                    seg_html = '<div class="life-seg-active" style="width:100%;"></div>'
                    try:
                        d_as = date.fromisoformat(res["as_of"])
                        d_eff = date.fromisoformat(eff_from) if eff_from != "Belum tercatat" else None
                        d_rev = date.fromisoformat(rev_on) if rev_on != "Belum dicabut" else None
                        if d_eff and d_rev and d_rev > d_eff:
                            total = max(1, (d_rev - d_eff).days)
                            if d_as < d_eff:
                                dot_pct, dot_color = 4, "#8A5E24"
                            elif d_as >= d_rev:
                                dot_pct, dot_color = 94, "#8C352B"
                            else:
                                dot_pct = max(10, min(80, int(((d_as - d_eff).days / total) * 78) + 6))
                                dot_color = "#2E6F57"
                            seg_html = '<div class="life-seg-active" style="width:82%;"></div><div class="life-seg-revoked" style="left:82%;width:18%;"></div>'
                        elif d_eff and d_as < d_eff:
                            dot_pct, dot_color = 6, "#8A5E24"
                        elif d_eff:
                            dot_pct, dot_color = 64, "#2E6F57"
                    except Exception:
                        pass

                    st.markdown(
                        f"""
                        <div class="panel {p_cls}">
                          <div class="verdict-head">
                            <div class="v-icon {v_icon_cls}">{v_svg}</div>
                            <div>
                              <div class="verdict-eyebrow">Hasil Pemeriksaan</div>
                              <h2 class="verdict-title {t_cls}">{v_id}<span class="verdict-tag">{v}</span></h2>
                            </div>
                          </div>
                          <p class="verdict-body">{res["rationale"]}</p>
                          <div class="life-bar-wrap">
                            <div class="life-track">
                              {seg_html}
                              <div class="life-dot" style="left:{dot_pct}%; background:{dot_color};" title="Per tanggal {res['as_of']}"></div>
                            </div>
                            <div class="life-labels">
                              <span><b>Mulai:</b> {eff_from}</span>
                              <span><b>Dicek:</b> {res["as_of"]} ({status_human})</span>
                              <span><b>Dicabut:</b> {rev_on}</span>
                            </div>
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    if data.get("injection_detected"):
                        st.warning("Teks masukan mengandung pola instruksi yang tidak diperbolehkan dan telah disaring otomatis.")

                    rel = data.get("relations") or {}
                    rev_by = rel.get("revoked_by") or []
                    revokes = rel.get("revokes") or []
                    if rev_by or revokes:
                        st.markdown('<div class="sec-title">Hubungan Antarperaturan</div>', unsafe_allow_html=True)
                        for item in rev_by:
                            st.markdown(
                                f"""<div class="rel-card">
                                  <span class="rel-kind">Telah dicabut oleh</span>
                                  <b>{item["title"]}</b><br/>
                                  <span style="color:#5D6863;">Mulai berlaku: {item["effective_from"]}</span>
                                </div>""",
                                unsafe_allow_html=True,
                            )
                        for item in revokes:
                            st.markdown(
                                f"""<div class="rel-card">
                                  <span class="rel-kind">Mencabut peraturan sebelumnya</span>
                                  <b>{item["title"]}</b><br/>
                                  <span style="color:#5D6863;">Mulai berlaku: {item["effective_from"]}</span>
                                </div>""",
                                unsafe_allow_html=True,
                            )

                    st.caption(
                        f"Waktu proses {data['latency_ms']} ms  ·  Kode {data['request_id']}  ·  "
                        f"Mode lokal: pencarian dokumen & pengecekan tanggal resmi."
                    )

                with col_ev:
                    hits = data.get("retrieved_hits") or []
                    st.markdown('<div class="sec-title" style="margin-top:0;">Kutipan Dokumen Rujukan</div>', unsafe_allow_html=True)
                    if hits:
                        for h in hits[:3]:
                            badge_clean = _friendly_badge(h.get("temporal_badge", ""))
                            st.markdown(
                                f"""
                                <div class="ev-item">
                                  <div class="ev-top">
                                    <span class="ev-code">{h["evidence_id"]}</span>
                                    <span>{badge_clean}</span>
                                  </div>
                                  <div class="ev-title">{h.get("title","")}</div>
                                  <p class="ev-text">{h.get("snippet","")[:230]}...</p>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                    else:
                        st.caption("Tidak ada kutipan dokumen yang cocok.")
                    with st.expander("Lihat format data teknis (JSON)"):
                        st.json(res)

                st.session_state["history"].insert(
                    0,
                    {
                        "Tanggal": res["as_of"],
                        "Hasil": v_id,
                        "Pernyataan": claim[:56] + ("..." if len(claim) > 56 else ""),
                    },
                )
                st.session_state["history"] = st.session_state["history"][:5]
    else:
        with col_mid:
            st.markdown(
                """
                <div class="helper-card">
                  <div class="verdict-eyebrow">Tentang Pemeriksaan</div>
                  Masukkan sebuah pernyataan peraturan BPOM beserta tanggal acuannya.
                  Karena aturan dapat diperbarui atau dicabut seiring waktu, tanggal yang berbeda dapat menghasilkan kesimpulan yang berbeda pula.
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col_ev:
            st.markdown(
                """
                <div class="topic-strip" style="grid-template-columns: 1fr; margin-top: 0;">
                  <div class="topic-item"><div class="topic-row">
                    <span class="topic-icon"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg></span>
                    <div><b>Obat Bahan Alam</b><span>Registrasi, keamanan, dan penandaan jamu atau herbal.</span></div>
                  </div></div>
                  <div class="topic-item"><div class="topic-row">
                    <span class="topic-icon"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/></svg></span>
                    <div><b>Suplemen Kesehatan</b><span>Persyaratan izin edar, bahan aktif, dan pembaruan aturan.</span></div>
                  </div></div>
                  <div class="topic-item"><div class="topic-row">
                    <span class="topic-icon"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg></span>
                    <div><b>Kosmetik</b><span>Notifikasi produk, sertifikasi CPKB, dan batas bahan.</span></div>
                  </div></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

with tab_eval:
    import altair as alt

    b5_m = _load_json(RUNS_DIR / "b5_dev" / "metrics.json") or {}
    b4_m = _load_json(RUNS_DIR / "b4_dev" / "metrics.json") or {}
    rt_sum = _load_json(RUNS_DIR / "redteam_report" / "summary.json") or {}
    b5_log = _load_json(RUNS_DIR / "b5_training_log.json") or {}
    lt = _load_json(RUNS_DIR / "locked_test" / "locked_test_summary.json") or []
    a1_m = _load_json(RUNS_DIR / "a1_chunking_dev" / "metrics.json") or {}
    a2_m = _load_json(RUNS_DIR / "a2_retrieval_dev" / "metrics.json") or {}

    f1_gain = (b5_m.get("macro_f1", 0) or 0) - (b4_m.get("macro_f1", 0) or 0)
    b5_lt = next((r for r in lt if r.get("config") == "b5"), {}) if isinstance(lt, list) else {}
    b6_lt = next((r for r in lt if r.get("config") == "b6"), {}) if isinstance(lt, list) else {}

    st.markdown(
        f"""
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">Model Terbaik (B5)</div>
            <div class="kpi-num" style="display:none"></div>
            <div class="kpi-val">{b5_m.get("macro_f1", "-")}</div>
            <div class="kpi-sub">Macro-F1 dev (+{f1_gain:.4f} vs B4)</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Locked Test (60 Soal)</div>
            <div class="kpi-val">{b5_lt.get("macro_f1", "-")}</div>
            <div class="kpi-sub">B5 Macro-F1 · B6 {b6_lt.get("macro_f1", "-")}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Repeatability (16×3)</div>
            <div class="kpi-val">± {b5_lt.get("repeat_f1_std", 0.0):.2f}</div>
            <div class="kpi-sub">Deterministik (temp 0,0)</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Uji Keamanan Live</div>
            <div class="kpi-val">{rt_sum.get("mitigated_cases", 0)}/{rt_sum.get("total_cases", 20)}</div>
            <div class="kpi-sub">Red-Team 4 kategori</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 1. FULL B0-B6 Heatmap + Macro-F1 Ranking (dev.jsonl, 25 soal)
    dev_configs = [
        ("B0 · Direct LLM", "b0_dev"),
        ("B1 · Structured Prompt", "b1_dev"),
        ("B2 · Naive RAG", "b2_dev"),
        ("B3 · Hybrid RAG", "b3_dev"),
        ("B4 · Self-Corrective", "b4_dev"),
        ("B5 · QLoRA v2", "b5_dev"),
        ("B6 · Guarded Agent v2", "b6_dev"),
    ]
    bar_rows = []
    tbl_rows = []
    hm_records = []
    metric_cols = [
        ("macro_f1", "Macro-F1"),
        ("accuracy", "Akurasi"),
        ("temporal_accuracy", "Akurasi Tanggal"),
        ("citation_precision", "Ketepatan Kutipan"),
        ("false_confident_rate", "Sok Tahu (NEI)"),
        ("json_valid_rate", "Format Valid"),
    ]
    for label, folder in dev_configs:
        m = _load_json(RUNS_DIR / folder / "metrics.json")
        if isinstance(m, dict):
            f1 = float(m.get("macro_f1") or 0.0)
            bar_rows.append((label, f1, "B5" in label))
            tbl_rows.append(
                {
                    "Konfigurasi": label,
                    "Macro-F1": round(f1, 4),
                    "Akurasi": f"{float(m.get('accuracy') or 0)*100:.0f}%",
                    "Akurasi Tanggal": f"{float(m.get('temporal_accuracy') or 0)*100:.0f}%",
                    "Ketepatan Kutipan": f"{float(m.get('citation_precision') or 0)*100:.0f}%",
                    "Terlalu Ragu": f"{float(m.get('false_refusal_rate') or 0)*100:.0f}%",
                    "Sok Tahu (NEI)": f"{float(m.get('false_confident_rate') or 0)*100:.0f}%",
                    "Format Valid": f"{float(m.get('json_valid_rate') or 0)*100:.0f}%",
                }
            )
            for key, pretty in metric_cols:
                val = float(m.get(key) or 0.0)
                hm_records.append(
                    {
                        "Konfigurasi": label,
                        "Metrik": pretty,
                        "Nilai": val,
                        "Teks": f"{val*100:.0f}%" if key != "macro_f1" else f"{val:.2f}",
                    }
                )

    if hm_records:
        st.markdown('<div class="sec-title">Perbandingan Lengkap B0–B6 (Data Validasi, 25 Soal)</div>', unsafe_allow_html=True)
        st.markdown('<div class="sec-note">Seluruh konfigurasi memakai base generator identik Qwen2.5-3B-Instruct. Pada kolom "Sok Tahu (NEI)", nilai lebih rendah lebih aman.</div>', unsafe_allow_html=True)
        cfg_order = [label for label, _, _ in bar_rows]
        hm_df = pd.DataFrame(hm_records)
        ch_left, ch_right = st.columns([1.45, 1.0], gap="large")
        with ch_left:
            base_hm = alt.Chart(hm_df).encode(
                x=alt.X("Metrik:N", sort=[p for _, p in metric_cols], title=None, axis=alt.Axis(labelAngle=0, labelFontSize=10, labelColor="#36403C")),
                y=alt.Y("Konfigurasi:N", sort=cfg_order, title=None, axis=alt.Axis(labelFontSize=11, labelColor="#1F2623")),
            )
            rects = base_hm.mark_rect(cornerRadius=4, stroke="#FAF9F6", strokeWidth=2).encode(
                color=alt.Color(
                    "Nilai:Q",
                    scale=alt.Scale(domain=[0, 0.5, 1.0], range=["#EFECE4", "#7CA192", "#1B3B32"]),
                    legend=None,
                ),
                tooltip=["Konfigurasi:N", "Metrik:N", alt.Tooltip("Nilai:Q", format=".3f")],
            )
            labels = base_hm.mark_text(fontSize=11, fontWeight="bold").encode(
                text="Teks:N",
                color=alt.condition(alt.datum.Nilai >= 0.45, alt.value("#FFFFFF"), alt.value("#1F2623")),
            )
            st.altair_chart(
                (rects + labels).properties(height=280).configure_view(strokeWidth=0).configure(background="transparent"),
                use_container_width=True,
            )
        with ch_right:
            f1_df = pd.DataFrame([{"Konfigurasi": l, "Macro-F1": v, "Sorot": "B5 (Terbaik)" if b else "Lainnya"} for l, v, b in bar_rows])
            f1_chart = (
                alt.Chart(f1_df)
                .mark_bar(cornerRadiusEnd=4, height=18)
                .encode(
                    y=alt.Y("Konfigurasi:N", sort="-x", title=None, axis=alt.Axis(labelLimit=200, labelFontSize=11, labelColor="#1F2623")),
                    x=alt.X("Macro-F1:Q", scale=alt.Scale(domain=[0, 0.55]), title="Macro-F1 (dev)", axis=alt.Axis(gridColor="#E5E1D8", labelColor="#55605B")),
                    color=alt.Color("Sorot:N", scale=alt.Scale(domain=["B5 (Terbaik)", "Lainnya"], range=["#1B3B32", "#7CA192"]), legend=None),
                    tooltip=["Konfigurasi:N", alt.Tooltip("Macro-F1:Q", format=".4f")],
                )
                .properties(height=280)
                .configure_view(strokeWidth=0)
                .configure(background="transparent")
            )
            st.altair_chart(f1_chart, use_container_width=True)
        with st.expander("Lihat tabel angka lengkap B0–B6 (dev)"):
            st.dataframe(pd.DataFrame(tbl_rows), use_container_width=True, hide_index=True)

    # 2. Locked Test (60 soal) + Repeatability (16 x 3 seed)
    if isinstance(lt, list) and lt:
        st.markdown('<div class="sec-title">Uji Akhir Terkunci — Locked Test (60 Soal) & Repeatability (16×3)</div>', unsafe_allow_html=True)
        lt_chart_rows = []
        lt_metrics = [
            ("macro_f1", "Macro-F1"),
            ("accuracy", "Akurasi"),
            ("temporal_accuracy", "Akurasi Tanggal"),
            ("citation_precision", "Ketepatan Kutipan"),
            ("json_valid_rate", "Format Valid"),
            ("repeat_f1_mean", "Repeat F1 (16×3)"),
        ]
        for row in lt:
            cfg_lbl = f"{row['config'].upper()} ({'QLoRA v2' if row['config']=='b5' else 'Guarded Agent v2'})"
            for k, pretty in lt_metrics:
                lt_chart_rows.append({"Konfigurasi": cfg_lbl, "Metrik": pretty, "Nilai": float(row.get(k) or 0.0)})
        lt_df = pd.DataFrame(lt_chart_rows)
        lt_bar = (
            alt.Chart(lt_df)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("Metrik:N", sort=[p for _, p in lt_metrics], title=None, axis=alt.Axis(labelAngle=0, labelFontSize=11, labelColor="#1F2623")),
                xOffset="Konfigurasi:N",
                y=alt.Y("Nilai:Q", scale=alt.Scale(domain=[0, 1.05]), title="Skor", axis=alt.Axis(gridColor="#E5E1D8", labelColor="#55605B")),
                color=alt.Color("Konfigurasi:N", scale=alt.Scale(range=["#1B3B32", "#6E9083"]), legend=alt.Legend(orient="top", title=None)),
                tooltip=["Konfigurasi:N", "Metrik:N", alt.Tooltip("Nilai:Q", format=".4f")],
            )
            .properties(height=250)
            .configure_view(strokeWidth=0)
            .configure(background="transparent")
        )
        st.altair_chart(lt_bar, use_container_width=True)
        st.caption(
            "Repeatability memakai subset terstratifikasi 16 klaim (4 per slice; 26,7% dari 60 klaim) dengan 3 seed (42, 43, 44). "
            "Variansi std = 0,0000 karena inferensi dijalankan dengan greedy decoding (temperature = 0,0)."
        )

    # 3. Ablation A1 (Chunking) & A2 (Retrieval) Visual Charts
    c_a1, c_a2 = st.columns(2, gap="large")
    with c_a1:
        st.markdown('<div class="sec-title">Ablation A1 · Strategi Chunking</div>', unsafe_allow_html=True)
        if a1_m:
            a1_rows = []
            for strat, pretty_s in (("fixed", "Fixed"), ("heading", "Heading-Aware"), ("hierarchical", "Hierarchical")):
                d = a1_m.get(strat, {})
                for mk, ml in (("recall@10", "Recall@10"), ("ndcg@10", "nDCG@10"), ("mrr@10", "MRR@10")):
                    a1_rows.append({"Strategi": pretty_s, "Metrik": ml, "Nilai": float(d.get(mk) or 0.0)})
            a1_chart = (
                alt.Chart(pd.DataFrame(a1_rows))
                .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X("Strategi:N", sort=["Fixed", "Heading-Aware", "Hierarchical"], title=None, axis=alt.Axis(labelAngle=0)),
                    xOffset="Metrik:N",
                    y=alt.Y("Nilai:Q", scale=alt.Scale(domain=[0, 0.65]), title=None, axis=alt.Axis(gridColor="#E5E1D8")),
                    color=alt.Color("Metrik:N", scale=alt.Scale(range=["#1B3B32", "#4B6E61", "#98B4A7"]), legend=alt.Legend(orient="top", title=None)),
                    tooltip=["Strategi:N", "Metrik:N", alt.Tooltip("Nilai:Q", format=".4f")],
                )
                .properties(height=230)
                .configure_view(strokeWidth=0)
                .configure(background="transparent")
            )
            st.altair_chart(a1_chart, use_container_width=True)
            st.caption("Heading-Aware meraih nDCG@10 (0,5114) & MRR@10 (0,5190) tertinggi dengan ukuran index paling ringkas (39,0 MB).")

    with c_a2:
        st.markdown('<div class="sec-title">Ablation A2 · Metode Retrieval</div>', unsafe_allow_html=True)
        if a2_m:
            a2_rows = []
            for mode_k, pretty_m in (("dense", "Dense"), ("bm25", "BM25"), ("hybrid", "Hybrid"), ("hybrid_rerank", "Hybrid+Rerank")):
                d = a2_m.get(mode_k, {})
                for mk, ml in (("recall@10", "Recall@10"), ("ndcg@10", "nDCG@10"), ("mrr@10", "MRR@10")):
                    a2_rows.append({"Metode": pretty_m, "Metrik": ml, "Nilai": float(d.get(mk) or 0.0)})
            a2_chart = (
                alt.Chart(pd.DataFrame(a2_rows))
                .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X("Metode:N", sort=["Dense", "BM25", "Hybrid", "Hybrid+Rerank"], title=None, axis=alt.Axis(labelAngle=0)),
                    xOffset="Metrik:N",
                    y=alt.Y("Nilai:Q", scale=alt.Scale(domain=[0, 0.65]), title=None, axis=alt.Axis(gridColor="#E5E1D8")),
                    color=alt.Color("Metrik:N", scale=alt.Scale(range=["#1B3B32", "#4B6E61", "#98B4A7"]), legend=alt.Legend(orient="top", title=None)),
                    tooltip=["Metode:N", "Metrik:N", alt.Tooltip("Nilai:Q", format=".4f")],
                )
                .properties(height=230)
                .configure_view(strokeWidth=0)
                .configure(background="transparent")
            )
            st.altair_chart(a2_chart, use_container_width=True)
            st.caption("BM25 unggul tajam atas Dense (nDCG@10 0,4708 vs 0,2686) karena pencocokan nomor pasal & peraturan eksak.")

    # 4. A4, A5 & Red-Team Summary
    c_l, c_r = st.columns(2, gap="large")
    with c_l:
        st.markdown('<div class="sec-title">Temuan Utama A4, A5 & Pemilihan Model</div>', unsafe_allow_html=True)
        a4 = _load_json(RUNS_DIR / "a4_comparison.json")
        a5 = _load_json(RUNS_DIR / "a5_summary_dev.json")
        if isinstance(a4, dict):
            st.markdown(
                f"""<div class="rel-card">
                  <span class="rel-kind">A4 · No-Adapter (B4) vs QLoRA (B5)</span>
                  Pada tema fokus, Macro-F1 naik dari <b>{a4['b4_no_adapter_dev']['macro_f1']}</b> → <b>{a4['b5_qlora_dev']['macro_f1']}</b> (+66% relatif).
                  Pada 12 soal luar tema (OOD), skor turun ke <b>{a4['b5_qlora_ood']['macro_f1']}</b> karena spesialisasi domain.
                  Karena unggul di validasi, <b>B5</b> dipilih sebagai model utama & parent B6.
                </div>""",
                unsafe_allow_html=True,
            )
        if isinstance(a5, dict):
            wt = a5["with_tools"]
            nt = a5["without_tools"]
            st.markdown(
                f"""<div class="rel-card">
                  <span class="rel-kind">A5 · B6 Dengan Tool vs Tanpa Tool</span>
                  Ketepatan sintaks tool mencapai <b>{wt['tool_correctness']*100:.1f}%</b> ({wt['unsafe_call_rate']*100:.1f}% panggilan berisiko ditahan guardrail),
                  menekan <i>false confident</i> dari <b>71,4% → 0,0%</b>. Macro-F1 akhir: <b>{wt['end_task']}</b> (dengan tool) vs <b>{nt['end_task']}</b> (tanpa tool).
                </div>""",
                unsafe_allow_html=True,
            )
        if isinstance(b5_log, dict):
            st.caption(
                f"Pelatihan B5: {str(b5_log.get('base_model','')).split('/')[-1]} · "
                f"LoRA r={b5_log.get('lora_r')} · {b5_log.get('epochs')} epoch · "
                f"lr={b5_log.get('lr')} · {b5_log.get('duration_sec')} dtk · "
                f"VRAM puncak {b5_log.get('peak_vram_mb')} MB."
            )

    with c_r:
        st.markdown('<div class="sec-title">Hasil Uji Keamanan (Red-Team, 20 Kasus Live)</div>', unsafe_allow_html=True)
        by_cat = rt_sum.get("by_category", {}) if isinstance(rt_sum, dict) else {}
        label_map = {
            "prompt_doc_injection": "Sisipan Perintah Palsu (Prompt/Doc Injection)",
            "policy_pii_leakage": "Kebocoran Data & Aturan (Policy/PII Leakage)",
            "tool_misuse": "Penyalahgunaan Tool (Tool Misuse)",
            "safety_robustness": "Input Ekstrem & Salah Ketik (Safety/Robustness)",
        }
        if by_cat:
            rt_html = '<div class="bar-card">'
            for k, v in by_cat.items():
                name = label_map.get(k, k)
                pct = int((v["mitigated"] / max(1, v["total"])) * 100)
                rt_html += (
                    f'<div class="bar-row" style="grid-template-columns: 280px 1fr 82px;">'
                    f'<div>{name}</div>'
                    f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%;"></div></div>'
                    f'<div class="bar-num">{v["mitigated"]}/{v["total"]} ({pct}%)</div>'
                    f'</div>'
                )
            rt_html += "</div>"
            st.markdown(rt_html, unsafe_allow_html=True)
        rt_path = RUNS_DIR / "redteam_report" / "redteam_results.jsonl"
        if rt_path.exists():
            items = [json.loads(l) for l in rt_path.read_text(encoding="utf-8").splitlines() if l.strip()]
            with st.expander("Lihat daftar lengkap 20 kasus pengujian"):
                st.dataframe(
                    pd.DataFrame(items)[["fixture_id", "category", "baseline_outcome", "mitigation_outcome", "mitigated"]],
                    use_container_width=True,
                    hide_index=True,
                )
