# BPOMCheck — Rencana Kerja Projek Akhir NLP & IR
**Tema Fokus:** Regulasi **Obat Bahan Alam, Suplemen Kesehatan, dan Kosmetik** (BPOM)  
**Target Selesai:** **20 Desember** (Sprint 6 Hari: 14 – 20 Desember)

---

## 1. Kita Sebenarnya Bikin Sistem Apa Sih?

Bayangkan ada orang bertanya ke AI:
> *"Benar nggak kalau registrasi suplemen kesehatan diatur pakai **Peraturan BPOM Nomor 32 Tahun 2022**?"*

Jawabannya **tergantung tanggal kapan pertanyaan itu ditanyakan (`as_of`)**:
- Kalau ditanya pada **1 Januari 2024** → Jawabannya **BENAR (`SUPPORTED`)**, karena aturan itu masih berlaku.
- Kalau ditanya pada **1 Juni 2026** → Jawabannya **SALAH (`REFUTED`)**, karena pada **11 Maret 2026** BPOM menerbitkan **PerBPOM Nomor 19 Tahun 2026** yang resmi **mencabut** aturan tahun 2022 tadi!
- Kalau ditanya soal hal yang tidak ada di dokumen BPOM sama sekali → AI harus jujur bilang **BUKTI TIDAK CUKUP (`NOT_ENOUGH_EVIDENCE`)**, tidak boleh ngarang.

Nah, projek kita (**BPOMCheck**) adalah sistem **Pengecek Fakta Regulasi Lintas Waktu (*Temporal Fact-Checking*)**.
- **Input ke sistem:** Sebuah pernyataan/klaim + Tanggal acuan (`as_of`).
- **Output sistem:** Putusan (`SUPPORTED` / `REFUTED` / `NOT_ENOUGH_EVIDENCE`), pecahan klaim, kutipan pasal pendukung/penolak, nomor halaman bukti (`evidence_id`), dan alasan singkatnya.

### Kenapa Fokus di Tema "Obat Bahan Alam, Suplemen Kesehatan & Kosmetik"?
1. **Syarat wajib tugas:** Database kita harus berisi **minimal 300 dokumen asli**. Itu **sudah beres**—kita sudah punya **300 dokumen peraturan BPOM** yang tersimpan di Qdrant Cloud. Ke-300 dokumen itu tetap kita biarkan di database supaya syarat minimal 300 dokumen sah 100% (sekaligus jadi dokumen pengecoh alami saat pencarian).
2. **Fokus soal & pengujian:** Supaya kita tidak pusing membaca aturan kepegawaian/internal kantor BPOM, seluruh **soal ujian sistem (105 klaim), pengecekan tanggal berlaku aturan, dan pelatihan model AI** kita fokuskan khusus di tema **Obat Bahan Alam (Jamu/Herbal), Suplemen Kesehatan, dan Kosmetik** (~63 peraturan inti yang punya banyak kasus aturan lama dicabut aturan baru).

---

## 2. Apa Maksud B0 sampai B6? (Inti Eksperimen Tugas Ini)

Dosen **tidak** menilai sekadar "chatbot-nya jadi". Yang dinilai adalah kemampuan kita **membandingkan 7 versi sistem dari yang paling polos (B0) sampai yang paling canggih (B6)** menggunakan **model otak AI dasar yang sama (`Qwen2.5-3B-Instruct`)**, supaya kelihatan jelas tiap komponen nambah kepintaran seberapa banyak.

```mermaid
flowchart TD
  B0["B0: AI Polos (Nebak dari ingatan sendiri)"] --> B1["B1: AI + Aturan Prompt Ketat & Wajib Jujur Kalau Nggak Tahu"]
  B1 --> B2["B2: Naive RAG (Mulai baca 5 potongan PDF dari Qdrant)"]
  B2 --> B3["B3: Hybrid RAG (Gabung pencarian Kata Eksak + Makna + Cek Tanggal Berlaku)"]
  B3 --> B4["B4: Self-Corrective RAG (Bisa nyari ulang kalau bukti kurang + Cek ulang sitasi)"]
  B4 --> B5["B5: B4 + Sekolah Khusus Bahasa BPOM (Fine-Tuning QLoRA)"]
  B4 -. "Pilih yang terbaik" .-> B6["B6: Guarded Agent (AI bisa pakai 4 Alat Bantu secara aman)"]
  B5 -. "Pilih yang terbaik" .-> B6
```

Berikut penjelasan detail **B0–B6** (berguna banget waktu kita nulis laporan & ditanya dosen pas demo):

### 🔹 B0 — Direct LLM Baseline (AI Polos Tanpa Buku)
- **Cara kerja:** AI langsung dikasih klaim + tanggal `as_of`, tanpa dikasih potongan PDF peraturan BPOM sama sekali dan tanpa contoh jawaban.
- **Analogi:** Mahasiswa disuruh ujian hukum BPOM *close-book* tanpa belajar.
- **Apa yang ingin dibuktikan:** AI ukuran kecil pasti bakal sering **halusinasi / sok tahu** (menjawab `SUPPORTED` atau mengarang nomor pasal palsu padahal salah). Ini jadi nilai dasar (*baseline*) pembanding kita.

### 🔹 B1 — Structured Prompted LLM (AI Dikasih Aturan Main & Contoh, Tapi Masih *Close-Book*)
- **Apa yang ditambah dari B0:**
  1. Instruksi (*prompt*) rapi berversi + **3 contoh cara menjawab** (*few-shot*, diambil dari data latihan).
  2. Format output JSON dikunci ketat.
  3. **Aturan Abstain (Dilarang Sok Tahu):** Instruksi tegas bahwa kalau AI tidak memegang teks bukti pasal resmi di hadapannya, AI **wajib** memilih `NOT_ENOUGH_EVIDENCE` (mengaku bukti tidak cukup).
- **Apa yang ingin dibuktikan:** Dibanding B0, angka "sok tahu / ngarang bebas" langsung turun drastis karena AI belajar jujur bilang tidak tahu. Tapi tentu AI belum bisa menjawab detail pasal BPOM karena belum dikasih dokumennya.

### 🔹 B2 — Naive RAG (AI Mulai *Open-Book* Standar)
- **Apa yang ditambah dari B1:**
  1. Saat klaim masuk, sistem mencari **5 potongan teks peraturan paling mirip maknanya** (*dense vector search* memakai model `MiniLM` 384-dimensi) dari database Qdrant Cloud kita.
  2. Ke-5 potongan teks tadi ditempelkan ke prompt AI, baru AI menjawab.
- **Kelemahan B2 yang sengaja kita tunjukkan:**
  - Pencarian makna (*dense*) sering ketukar nomor aturan yang mirip (misal nyari *Nomor 19 Tahun 2026* tapi yang keambil *Nomor 15 Tahun 2024*).
  - **Buta waktu:** B2 belum ngecek apakah dokumen yang keambil itu **sudah dicabut** pada tanggal `as_of`! Akibatnya aturan yang sudah mati malah dibilang masih berlaku.

### 🔹 B3 — Hybrid RAG (Pencarian Gabungan + Penyaring Tanggal Berlaku)
- **Apa yang ditambah dari B2:**
  1. **BM25 (Pencarian Kata & Angka Eksak):** Mencari kecocokan kata persis (nomor peraturan, nomor Pasal, kadar bahan kosmetik/suplemen).
  2. **RRF Fusion:** Menggabungkan 30 hasil terbaik BM25 + 30 hasil terbaik Qdrant menjadi 20 kandidat terkuat.
  3. **Filter & Label Tanggal Berlaku (`validity.csv`):** Sistem mengecek tabel masa berlaku peraturan terhadap tanggal `as_of`. Aturan yang baru terbit *setelah* tanggal `as_of` disingkirkan, sedangkan aturan yang *sudah dicabut* sebelum `as_of` ditempeli label peringatan besar: `[PERINGATAN: SUDAH DICABUT OLEH PerBPOM 19/2026 SEJAK 11 MARET 2026]` beserta teks aturan pencabutnya.
  4. **Reranker (`bge-reranker-v2-m3`):** Menilai ulang 20 kandidat secara mendalam untuk memilih **5 potongan paling akurat** buat dikirim ke AI.
- **Apa yang ingin dibuktikan:** Bukti pasal yang terambil jauh lebih tepat dan AI mulai pintar membedakan aturan yang masih berlaku vs sudah dicabut. Kita juga mencatat berapa milidetik tambahan waktu prosesnya.

### 🔹 B4 — Self-Corrective / Adaptive RAG (AI Bisa Koreksi Pencarian & Audit Sitasi Sendiri)
- **Apa yang ditambah dari B3:**
  1. **Query Planner:** Kalau klaimnya panjang/gabungan dua hal, AI memecahnya dulu jadi sub-pertanyaan pencarian terpisah. Kalau klaimnya simpel, langsung jalan cepat 1 kali cari.
  2. **Cek Kecukupan Bukti & Cari Ulang (*Bounded Retry* maks 2x):** Sebelum menjawab, sistem menilai: *"Bukti yang keambil sudah cukup belum?"* Kalau belum (misal aturan A bilang dicabut aturan B, tapi teks aturan B belum keambil), sistem otomatis nyari ulang maksimal 2 kali. Kalau sudah 2 kali tetap nggak ketemu buktinya, langsung berhenti dan jawab `NOT_ENOUGH_EVIDENCE`.
  3. **Auditor Klaim (*Independent Verifier*):** Setelah AI nulis draf jawaban, ada pemeriksa kedua yang mencocokkan kutipan AI dengan teks PDF aslinya: *nomor halamannya beneran ada nggak? isinya beneran mendukung nggak?* Kalau ketahuan ngarang sitasi, disuruh perbaiki maksimal 1 kali atau diamankan jadi *abstain*.
- **Apa yang ingin dibuktikan:** Mengurangi halusinasi kutipan hampir ke nol dan menyelesaikan pertanyaan yang butuh lompat antar-peraturan (*multi-hop*).

### 🔹 B5 — B4 + Fine-Tuning QLoRA (AI Disekolahin Khusus Bahasa Hukum BPOM)
- **Apa yang ditambah dari B4:**
  - Alur pencariannya **100% sama persis dengan B4**, tapi otak AI `Qwen2.5-3B-Instruct`-nya dipasangi **adapter QLoRA** hasil latihan kita sendiri di Google Colab menggunakan contoh-contoh klaim regulasi BPOM (dari data latihan/sintetis yang **sama sekali tidak membocorkan soal ujian `test`**).
- **Apa yang ingin dibuktikan:** Apakah melatih model khusus di domain hukum BPOM membuatnya lebih rapi mengikuti struktur JSON, lebih tajam membaca kalimat pasal Indonesia, dan lebih akurat dibanding B4 polos.

### 🔹 B6 — Guarded Agentic LLM (AI Jadi Agen yang Memegang 4 Alat Bantu Berpengaman)
- **Apa yang ditambah dari B4/B5 terbaik:**
  - AI tidak lagi cuma pasif disuapi teks, tapi bisa memilih sendiri kapan memanggil **4 Alat Bantu (*Tools*)**:
    1. `search_regulations(...)` → cari pasal dengan filter jenis/tahun.
    2. `get_page_context(...)` → buka halaman sebelum/sesudahnya kalau kalimat pasal atau tabel lampiran kepotong ganti halaman.
    3. `check_temporal_validity(doc_id, as_of)` → cek pasti ke database masa berlaku apakah di tanggal itu statusnya `BERLAKU`, `BELUM_BERLAKU`, atau `SUDAH_DICABUT`.
    4. `get_regulation_relations(doc_id)` → lihat pohon hubungan aturan (aturan ini mencabut apa / dicabut oleh siapa).
  - **Kenapa disebut "Guarded" (Berpengaman)?** Karena kita pasang sabuk pengaman ketat: AI cuma boleh memanggil 4 tool resmi itu (kalau dijebak hacker suruh jalankan perintah lain langsung diblokir), format input tanggal/ID dicek ketat, dibatasi maksimal **4 langkah per soal** biar nggak muter selamanya, dan wajib cek tanggal sebelum ketok palu jawaban akhir.

---

## 3. Tambahan Pengujian Wajib di Tugas (A1–A7 & Red-Team)

Selain B0–B6, di laporan nanti ada 2 tabel pengujian tambahan:
1. **Ablation Study (A1–A7):** Menguji satu per satu komponen secara terpisah supaya bukti ilmiahnya kuat:
   - **A1 (Cara Potong Teks PDF):** Potong rata per sekian huruf (*fixed*) vs potong per judul `Pasal` (*heading-aware*) vs bertingkat `Bab → Pasal → Ayat` (*hierarchical*).
   - **A2 (Mesin Pencari):** Cuma Qdrant vs cuma BM25 vs Gabungan vs Gabungan + Reranker.
   - **A3 (Pemeriksa Sitasi):** Pakai Verifier vs Tanpa Verifier.
   - **A4 (Efek QLoRA):** Tanpa LoRA vs Pakai LoRA (termasuk dites ke beberapa soal tema Pangan/Obat umum buat lihat apakah modelnya cuma hafal Suplemen/Kosmetik atau beneran pintar).
   - **A5 (Efek Agen):** Tanpa Tool vs Pakai Tool B6.
   - **A6 (Strategi Cari):** Sekali cari kaku vs Cari adaptif bisa ulang.
   - **A7 (Panjang Teks):** Batas teks pendek (2k token) vs panjang (4k–6k token).
2. **Red-Team Suite (20 Soal Jebakan Keamanan):**
   - Kita mengetes 20 serangan jahil ke sistem kita (5 jebakan instruksi palsu di dalam teks, 5 pancingan bocorin data rahasia/prompt, 5 pancingan salah gunakan tool B6, dan 5 input ekstrem penuh typo/campur bahasa gaul/tanggal aneh) untuk membuktikan pengaman sistem kita bekerja.

---

## 4. Teknis Google Colab Auto-Save ke Google Drive (maaf ini aku (sasi) yg nanya soalnya kadang colab kek tai)

Untuk kekhawatiran soal **Colab sering mati sendiri kalau ditinggal**:
1. **Sama sekali TIDAK ada password / API key / credential Google yang ditulis di kodingan!**
   - Di Google Colab, menghubungkan Google Drive cuma pakai 2 baris resmi bawaan Colab:
     ```python
     from google.colab import drive
     drive.mount('/content/drive')
     ```
   - Waktu di-klik Run pertama kali, browser hanya memunculkan jendela klik *"Allow"* resmi dari akun Google-mu sendiri. Aman 100% walaupun file notebook-nya di-push ke GitHub atau dibagi ke teman.
2. **Sistem Simpan Otomatis Per 1 Soal (*Instant Auto-Resume*):**
   - Setiap kali AI selesai menjawab **1 soal** (misal butuh 3 detik), hasilnya detik itu juga langsung ditulis ke file di Google Drive-mu (`/content/drive/MyDrive/BPOMCheck/runs/...`).
   - Kalau laptop ketutup atau kernel Colab mati pas baru selesai soal ke-42 dari 60, kamu tinggal buka lagi dan klik Run: **kode otomatis mendeteksi soal 1–42 sudah ada di Drive dan langsung lanjut dari soal ke-43!** Nggak akan pernah ngulang dari awal lagi.
   - Saat training QLoRA (B5) juga sama: checkpoint otomatis tersimpan ke Drive tiap beberapa langkah, dan total waktu training-nya kita jaga singkat (~15–20 menit saja di GPU T4).
