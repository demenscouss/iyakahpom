# ADR 001 — Pemilihan Stack Open-Weight, Tema Fokus & Strategi Index

**Status:** Approved  
**Tanggal:** 2026-12-14  

## 1. Konteks
Proyek akhir **BPOMCheck** (Use Case C: *Temporal Fact-Checking*) menuntut eksperimen terkontrol **B0–B6**, ablation **A1–A7**, repeatability 3 run, dan 20 kasus red-team menggunakan komputasi terbatas (Laptop Lokal + Google Colab Free T4 GPU).

## 2. Keputusan Desain (Status SETARA sesuai `NLP_IR.pdf` §1.1)
1. **Base Generator Seragam (B0–B6): `Qwen/Qwen2.5-3B-Instruct` (4-bit NF4 via `bitsandbytes`)**
   - *Alasan:* Open-weight, dukungan Bahasa Indonesia & format JSON sangat baik, muat nyaman di 1x T4 15GB VRAM baik saat inferensi maupun training QLoRA (`r=16`), serta mematuhi ketentuan `NLP_IR.pdf` §1.2 (kelas 0.5B–3B) dan §4 (base model identik B0–B5).
2. **Dense Index & Embedder: Qdrant Cloud (`bpom_regulations`) + `paraphrase-multilingual-MiniLM-L12-v2` (384-dim, plain text)**
   - *Alasan:* 31.365 chunk dari 300 dokumen telah terindeks dengan payload index (`jenis`, `document_id`, `evidence_id`, `tahun`). Verifikasi cosine similarity menghasilkan `0.999998`, memastikan 100% konsistensi query-time.
3. **Sparse Index (BM25): Custom Inverted-Index BM25Okapi Lokal (`src/bpomcheck/bm25_index.py`)**
   - *Alasan:* Mempertahankan token angka peraturan (`19/2026`, `32/2022`) dan ambang batas desimal (`0,05`) dengan latensi kueri milidetik di CPU lokal tanpa membebani kuota Qdrant Cloud.
4. **Strategi Korpus 300 Dokumen + Fokus 1 Tema Evaluasi**
   - *Alasan:* Seluruh 300 dokumen JDIH BPOM tetap dipertahankan di index (memenuhi syarat WAJIB ≥300 dokumen dan bertindak sebagai *realistic distractor pool*). Pembuatan benchmark (105 klaim), anotasi 2 orang + adjudikasi, dan validasi temporal mendalam difokuskan pada 57 dokumen bertema **Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik** (29 di antaranya memiliki relasi pencabutan/perubahan aktif lintas tahun 2020–2026).
5. **Audit Anomali Tanggal Portal JDIH (`validity.csv`)**
   - *Temuan:* Ditemukan 18 anomali tanggal pada metadata portal di mana `tanggal_diundangkan < tanggal_disahkan` (contoh: PerBPOM 18/2026 & 19/2026 disahkan `23 Okt 2026` namun `diundangkan` tertulis `11 Mar 2026` akibat pertukaran format `03/11/2026` vs `11/03/2026`).
   - *Mitigasi:* `scripts/build_manifests.py` mendeteksi dan mencatat setiap anomali (`date_anomaly=True`, `audit_note`), mengoreksi swap DD/MM–MM/DD secara transparan, serta melakukan *reciprocal cross-linking* agar pencabutan dari peraturan baru otomatis memperbarui `revoked_on` peraturan lama.
