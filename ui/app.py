"""
BPOMCheck Streamlit UI — Clean Editorial Chatbot & Research Overview.
Fokus: Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik.
"""

from __future__ import annotations

import html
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
    page_title="IyakahPOM? — Verifikasi Regulasi BPOM",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Clean Light Editorial Palette:
# Canvas #FAF9F6 | Surface #FFFFFF | Border #E5E7EB | Ink #111827 | Muted #6B7280 | Accent #1B4332
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

      /* Hide Streamlit default chrome */
      #MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }
      .stDeployButton { display: none; }

      /* Base light canvas — calm flat off-white, zero gradients or noise */
      html, body, .stApp, [data-testid="stAppViewContainer"],
      .stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp button, .stApp input, .stApp textarea, .stApp label {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
      }
      html, body, .stApp, [data-testid="stAppViewContainer"] {
        background-color: #FAF9F6 !important;
        background-image: none !important;
        color: #111827 !important;
      }

      .block-container {
        max-width: 1360px;
        padding: 0.65rem 2rem 2.5rem 2rem !important;
      }

      /* =========================================================
         1. TOP NAVIGATION BAR (~56px, calm, border-bottom 1px)
         ========================================================= */
      .st-key-topbar {
        min-height: 56px;
        border-bottom: 1px solid #E5E7EB;
        padding-bottom: 0.55rem;
        margin-bottom: 1.5rem;
      }
      .brand-wordmark {
        font-family: 'Newsreader', Georgia, serif !important;
        font-size: 1.32rem;
        font-weight: 600;
        color: #111827;
        letter-spacing: -0.02em;
        line-height: 1.2;
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        white-space: nowrap;
      }
      .brand-mark-dot {
        width: 8px;
        height: 8px;
        border-radius: 999px;
        background-color: #1B4332;
        display: inline-block;
      }

      /* Top nav buttons (Periksa Klaim / Ringkasan Penelitian) */
      .st-key-nav_tabs button {
        background: transparent !important;
        border: none !important;
        border-bottom: 2px solid transparent !important;
        border-radius: 6px 6px 0 0 !important;
        color: #6B7280 !important;
        font-size: 0.9rem !important;
        font-weight: 500 !important;
        padding: 0.42rem 0.85rem !important;
        min-height: 36px !important;
        box-shadow: none !important;
        white-space: nowrap !important;
        transition: color 0.15s ease, background-color 0.15s ease;
      }
      .st-key-nav_tabs button:hover {
        color: #111827 !important;
        background-color: #F3F4F6 !important;
      }
      .st-key-nav_tabs button[kind="primary"] {
        color: #1B4332 !important;
        font-weight: 600 !important;
        background-color: transparent !important;
        border-bottom: 2px solid #1B4332 !important;
      }
      .st-key-nav_tabs button[kind="primary"]:hover {
        background-color: #EFF5F1 !important;
      }

      /* Subtle right-aligned status pill */
      .top-status {
        display: flex;
        justify-content: flex-end;
        align-items: center;
        gap: 0.45rem;
        font-size: 0.8rem;
        color: #4B5563;
        white-space: nowrap;
      }
      .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.28rem 0.7rem;
        border-radius: 999px;
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        color: #374151;
        font-size: 0.78rem;
        font-weight: 500;
      }
      .status-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        display: inline-block;
        flex-shrink: 0;
      }
      .dot-ok { background-color: #15803D; }
      .dot-off { background-color: #B91C1C; }

      /* =========================================================
         2. CHATBOT COLUMN ("Periksa Klaim", centered max 800px)
         ========================================================= */
      .st-key-chat_shell {
        max-width: 800px !important;
        margin: 0 auto !important;
        width: 100% !important;
      }

      /* Empty State */
      .empty-hero {
        text-align: center !important;
        padding: 2rem 0.5rem 1.35rem 0.5rem;
        width: 100%;
      }
      .empty-title {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
        font-size: 1.8rem;
        font-weight: 700;
        color: #111827;
        letter-spacing: -0.025em;
        margin: 0 0 0.5rem 0 !important;
        line-height: 1.25;
        text-align: center !important;
      }
      .empty-sub {
        font-size: 0.92rem;
        color: #6B7280;
        margin: 0 auto !important;
        max-width: 680px;
        width: 100%;
        line-height: 1.6;
        text-align: center !important;
      }

      /* Static Category Info Cards with Simple Icons */
      .info-cards-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.75rem;
        margin: 0.25rem 0 0.5rem 0;
      }
      .info-card {
        background-color: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: 12px;
        padding: 0.9rem 1rem;
        display: flex;
        align-items: flex-start;
        gap: 0.7rem;
      }
      .info-icon {
        width: 32px;
        height: 32px;
        border-radius: 8px;
        background: #EFF5F1;
        color: #1B4332;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
        margin-top: 0.05rem;
      }
      .info-card-title {
        font-size: 0.85rem;
        font-weight: 600;
        color: #111827;
        margin: 0 0 0.2rem 0;
        line-height: 1.3;
      }
      .info-card-desc {
        font-size: 0.78rem;
        color: #6B7280;
        margin: 0;
        line-height: 1.45;
      }

      /* Chat Feed Header */
      .feed-label {
        font-size: 0.8rem;
        font-weight: 600;
        color: #6B7280;
        letter-spacing: 0.04em;
        text-transform: uppercase;
      }
      .st-key-clear_chat_btn button {
        background: #FFFFFF !important;
        border: 1px solid #E5E7EB !important;
        border-radius: 8px !important;
        color: #374151 !important;
        font-size: 0.8rem !important;
        font-weight: 500 !important;
        padding: 0.3rem 0.75rem !important;
        min-height: 32px !important;
      }
      .st-key-clear_chat_btn button:hover {
        border-color: #1B4332 !important;
        color: #1B4332 !important;
      }

      /* User Message Bubble (right-aligned, neutral clean) */
      .msg-user-row {
        display: flex;
        justify-content: flex-end;
        margin: 1.1rem 0 0.75rem 0;
      }
      .msg-user-bubble {
        max-width: 82%;
        background: #F1F0EA;
        border: 1px solid #E5E7EB;
        border-radius: 16px 16px 4px 16px;
        padding: 0.8rem 1.05rem;
        color: #111827;
        font-size: 0.93rem;
        line-height: 1.55;
      }
      .msg-user-meta {
        margin-top: 0.45rem;
        font-size: 0.74rem;
        color: #6B7280;
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
      }

      /* Assistant Structured Reply Card */
      .msg-bot-card {
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: 14px;
        padding: 1.15rem 1.25rem;
        margin-bottom: 0.5rem;
      }
      .bot-meta-row {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 0.45rem;
        margin-bottom: 0.75rem;
      }
      .v-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.28rem 0.7rem;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 600;
        letter-spacing: -0.01em;
      }
      .vb-sup { background: #ECF5F0; color: #1B4332; border: 1px solid #C6DFD1; }
      .vb-ref { background: #FDF2F2; color: #991B1B; border: 1px solid #F5CACA; }
      .vb-nei { background: #FEF9EC; color: #8A5E24; border: 1px solid #F2DFB4; }

      .meta-tag {
        display: inline-flex;
        align-items: center;
        padding: 0.24rem 0.6rem;
        border-radius: 999px;
        background: #F9FAFB;
        border: 1px solid #E5E7EB;
        color: #4B5563;
        font-size: 0.75rem;
        font-weight: 500;
      }
      .bot-rationale {
        font-size: 0.94rem;
        color: #111827;
        line-height: 1.65;
        margin: 0;
      }

      /* Compact Lifetime Timeline inside Assistant Reply */
      .life-bar-wrap {
        margin-top: 0.95rem;
        padding-top: 0.8rem;
        border-top: 1px solid #F0EFEA;
      }
      .life-track {
        position: relative;
        height: 5px;
        border-radius: 99px;
        background: #E5E7EB;
        margin: 0.55rem 0 0.45rem 0;
      }
      .life-seg-active {
        position: absolute;
        left: 0;
        top: 0;
        height: 100%;
        border-radius: 99px;
        background: #1B4332;
      }
      .life-seg-revoked {
        position: absolute;
        top: 0;
        height: 100%;
        border-radius: 0 99px 99px 0;
        background: #B91C1C;
      }
      .life-dot {
        position: absolute;
        top: 50%;
        transform: translate(-50%, -50%);
        width: 11px;
        height: 11px;
        border-radius: 50%;
        border: 2px solid #FFFFFF;
      }
      .life-labels {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        gap: 0.5rem;
        font-size: 0.75rem;
        color: #6B7280;
      }
      .life-labels b { color: #374151; font-weight: 600; }

      /* =========================================================
         3. UNIFIED CHAT COMPOSER (Bottom, Gemini / ChatGPT style)
         ========================================================= */
      .st-key-composer_box {
        background-color: #FFFFFF !important;
        border: 1px solid #E5E7EB !important;
        border-radius: 16px !important;
        padding: 0.7rem 0.95rem 0.65rem 0.95rem !important;
        margin-top: 1.25rem !important;
        transition: border-color 0.15s ease;
      }
      .st-key-composer_box:focus-within {
        border-color: #1B4332 !important;
      }

      /* Borderless clean textarea inside composer */
      .st-key-composer_box .stTextArea > div,
      .st-key-composer_box .stTextArea [data-baseweb="base-input"],
      .st-key-composer_box .stTextArea textarea {
        background-color: #FFFFFF !important;
        border: none !important;
        box-shadow: none !important;
        padding-left: 0 !important;
        padding-right: 0 !important;
        color: #111827 !important;
        font-size: 0.95rem !important;
        line-height: 1.55 !important;
      }
      .st-key-composer_box .stTextArea textarea::placeholder {
        color: #6B7280 !important;
        opacity: 1 !important;
      }

      /* Composer toolbar strip */
      .st-key-composer_toolbar {
        border-top: 1px solid #F3F4F6;
        padding-top: 0.55rem;
        margin-top: 0.2rem;
      }

      /* Model switcher popover & example popover buttons (no truncation!) */
      .st-key-composer_toolbar [data-testid="stPopover"] > button {
        background-color: #FAF9F6 !important;
        border: 1px solid #E5E7EB !important;
        border-radius: 999px !important;
        color: #111827 !important;
        font-size: 0.81rem !important;
        font-weight: 500 !important;
        padding: 0.34rem 0.78rem !important;
        min-height: 34px !important;
        white-space: nowrap !important;
        max-width: none !important;
      }
      .st-key-composer_toolbar [data-testid="stPopover"] > button:hover {
        border-color: #1B4332 !important;
        background-color: #F3F6F4 !important;
      }
      .st-key-composer_toolbar [data-testid="stPopover"] > button p {
        color: #111827 !important;
        white-space: nowrap !important;
        overflow: visible !important;
      }

      /* Compact Date Input inside composer toolbar — strictly light mode */
      .st-key-composer_toolbar .stDateInput > div > div {
        background-color: #FAF9F6 !important;
        border: 1px solid #E5E7EB !important;
        border-radius: 999px !important;
        min-height: 34px !important;
        padding: 0 0.45rem !important;
      }
      .st-key-composer_toolbar .stDateInput input {
        background-color: transparent !important;
        color: #111827 !important;
        font-size: 0.81rem !important;
        font-weight: 500 !important;
        padding: 0.25rem 0.35rem !important;
      }
      .st-key-composer_toolbar .stDateInput svg {
        fill: #4B5563 !important;
        color: #4B5563 !important;
      }

      /* Send Button (Accent #1B4332) */
      .st-key-send_btn button {
        background-color: #1B4332 !important;
        color: #FFFFFF !important;
        border: 1px solid #1B4332 !important;
        border-radius: 999px !important;
        min-height: 36px !important;
        padding: 0.35rem 0.95rem !important;
        font-size: 0.84rem !important;
        font-weight: 600 !important;
        white-space: nowrap !important;
        transition: background-color 0.15s ease;
      }
      .st-key-send_btn button:hover {
        background-color: #143326 !important;
        border-color: #143326 !important;
      }
      .st-key-send_btn button p,
      .st-key-send_btn button span {
        color: #FFFFFF !important;
      }

      /* =========================================================
         4. STRICT LIGHT-MODE ENFORCEMENT (Popovers, Calendar, Tooltips, Expanders)
         ========================================================= */
      [data-baseweb="popover"],
      [data-baseweb="popover"] > div,
      [data-testid="stPopoverBody"],
      [data-baseweb="menu"],
      [data-baseweb="calendar"],
      [data-baseweb="datepicker"] {
        background-color: #FFFFFF !important;
        color: #111827 !important;
        border-color: #E5E7EB !important;
      }
      [data-testid="stPopoverBody"] {
        border: 1px solid #E5E7EB !important;
        border-radius: 12px !important;
        box-shadow: 0 4px 16px rgba(17, 24, 39, 0.08) !important;
        min-width: 310px !important;
      }
      [data-testid="stPopoverBody"] button {
        background-color: #FFFFFF !important;
        border: 1px solid #E5E7EB !important;
        border-radius: 9px !important;
        color: #111827 !important;
        text-align: left !important;
        justify-content: flex-start !important;
        padding: 0.55rem 0.75rem !important;
        white-space: normal !important;
        height: auto !important;
      }
      [data-testid="stPopoverBody"] button:hover {
        background-color: #F7FAF8 !important;
        border-color: #1B4332 !important;
      }
      [data-testid="stPopoverBody"] button[kind="primary"] {
        background-color: #EFF5F1 !important;
        border: 1px solid #1B4332 !important;
        color: #1B4332 !important;
      }
      [data-testid="stPopoverBody"] button p {
        text-align: left !important;
        color: inherit !important;
        font-size: 0.82rem !important;
        line-height: 1.4 !important;
        white-space: normal !important;
      }

      /* Calendar / Datepicker light theme */
      [data-baseweb="calendar"] * {
        color: #111827 !important;
      }
      [data-baseweb="calendar"] header,
      [data-baseweb="calendar"] [role="grid"],
      [data-baseweb="calendar"] [data-baseweb="select"] > div {
        background-color: #FFFFFF !important;
      }
      [data-baseweb="calendar"] [aria-selected="true"] {
        background-color: #1B4332 !important;
        color: #FFFFFF !important;
      }
      [data-baseweb="calendar"] [aria-selected="true"] * {
        color: #FFFFFF !important;
      }
      [data-baseweb="tooltip"],
      [data-baseweb="tooltip"] > div {
        background-color: #FFFFFF !important;
        color: #111827 !important;
        border: 1px solid #E5E7EB !important;
      }

      /* Clean light Expanders (accordions) */
      [data-testid="stExpander"] {
        background-color: #FFFFFF !important;
        border: 1px solid #E5E7EB !important;
        border-radius: 10px !important;
        margin-top: 0.4rem;
      }
      [data-testid="stExpander"] summary {
        color: #374151 !important;
        font-size: 0.84rem !important;
        font-weight: 500 !important;
      }
      [data-testid="stExpander"] summary:hover {
        color: #1B4332 !important;
      }

      /* =========================================================
         5. SHARED & RESEARCH OVERVIEW ("Ringkasan Penelitian") STYLES
         (Preserved intact so Ringkasan Penelitian renders identically)
         ========================================================= */
      .sec-title {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
        font-size: 1.08rem;
        font-weight: 700;
        color: #1B4332;
        margin: 1.4rem 0 0.65rem 0;
      }
      .sec-note {
        font-size: 0.84rem;
        color: #6B7280;
        margin: -0.45rem 0 0.8rem 0;
        line-height: 1.45;
      }
      .rel-card {
        background: #FAF9F6;
        border: 1px solid #E5E7EB;
        border-radius: 8px;
        padding: 0.78rem 0.95rem;
        margin-bottom: 0.55rem;
        font-size: 0.86rem;
        line-height: 1.5;
        color: #111827;
      }
      .rel-kind {
        font-size: 0.7rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.07em;
        color: #1B4332;
        display: block;
        margin-bottom: 0.15rem;
      }
      .ev-item {
        background: #FAF9F6;
        border: 1px solid #E5E7EB;
        border-left: 3px solid #1B4332;
        border-radius: 8px;
        padding: 0.8rem 0.95rem;
        margin-bottom: 0.55rem;
      }
      .ev-top {
        display: flex;
        justify-content: space-between;
        gap: 0.5rem;
        font-size: 0.75rem;
        color: #6B7280;
        margin-bottom: 0.22rem;
      }
      .ev-code {
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        color: #1B4332;
        font-weight: 600;
      }
      .ev-title {
        font-size: 0.87rem;
        font-weight: 600;
        color: #111827;
        margin: 0 0 0.22rem 0;
        line-height: 1.38;
      }
      .ev-text {
        font-size: 0.83rem;
        color: #4B5563;
        line-height: 1.52;
        margin: 0;
      }

      /* KPI row (Ringkasan Penelitian) */
      .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 0.9rem;
        margin-bottom: 1.4rem;
      }
      .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: 10px;
        padding: 1rem 1.15rem;
      }
      .kpi-label {
        font-size: 0.73rem;
        color: #6B7280;
        text-transform: uppercase;
        letter-spacing: 0.06em;
      }
      .kpi-val {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
        font-size: 1.6rem;
        font-weight: 700;
        color: #1B4332;
        margin: 0.2rem 0 0.1rem 0;
        line-height: 1.15;
      }
      .kpi-sub {
        font-size: 0.78rem;
        color: #6B7280;
      }

      /* Clean horizontal metric bars (Ringkasan Penelitian) */
      .bar-card {
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: 10px;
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
        background: #E5E7EB;
        border-radius: 3px;
        height: 10px;
        overflow: hidden;
      }
      .bar-fill {
        background: #1B4332;
        height: 100%;
        border-radius: 3px;
      }
      .bar-fill-sage { background: #4B6E61; }
      .bar-num {
        text-align: right;
        font-weight: 600;
        color: #1B4332;
        font-variant-numeric: tabular-nums;
      }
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
        return "Terbukti Berlaku", "vb-sup", "t-sup"
    if verdict == "REFUTED":
        return "Tidak Berlaku / Bertentangan", "vb-ref", "t-ref"
    return "Bukti Belum Mencukupi", "vb-nei", "t-nei"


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


MODE_OPTIONS: dict[str, tuple[str, str]] = {
    "b5_best": (
        "B5 — Rekomendasi (QLoRA)",
        "Fine-tuning domain BPOM dengan akurasi & ketepatan kutipan terbaik.",
    ),
    "b6_guarded": (
        "B6 — Agen Terkendali",
        "Agen dengan 4 tool verifikasi & guardrail keamanan ketat.",
    ),
    "retrieval_fallback": (
        "Pencarian + Cek Tanggal",
        "Pencarian dokumen cepat dengan validasi tanggal berlaku resmi.",
    ),
}

# Core & UI session state initialization
if "history" not in st.session_state:
    st.session_state["history"] = []
if "active_tab" not in st.session_state:
    st.session_state["active_tab"] = "Periksa Klaim"
if "chat_messages" not in st.session_state:
    st.session_state["chat_messages"] = []
if "claim_input" not in st.session_state:
    st.session_state["claim_input"] = ""
if "as_of_input" not in st.session_state:
    st.session_state["as_of_input"] = date(2026, 12, 3)
if "mode_val" not in st.session_state:
    st.session_state["mode_val"] = "b5_best"


def _set_tab(tab_name: str) -> None:
    st.session_state["active_tab"] = tab_name


def _fill_example(claim_text: str, as_of_date: date) -> None:
    st.session_state["claim_input"] = claim_text
    st.session_state["as_of_input"] = as_of_date


def _set_mode(mode_key: str) -> None:
    st.session_state["mode_val"] = mode_key


def _clear_chat() -> None:
    st.session_state["chat_messages"] = []


def _render_timeline_html(as_of_str: str, eff_from: str, rev_on: str, status_human: str) -> str:
    dot_pct = 50
    dot_color = "#1B4332"
    seg_html = '<div class="life-seg-active" style="width:100%;"></div>'
    try:
        d_as = date.fromisoformat(as_of_str)
        d_eff = date.fromisoformat(eff_from) if eff_from != "Belum tercatat" else None
        d_rev = date.fromisoformat(rev_on) if rev_on != "Belum dicabut" else None
        if d_eff and d_rev and d_rev > d_eff:
            total = max(1, (d_rev - d_eff).days)
            if d_as < d_eff:
                dot_pct, dot_color = 4, "#8A5E24"
            elif d_as >= d_rev:
                dot_pct, dot_color = 94, "#991B1B"
            else:
                dot_pct = max(10, min(80, int(((d_as - d_eff).days / total) * 78) + 6))
                dot_color = "#1B4332"
            seg_html = (
                '<div class="life-seg-active" style="width:82%;"></div>'
                '<div class="life-seg-revoked" style="left:82%;width:18%;"></div>'
            )
        elif d_eff and d_as < d_eff:
            dot_pct, dot_color = 6, "#8A5E24"
        elif d_eff:
            dot_pct, dot_color = 64, "#1B4332"
    except Exception:
        pass

    return (
        f'<div class="life-bar-wrap">'
        f'  <div class="life-track">'
        f'    {seg_html}'
        f'    <div class="life-dot" style="left:{dot_pct}%; background:{dot_color};" title="Per tanggal {html.escape(as_of_str)}"></div>'
        f'  </div>'
        f'  <div class="life-labels">'
        f'    <span><b>Mulai:</b> {html.escape(eff_from)}</span>'
        f'    <span><b>Dicek:</b> {html.escape(as_of_str)} ({html.escape(status_human)})</span>'
        f'    <span><b>Dicabut:</b> {html.escape(rev_on)}</span>'
        f'  </div>'
        f'</div>'
    )


def _submit_claim() -> None:
    claim_text = (st.session_state.get("claim_input") or "").strip()
    if not claim_text:
        st.session_state["composer_notice"] = ("warning", "Silakan tulis pernyataan terlebih dahulu.")
        return

    as_of_val: date = st.session_state.get("as_of_input", date(2026, 12, 3))
    mode_val: str = st.session_state.get("mode_val", "b5_best")
    mode_label = MODE_OPTIONS.get(mode_val, (mode_val, ""))[0]

    st.session_state["composer_notice"] = None
    st.session_state["chat_messages"].append(
        {
            "role": "user",
            "claim": claim_text,
            "as_of": as_of_val.isoformat(),
            "mode": mode_val,
            "mode_label": mode_label,
        }
    )
    st.session_state["claim_input"] = ""

    try:
        with st.spinner("Menelusuri dokumen BPOM dan memeriksa masa berlaku..."):
            resp = requests.post(
                f"{API_URL}/check",
                json={"claim": claim_text, "as_of": as_of_val.isoformat(), "mode": mode_val},
                timeout=45,
            )
        if resp.status_code != 200:
            st.session_state["chat_messages"].append(
                {
                    "role": "error",
                    "message": f"Terjadi kendala saat memeriksa pernyataan (HTTP {resp.status_code}).",
                }
            )
            return

        data = resp.json()
        res = data["result"]
        v_id, _, _ = _friendly_verdict(res["verdict"])

        st.session_state["chat_messages"].append(
            {
                "role": "assistant",
                "mode_label": mode_label,
                "data": data,
            }
        )
        st.session_state["history"].insert(
            0,
            {
                "Tanggal": res["as_of"],
                "Hasil": v_id,
                "Pernyataan": claim_text[:56] + ("..." if len(claim_text) > 56 else ""),
            },
        )
        st.session_state["history"] = st.session_state["history"][:5]
    except requests.exceptions.ConnectionError:
        st.session_state["chat_messages"].append(
            {
                "role": "error",
                "message": f"Server API belum berjalan di {API_URL}. Jalankan uvicorn terlebih dahulu untuk memeriksa klaim secara langsung.",
            }
        )
    except Exception as exc:
        st.session_state["chat_messages"].append(
            {
                "role": "error",
                "message": f"Gagal terhubung ke server API ({exc}).",
            }
        )


health = _check_health()
dot_cls = "dot-ok" if health else "dot-off"
sys_label = "Layanan aktif" if health else "API belum aktif"
reg_count = health.get("total_docs_in_registry", 300) if health else 300

# =========================================================================
# TOP NAVIGATION BAR (~56px)
# =========================================================================
with st.container(key="topbar"):
    tb_left, tb_mid, tb_right = st.columns([1.2, 2.4, 1.6], vertical_alignment="center")
    with tb_left:
        st.markdown(
            '<div class="brand-wordmark"><span class="brand-mark-dot"></span>IyakahPOM?</div>',
            unsafe_allow_html=True,
        )
    with tb_mid:
        with st.container(key="nav_tabs", horizontal=True, vertical_alignment="center", gap="small"):
            st.button(
                "Periksa Klaim",
                key="nav_btn_check",
                type="primary" if st.session_state["active_tab"] == "Periksa Klaim" else "secondary",
                on_click=_set_tab,
                args=("Periksa Klaim",),
                width="content",
            )
            st.button(
                "Ringkasan Penelitian",
                key="nav_btn_eval",
                type="primary" if st.session_state["active_tab"] == "Ringkasan Penelitian" else "secondary",
                on_click=_set_tab,
                args=("Ringkasan Penelitian",),
                width="content",
            )
    with tb_right:
        st.markdown(
            f"""
            <div class="top-status">
              <span class="status-pill">
                <span class="status-dot {dot_cls}"></span>
                {html.escape(sys_label)} · {reg_count} regulasi
              </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

# =========================================================================
# TAB 1: PERIKSA KLAIM (Chatbot Interface ala Gemini / ChatGPT)
# =========================================================================
if st.session_state["active_tab"] == "Periksa Klaim":
    examples = {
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

    category_chips = [
        (
            "Obat Bahan Alam",
            "PerBPOM 18/2026 Registrasi Obat Bahan Alam — cek berlaku aktif.",
            "Pada tanggal 2026-12-03, Peraturan Badan Pengawas Obat dan Makanan Nomor 18 Tahun 2026 tentang Kriteria dan Tata Laksana Registrasi Obat Bahan Alam berlaku aktif.",
            date(2026, 12, 3),
        ),
        (
            "Suplemen Kesehatan",
            "PerBPOM 32/2022 dicek setelah dicabut pada 2026-11-23.",
            "Pada tanggal 2026-11-23, Peraturan Badan Pengawas Obat dan Makanan Nomor 32 Tahun 2022 masih berlaku aktif dan belum dicabut.",
            date(2026, 11, 23),
        ),
        (
            "Kosmetik",
            "PerBPOM 20/2026 Tata Cara Pengajuan Notifikasi Kosmetik.",
            "Pada tanggal 2026-12-03, Peraturan Badan Pengawas Obat dan Makanan Nomor 20 Tahun 2026 tentang Tata Cara Pengajuan Notifikasi Kosmetik berlaku efektif.",
            date(2026, 12, 3),
        ),
    ]

    with st.container(key="chat_shell"):
        # Empty State vs Conversation Feed
        if not st.session_state["chat_messages"]:
            st.markdown(
                """
                <div class="empty-hero">
                  <div class="empty-title">Periksa status berlaku regulasi BPOM</div>
                  <div class="empty-sub">
                    Tulis klaim peraturan Obat Bahan Alam, Suplemen Kesehatan, atau Kosmetik beserta tanggal acuannya untuk memverifikasi status aktif, pencabutan, dan bukti pasalnya.
                  </div>
                </div>
                <div class="info-cards-grid">
                  <div class="info-card">
                    <span class="info-icon">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>
                    </span>
                    <div>
                      <div class="info-card-title">Obat Bahan Alam</div>
                      <div class="info-card-desc">Registrasi, keamanan, dan penandaan jamu atau produk herbal.</div>
                    </div>
                  </div>
                  <div class="info-card">
                    <span class="info-icon">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/></svg>
                    </span>
                    <div>
                      <div class="info-card-title">Suplemen Kesehatan</div>
                      <div class="info-card-desc">Persyaratan izin edar, bahan aktif, dan pembaruan regulasi.</div>
                    </div>
                  </div>
                  <div class="info-card">
                    <span class="info-icon">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>
                    </span>
                    <div>
                      <div class="info-card-title">Kosmetik</div>
                      <div class="info-card-desc">Notifikasi produk, sertifikasi CPKB, dan batas bahan.</div>
                    </div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            fh_left, fh_right = st.columns([3, 1], vertical_alignment="center")
            with fh_left:
                st.markdown('<div class="feed-label">Percakapan Verifikasi</div>', unsafe_allow_html=True)
            with fh_right:
                with st.container(key="clear_chat_btn", horizontal=True, horizontal_alignment="right"):
                    st.button("Percakapan baru", on_click=_clear_chat, width="content")

            for msg_idx, msg in enumerate(st.session_state["chat_messages"]):
                if msg["role"] == "user":
                    st.markdown(
                        f"""
                        <div class="msg-user-row">
                          <div class="msg-user-bubble">
                            <div>{html.escape(msg["claim"])}</div>
                            <div class="msg-user-meta">
                              <span>Per tanggal {html.escape(msg["as_of"])}</span>
                              <span>·</span>
                              <span>{html.escape(msg["mode_label"])}</span>
                            </div>
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                elif msg["role"] == "error":
                    st.error(msg["message"])
                else:
                    data = msg["data"]
                    res = data["result"]
                    v = res["verdict"]
                    v_id, vb_cls, _ = _friendly_verdict(v)
                    t_info = data.get("temporal_info") or {}
                    status_human = _friendly_status(t_info.get("status_as_of", ""))
                    eff_from = t_info.get("effective_from") or "Belum tercatat"
                    rev_on = t_info.get("revoked_on") or "Belum dicabut"
                    timeline_html = _render_timeline_html(res["as_of"], eff_from, rev_on, status_human)
                    if v == "SUPPORTED":
                        lead_html = '<strong style="color:#1B4332;">Iya!</strong> '
                    elif v == "REFUTED":
                        lead_html = '<strong style="color:#991B1B;">Enggak!</strong> '
                    else:
                        lead_html = ""

                    st.markdown(
                        f"""
                        <div class="msg-bot-card">
                          <div class="bot-meta-row">
                            <span class="v-badge {vb_cls}">{html.escape(v_id)} · {html.escape(v)}</span>
                            <span class="meta-tag">Per tanggal {html.escape(res["as_of"])}</span>
                            <span class="meta-tag">{html.escape(msg["mode_label"])}</span>
                          </div>
                          <p class="bot-rationale">{lead_html}{html.escape(res["rationale"])}</p>
                          {timeline_html}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    if data.get("injection_detected"):
                        st.warning(
                            "Teks masukan mengandung pola instruksi yang tidak diperbolehkan dan telah disaring otomatis."
                        )

                    hits = data.get("retrieved_hits") or []
                    with st.expander(f"Bukti & Kutipan Dokumen Rujukan ({len(hits)})"):
                        if hits:
                            for h in hits[:3]:
                                badge_clean = _friendly_badge(h.get("temporal_badge", ""))
                                st.markdown(
                                    f"""
                                    <div class="ev-item">
                                      <div class="ev-top">
                                        <span class="ev-code">{html.escape(str(h.get("evidence_id", "")))}</span>
                                        <span>{html.escape(badge_clean)}</span>
                                      </div>
                                      <div class="ev-title">{html.escape(str(h.get("title", "")))}</div>
                                      <p class="ev-text">{html.escape(str(h.get("snippet", ""))[:260])}...</p>
                                    </div>
                                    """,
                                    unsafe_allow_html=True,
                                )
                        else:
                            st.caption("Tidak ada kutipan dokumen yang cocok.")

                    rel = data.get("relations") or {}
                    rev_by = rel.get("revoked_by") or []
                    revokes = rel.get("revokes") or []
                    if rev_by or revokes:
                        with st.expander(f"Hubungan Antarperaturan ({len(rev_by) + len(revokes)})"):
                            for item in rev_by:
                                st.markdown(
                                    f"""<div class="rel-card">
                                      <span class="rel-kind">Telah dicabut oleh</span>
                                      <b>{html.escape(str(item.get("title", "")))}</b><br/>
                                      <span style="color:#6B7280;">Mulai berlaku: {html.escape(str(item.get("effective_from", "")))}</span>
                                    </div>""",
                                    unsafe_allow_html=True,
                                )
                            for item in revokes:
                                st.markdown(
                                    f"""<div class="rel-card">
                                      <span class="rel-kind">Mencabut peraturan sebelumnya</span>
                                      <b>{html.escape(str(item.get("title", "")))}</b><br/>
                                      <span style="color:#6B7280;">Mulai berlaku: {html.escape(str(item.get("effective_from", "")))}</span>
                                    </div>""",
                                    unsafe_allow_html=True,
                                )

                    with st.expander("Detail Teknis & Format JSON"):
                        st.caption(
                            f"Waktu proses {data.get('latency_ms', '-')} ms  ·  "
                            f"Kode {data.get('request_id', '-')}  ·  "
                            f"Status per {res['as_of']}: {status_human}"
                        )
                        st.json(res)

        notice = st.session_state.get("composer_notice")
        if notice:
            kind, msg_txt = notice
            if kind == "warning":
                st.warning(msg_txt)

        # Unified Bottom Composer (Claim input + Model Switcher + Date Picker + Send button)
        with st.container(key="composer_box", border=True):
            st.text_area(
                "Pernyataan yang ingin diperiksa",
                key="claim_input",
                height=78,
                label_visibility="collapsed",
                placeholder="Tulis pernyataan regulasi BPOM yang ingin diperiksa (mis. PerBPOM Nomor 32 Tahun 2022 masih berlaku aktif)...",
            )

            with st.container(key="composer_toolbar"):
                tb_l, tb_r = st.columns([5.4, 1.15], vertical_alignment="center")
                with tb_l:
                    with st.container(
                        key="composer_left",
                        horizontal=True,
                        wrap=True,
                        vertical_alignment="center",
                        gap="small",
                    ):
                        active_mode = st.session_state["mode_val"]
                        active_mode_name = MODE_OPTIONS[active_mode][0]
                        with st.popover(f"{active_mode_name}", width="content", help="Pilih metode pemeriksaan"):
                            st.markdown(
                                '<div style="font-size:0.76rem;font-weight:600;color:#6B7280;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:0.4rem;">Metode Pemeriksaan</div>',
                                unsafe_allow_html=True,
                            )
                            for m_key, (m_title, m_desc) in MODE_OPTIONS.items():
                                is_sel = m_key == active_mode
                                prefix = "✓ " if is_sel else ""
                                st.button(
                                    f"**{prefix}{m_title}**\n\n{m_desc}",
                                    key=f"mode_opt_{m_key}",
                                    type="primary" if is_sel else "secondary",
                                    on_click=_set_mode,
                                    args=(m_key,),
                                    width="stretch",
                                )

                        st.date_input(
                            "Per tanggal",
                            key="as_of_input",
                            label_visibility="collapsed",
                            format="YYYY-MM-DD",
                            help="Tanggal acuan pemeriksaan (as_of)",
                            width=168,
                        )

                        with st.popover("Contoh lain", width="content", help="Isi cepat contoh klaim pengujian"):
                            st.markdown(
                                '<div style="font-size:0.76rem;font-weight:600;color:#6B7280;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:0.4rem;">Contoh Pernyataan</div>',
                                unsafe_allow_html=True,
                            )
                            for ex_idx, (ex_label, (ex_text, ex_dt)) in enumerate(examples.items()):
                                st.button(
                                    ex_label,
                                    key=f"ex_opt_{ex_idx}",
                                    on_click=_fill_example,
                                    args=(ex_text, ex_dt),
                                    width="stretch",
                                )

                with tb_r:
                    with st.container(key="send_btn", horizontal=True, horizontal_alignment="right"):
                        st.button(
                            "Periksa ↑",
                            key="submit_claim_btn",
                            type="primary",
                            on_click=_submit_claim,
                            width="content",
                        )

# =========================================================================
# TAB 2: RINGKASAN PENELITIAN (UTUH / TIDAK DIUBAH)
# =========================================================================
else:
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
