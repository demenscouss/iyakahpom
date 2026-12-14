"""
Stage 1->2 Data Audit, Corpus Lock, and Temporal Validity Table Builder.

Outputs:
  1. data/manifests/corpus_manifest_v1.json   (locked 300-doc manifest + SHA-256)
  2. data/manifests/validity.csv              (structured temporal validity & relations)
  3. data/manifests/focus_theme_docs.csv      (filtered view of Obat Bahan Alam, Suplemen, Kosmetik)
  4. data/manifests/extraction_audit_clean.csv (properly RFC-4180 quoted extraction audit)
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_DIR = ROOT / "data" / "manifests"
DOCS_PATH = MANIFEST_DIR / "documents.jsonl"

MONTH_ID = {
    "jan": 1, "januari": 1,
    "feb": 2, "februari": 2,
    "mar": 3, "maret": 3,
    "apr": 4, "april": 4,
    "mei": 5, "may": 5,
    "jun": 6, "juni": 6,
    "jul": 7, "juli": 7,
    "agu": 8, "agustus": 8, "aug": 8,
    "sep": 9, "september": 9, "sept": 9,
    "okt": 10, "oktober": 10, "oct": 10,
    "nov": 11, "november": 11,
    "des": 12, "desember": 12, "dec": 12,
}

# Focus theme keywords (checked on title after removing "Badan Pengawas Obat dan Makanan")
SUBTHEME_KEYWORDS = {
    "obat_bahan_alam": ["bahan alam", "obat tradisional", "jamu", "herbal", "fitofarmaka", "kuasi"],
    "suplemen_kesehatan": ["suplemen kesehatan", "suplemen"],
    "kosmetik": ["kosmetik", "kosmetika"],
}


def strip_bpom_prefix(title: str) -> str:
    return re.sub(
        r"^(peraturan|keputusan|surat edaran)\s+(kepala\s+)?"
        r"badan\s+pengawas\s+obat\s+dan\s+makanan(\s+republik\s+indonesia)?"
        r"(\s+nomor\s+\S+\s+tahun\s+\d{4})?\s*(tentang\s*)?",
        "",
        title or "",
        flags=re.I,
    ).strip()


def classify_theme(title: str) -> tuple[bool, list[str]]:
    cleaned = strip_bpom_prefix(title).lower()
    matched = [
        sub for sub, kws in SUBTHEME_KEYWORDS.items()
        if any(kw in cleaned for kw in kws)
    ]
    return (len(matched) > 0), matched


def parse_id_date(raw: str) -> date | None:
    if not raw or raw.strip() in {"-", "", "None", "null"}:
        return None
    s = raw.strip()
    # Try ISO first
    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
    if m_iso:
        return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
    # Try "23 Okt 2026"
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", s)
    if m:
        day = int(m.group(1))
        mon = MONTH_ID.get(m.group(2).lower())
        yr = int(m.group(3))
        if mon:
            try:
                return date(yr, mon, day)
            except ValueError:
                return None
    return None


def resolve_effective_date(
    raw_disahkan: str, raw_diundangkan: str, tahun_str: str
) -> tuple[str, bool, str]:
    """
    Returns (effective_from_iso, has_anomaly, audit_note).
    Rule:
      - In Indonesian regulation law, PerBPOM takes effect on tanggal_diundangkan
        (unless missing, e.g. Keputusan Kepala BPOM -> use tanggal_disahkan).
      - If tanggal_diundangkan < tanggal_disahkan, detect JDIH portal MM/DD swap
        (e.g. 11 Mar 2026 actually 03 Nov 2026 when disahkan is 23 Okt 2026).
    """
    d_sah = parse_id_date(raw_disahkan)
    d_und = parse_id_date(raw_diundangkan)

    if d_und and d_sah:
        if d_und >= d_sah:
            return d_und.isoformat(), False, "ok:diundangkan"
        # Anomaly: diundangkan < disahkan
        if d_und.day <= 12 and d_und.month <= 31:
            try:
                swapped = date(d_und.year, d_und.day, d_und.month)
                if swapped >= d_sah:
                    return (
                        swapped.isoformat(),
                        True,
                        f"fixed_portal_mmdd_swap:raw_diundangkan={raw_diundangkan}->swapped={swapped.isoformat()}",
                    )
            except ValueError:
                pass
        return (
            d_sah.isoformat(),
            True,
            f"anomaly_diundangkan_lt_disahkan:raw_diundangkan={raw_diundangkan};used_disahkan={d_sah.isoformat()}",
        )
    if d_und:
        return d_und.isoformat(), False, "ok:diundangkan_only"
    if d_sah:
        return d_sah.isoformat(), False, "ok:disahkan_only"
    if tahun_str and tahun_str.isdigit():
        return f"{tahun_str}-01-01", True, "fallback_year_only"
    return "", True, "missing_all_dates"


def extract_reg_refs(text: str) -> list[tuple[str, str]]:
    """Extract (nomor, tahun) pairs from relation text like 'Nomor 32 Tahun 2022'."""
    refs = []
    for m in re.finditer(r"Nomor\s+([A-Za-z0-9./-]+)\s+Tahun\s+(\d{4})", text or "", flags=re.I):
        refs.append((m.group(1).strip().rstrip(".,"), m.group(2).strip()))
    return refs


def split_status_clauses(status_portal: str) -> dict[str, str]:
    s = (status_portal or "").strip()
    base = "Unknown"
    if re.match(r"^Tidak\s+Berlaku", s, flags=re.I):
        base = "Tidak Berlaku"
    elif re.match(r"^Berlaku", s, flags=re.I):
        base = "Berlaku"

    # Extract clauses after keywords
    m_revoked_by = re.search(
        r"Dicabut\s+Oleh\s+(.*?)(?=\b(?:Mencabut|Mengubah|Diubah\s+Oleh)\b|$)", s, flags=re.I
    )
    m_revokes = re.search(
        r"Mencabut\s+(.*?)(?=\b(?:Dicabut\s+Oleh|Mengubah|Diubah\s+Oleh)\b|$)", s, flags=re.I
    )
    m_amends = re.search(
        r"Mengubah\s+(.*?)(?=\b(?:Dicabut\s+Oleh|Mencabut|Diubah\s+Oleh)\b|$)", s, flags=re.I
    )
    m_amended_by = re.search(
        r"Diubah\s+Oleh\s+(.*?)(?=\b(?:Dicabut\s+Oleh|Mencabut|Mengubah)\b|$)", s, flags=re.I
    )
    return {
        "base": base,
        "revoked_by_text": m_revoked_by.group(1).strip() if m_revoked_by else "",
        "revokes_text": m_revokes.group(1).strip() if m_revokes else "",
        "amends_text": m_amends.group(1).strip() if m_amends else "",
        "amended_by_text": m_amended_by.group(1).strip() if m_amended_by else "",
    }


def main() -> None:
    docs: list[dict[str, Any]] = [
        json.loads(line) for line in DOCS_PATH.open("r", encoding="utf-8") if line.strip()
    ]
    print(f"Loaded {len(docs)} documents from {DOCS_PATH.name}")

    # Build lookup index (nomor_lower, tahun) -> list[document_id]
    reg_lookup: dict[tuple[str, str], list[str]] = {}
    for d in docs:
        m = d["metadata"]
        key = (str(m.get("nomor", "")).strip().lower(), str(m.get("tahun", "")).strip())
        if key[0] and key[1]:
            reg_lookup.setdefault(key, []).append(d["document_id"])

    records: dict[str, dict[str, Any]] = {}
    audit_rows: list[dict[str, Any]] = []

    for d in docs:
        did = d["document_id"]
        m = d["metadata"]
        pages = d.get("pages", [])
        total_chars = sum(len(p.get("text", "")) for p in pages)

        in_focus, subthemes = classify_theme(m.get("title", ""))
        eff_date, date_anom, date_note = resolve_effective_date(
            m.get("tanggal_disahkan", ""),
            m.get("tanggal_diundangkan", ""),
            str(m.get("tahun", "")),
        )
        clauses = split_status_clauses(m.get("status_portal", ""))

        def link_refs(clause_text: str) -> list[str]:
            linked = []
            for num, yr in extract_reg_refs(clause_text):
                for target_id in reg_lookup.get((num.lower(), yr), []):
                    if target_id != did and target_id not in linked:
                        linked.append(target_id)
            return linked

        records[did] = {
            "document_id": did,
            "title": m.get("title", ""),
            "jenis": m.get("jenis", ""),
            "nomor": str(m.get("nomor", "")),
            "tahun": str(m.get("tahun", "")),
            "in_focus_theme": in_focus,
            "focus_subthemes": "|".join(subthemes) if subthemes else "other",
            "effective_from": eff_date,
            "tanggal_disahkan_raw": m.get("tanggal_disahkan", ""),
            "tanggal_diundangkan_raw": m.get("tanggal_diundangkan", ""),
            "status_portal_base": clauses["base"],
            "revoked_on": "",
            "revoked_by_doc_ids": link_refs(clauses["revoked_by_text"]),
            "revoked_by_text": clauses["revoked_by_text"],
            "revokes_doc_ids": link_refs(clauses["revokes_text"]),
            "revokes_text": clauses["revokes_text"],
            "amends_doc_ids": link_refs(clauses["amends_text"]),
            "amends_text": clauses["amends_text"],
            "amended_by_doc_ids": link_refs(clauses["amended_by_text"]),
            "amended_by_text": clauses["amended_by_text"],
            "date_anomaly": date_anom,
            "audit_note": date_note,
            "sha256": m.get("sha256", ""),
            "pages": len(pages),
            "characters": total_chars,
            "detail_url": m.get("detail_url", ""),
            "pdf_url": m.get("pdf_url", ""),
        }

        audit_rows.append({
            "document_id": did,
            "title": m.get("title", ""),
            "jenis": m.get("jenis", ""),
            "nomor": str(m.get("nomor", "")),
            "tahun": str(m.get("tahun", "")),
            "sha256": m.get("sha256", ""),
            "pages": len(pages),
            "characters": total_chars,
            "extraction_status": "success" if total_chars > 100 else "low_text",
            "in_focus_theme": in_focus,
            "focus_subthemes": "|".join(subthemes) if subthemes else "other",
            "date_anomaly": date_anom,
        })

    # Reciprocal cross-linking: if Doc B revokes Doc A, ensure Doc A knows revoked_by = B & revoked_on = B.effective_from
    for did, rec in records.items():
        for target_id in rec["revokes_doc_ids"]:
            target = records[target_id]
            if did not in target["revoked_by_doc_ids"]:
                target["revoked_by_doc_ids"].append(did)
                if not target["revoked_by_text"]:
                    target["revoked_by_text"] = rec["title"]
            if rec["effective_from"]:
                if not target["revoked_on"] or rec["effective_from"] < target["revoked_on"]:
                    target["revoked_on"] = rec["effective_from"]

        for target_id in rec["amends_doc_ids"]:
            target = records[target_id]
            if did not in target["amended_by_doc_ids"]:
                target["amended_by_doc_ids"].append(did)

    # Also fill revoked_on from linked revoked_by_doc_ids if not yet set
    for did, rec in records.items():
        if not rec["revoked_on"] and rec["revoked_by_doc_ids"]:
            dates = [records[rid]["effective_from"] for rid in rec["revoked_by_doc_ids"] if records[rid]["effective_from"]]
            if dates:
                rec["revoked_on"] = min(dates)

    # 1. Write validity.csv
    validity_fields = [
        "document_id", "title", "jenis", "nomor", "tahun",
        "in_focus_theme", "focus_subthemes",
        "effective_from", "revoked_on", "status_portal_base",
        "revoked_by_doc_ids", "revoked_by_text",
        "revokes_doc_ids", "revokes_text",
        "amends_doc_ids", "amends_text",
        "amended_by_doc_ids", "amended_by_text",
        "tanggal_disahkan_raw", "tanggal_diundangkan_raw",
        "date_anomaly", "audit_note",
    ]
    validity_path = MANIFEST_DIR / "validity.csv"
    with validity_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=validity_fields, quoting=csv.QUOTE_ALL)
        w.writeheader()
        for rec in records.values():
            row = dict(rec)
            for k in ["revoked_by_doc_ids", "revokes_doc_ids", "amends_doc_ids", "amended_by_doc_ids"]:
                row[k] = "|".join(row[k])
            w.writerow({k: row[k] for k in validity_fields})

    # 2. Write focus_theme_docs.csv (easy reference for benchmark creation)
    focus_path = MANIFEST_DIR / "focus_theme_docs.csv"
    with focus_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=validity_fields, quoting=csv.QUOTE_ALL)
        w.writeheader()
        for rec in records.values():
            if rec["in_focus_theme"]:
                row = dict(rec)
                for k in ["revoked_by_doc_ids", "revokes_doc_ids", "amends_doc_ids", "amended_by_doc_ids"]:
                    row[k] = "|".join(row[k])
                w.writerow({k: row[k] for k in validity_fields})

    # 3. Write extraction_audit_clean.csv
    clean_audit_path = MANIFEST_DIR / "extraction_audit_clean.csv"
    with clean_audit_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(audit_rows[0].keys()), quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(audit_rows)

    # 4. Write locked corpus_manifest_v1.json
    sorted_hashes = sorted(r["sha256"] for r in records.values())
    corpus_sha256 = hashlib.sha256("\n".join(sorted_hashes).encode("utf-8")).hexdigest()
    focus_count = sum(1 for r in records.values() if r["in_focus_theme"])
    anomaly_count = sum(1 for r in records.values() if r["date_anomaly"])
    linked_revocations = sum(1 for r in records.values() if r["revoked_by_doc_ids"] or r["revokes_doc_ids"])

    manifest = {
        "manifest_version": "v1.0",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_portal": "https://jdih.pom.go.id",
        "license_and_reuse_note": (
            "Dokumen peraturan perundang-undangan publik Pemerintah RI (JDIH BPOM) — "
            "berdasarkan UU No. 28 Tahun 2014 tentang Hak Cipta Pasal 43 huruf a, "
            "pengumuman/distribusi/penggandaan peraturan perundang-undangan tidak dianggap pelanggaran hak cipta "
            "dengan tetap mencantumkan sumber resmi dan tidak mengubah isi dokumen. "
            "Digunakan semata-mata untuk penelitian akademik mata kuliah NLP & IR."
        ),
        "total_documents": len(records),
        "focus_theme": "Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik",
        "focus_theme_documents": focus_count,
        "date_anomalies_detected_and_resolved": anomaly_count,
        "documents_with_linked_revocations": linked_revocations,
        "qdrant_collection": "bpom_regulations",
        "embedding_model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "embedding_input_format": "plain_text",
        "corpus_aggregate_sha256": corpus_sha256,
        "documents": [
            {
                "document_id": r["document_id"],
                "sha256": r["sha256"],
                "title": r["title"],
                "jenis": r["jenis"],
                "nomor": r["nomor"],
                "tahun": r["tahun"],
                "effective_from": r["effective_from"],
                "revoked_on": r["revoked_on"],
                "in_focus_theme": r["in_focus_theme"],
                "focus_subthemes": r["focus_subthemes"],
                "pages": r["pages"],
                "characters": r["characters"],
                "detail_url": r["detail_url"],
            }
            for r in records.values()
        ],
    }
    manifest_path = MANIFEST_DIR / "corpus_manifest_v1.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== SUMMARY ===")
    print(f"Total locked docs        : {len(records)}")
    print(f"Focus theme docs         : {focus_count}")
    print(f"Date anomalies resolved  : {anomaly_count}")
    print(f"Linked revocations       : {linked_revocations}")
    print(f"Aggregate Corpus SHA-256 : {corpus_sha256[:16]}...")
    print("Files written:")
    for p in [validity_path, focus_path, clean_audit_path, manifest_path]:
        print(f"  - {p.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
