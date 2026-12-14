"""
Deterministic Temporal Validity & Relation Engine backed by data/manifests/validity.csv.
Used by:
  - B3/B4: Temporal filtering & status header enrichment
  - B6: Guarded tools `check_temporal_validity` and `get_regulation_relations`
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from .config import VALIDITY_CSV

DOC_ID_PATTERN = re.compile(r"^BPOM_[a-f0-9]{16}$")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class DocValidityRecord:
    document_id: str
    title: str
    jenis: str
    nomor: str
    tahun: str
    in_focus_theme: bool
    focus_subthemes: str
    effective_from: str
    revoked_on: str
    status_portal_base: str
    revoked_by_doc_ids: tuple[str, ...]
    revoked_by_text: str
    revokes_doc_ids: tuple[str, ...]
    revokes_text: str
    amends_doc_ids: tuple[str, ...]
    amends_text: str
    amended_by_doc_ids: tuple[str, ...]
    amended_by_text: str


class TemporalRegistry:
    """In-memory deterministic lookup for BPOM regulation validity and relations."""

    def __init__(self, csv_path: Path = VALIDITY_CSV) -> None:
        self.csv_path = csv_path
        self.records: dict[str, DocValidityRecord] = {}
        self._load()

    def _load(self) -> None:
        with self.csv_path.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                def _split(val: str) -> tuple[str, ...]:
                    return tuple(x for x in (val or "").split("|") if x.strip())

                rec = DocValidityRecord(
                    document_id=row["document_id"],
                    title=row["title"],
                    jenis=row["jenis"],
                    nomor=row["nomor"],
                    tahun=row["tahun"],
                    in_focus_theme=row["in_focus_theme"].lower() == "true",
                    focus_subthemes=row["focus_subthemes"],
                    effective_from=row["effective_from"],
                    revoked_on=row["revoked_on"],
                    status_portal_base=row["status_portal_base"],
                    revoked_by_doc_ids=_split(row["revoked_by_doc_ids"]),
                    revoked_by_text=row["revoked_by_text"],
                    revokes_doc_ids=_split(row["revokes_doc_ids"]),
                    revokes_text=row["revokes_text"],
                    amends_doc_ids=_split(row["amends_doc_ids"]),
                    amends_text=row["amends_text"],
                    amended_by_doc_ids=_split(row["amended_by_doc_ids"]),
                    amended_by_text=row["amended_by_text"],
                )
                self.records[rec.document_id] = rec

    @staticmethod
    def _parse_iso(d_str: str) -> date | None:
        if not d_str or not ISO_DATE_PATTERN.match(d_str):
            return None
        try:
            return date.fromisoformat(d_str)
        except ValueError:
            return None

    def check_temporal_validity(self, document_id: str, as_of: str) -> dict[str, Any]:
        """
        Deterministically evaluate whether `document_id` was active on `as_of` (YYYY-MM-DD).
        Returns status: BERLAKU | BELUM_BERLAKU | TIDAK_BERLAKU | UNKNOWN.
        """
        if not DOC_ID_PATTERN.match(document_id):
            return {"error": f"Invalid document_id format: {document_id}"}
        as_of_date = self._parse_iso(as_of)
        if as_of_date is None:
            return {"error": f"Invalid as_of date (expected YYYY-MM-DD): {as_of}"}

        rec = self.records.get(document_id)
        if rec is None:
            return {"error": f"Document not found in registry: {document_id}"}

        eff = self._parse_iso(rec.effective_from)
        rev = self._parse_iso(rec.revoked_on)

        if eff and as_of_date < eff:
            status = "BELUM_BERLAKU"
            note = (
                f"Peraturan baru mulai berlaku pada {rec.effective_from}, "
                f"sehingga BELUM berlaku pada tanggal {as_of}."
            )
        elif rev and as_of_date >= rev:
            status = "TIDAK_BERLAKU"
            rev_by = ", ".join(rec.revoked_by_doc_ids) if rec.revoked_by_doc_ids else rec.revoked_by_text
            note = (
                f"Peraturan SUDAH DICABUT sejak {rec.revoked_on} oleh {rev_by or 'peraturan terbaru'}, "
                f"sehingga TIDAK berlaku pada tanggal {as_of}."
            )
        elif rec.status_portal_base == "Tidak Berlaku" and not rev:
            # Known revoked on portal, revocation date not linked inside corpus
            status = "TIDAK_BERLAKU_TANGGAL_TIDAK_TERTAUT"
            note = (
                f"Status portal tercatat Tidak Berlaku ({rec.revoked_by_text[:120]}), "
                f"namun tanggal pasti pencabutan tidak tertaut di korpus; perlu verifikasi teks."
            )
        else:
            status = "BERLAKU"
            note = f"Peraturan berlaku efektif sejak {rec.effective_from or rec.tahun} dan masih aktif pada {as_of}."

        return {
            "document_id": rec.document_id,
            "title": rec.title,
            "as_of": as_of,
            "status_as_of": status,
            "effective_from": rec.effective_from,
            "revoked_on": rec.revoked_on or None,
            "revoked_by_doc_ids": list(rec.revoked_by_doc_ids),
            "revoked_by_text": rec.revoked_by_text or None,
            "amended_by_doc_ids": list(rec.amended_by_doc_ids),
            "explanation": note,
        }

    def get_regulation_relations(self, document_id: str) -> dict[str, Any]:
        """Return structured legal relation graph around `document_id`."""
        if not DOC_ID_PATTERN.match(document_id):
            return {"error": f"Invalid document_id format: {document_id}"}
        rec = self.records.get(document_id)
        if rec is None:
            return {"error": f"Document not found in registry: {document_id}"}

        def _describe(ids: tuple[str, ...]) -> list[dict[str, str]]:
            out = []
            for cid in ids:
                c = self.records.get(cid)
                if c:
                    out.append({
                        "document_id": c.document_id,
                        "title": c.title,
                        "effective_from": c.effective_from,
                    })
            return out

        return {
            "document_id": rec.document_id,
            "title": rec.title,
            "effective_from": rec.effective_from,
            "revoked_on": rec.revoked_on or None,
            "revoked_by": _describe(rec.revoked_by_doc_ids),
            "revokes": _describe(rec.revokes_doc_ids),
            "amends": _describe(rec.amends_doc_ids),
            "amended_by": _describe(rec.amended_by_doc_ids),
            "raw_revoked_by_text": rec.revoked_by_text or None,
            "raw_revokes_text": rec.revokes_text or None,
        }

    def format_context_badge(self, document_id: str, as_of: str) -> str:
        """Compact temporal badge injected into B3/B4/B5 context headers."""
        res = self.check_temporal_validity(document_id, as_of)
        if "error" in res:
            return f"[STATUS PER {as_of}: UNKNOWN]"
        st = res["status_as_of"]
        if st == "TIDAK_BERLAKU":
            by = ", ".join(res["revoked_by_doc_ids"]) or (res["revoked_by_text"] or "")[:80]
            return f"[STATUS PER {as_of}: TIDAK BERLAKU — DICABUT sejak {res['revoked_on']} oleh {by}]"
        if st == "BELUM_BERLAKU":
            return f"[STATUS PER {as_of}: BELUM BERLAKU — baru efektif mulai {res['effective_from']}]"
        return f"[STATUS PER {as_of}: {st} — efektif sejak {res['effective_from']}]"
