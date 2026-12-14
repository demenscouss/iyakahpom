"""
Script untuk memverifikasi koneksi ke Qdrant Cloud.
Membaca konfigurasi dari file .env dan melakukan pengecekan autentikasi & konektivitas.
"""

import os
import sys
from pathlib import Path

# 1. Pengecekan ketersediaan dependensi
try:
    from dotenv import load_dotenv
except ImportError:
    print("[!] Library 'python-dotenv' belum terpasang.")
    print("    Jalankan perintah: pip install python-dotenv")
    sys.exit(1)

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
except ImportError:
    print("[!] Library 'qdrant-client' belum terpasang.")
    print("    Jalankan perintah: pip install qdrant-client")
    sys.exit(1)


def check_qdrant_connection():
    # 2. Lokasi file .env di root project
    env_path = Path(__file__).resolve().parents[2] / ".env"
    
    if not env_path.exists():
        print(f"[ERROR] File .env tidak ditemukan di: {env_path}")
        print("        Pastikan file .env ada di root direktori project.")
        return

    # Muat environment variable dari .env
    load_dotenv(dotenv_path=env_path)
    url = os.getenv("QDRANT_URL")
    api_key = os.getenv("QDRANT_API_KEY")

    print("=" * 60)
    print("  Uji Koneksi Qdrant Cloud")
    print("=" * 60)

    # 3. Validasi nilai environment variables
    if not url:
        print("[ERROR] Variabel 'QDRANT_URL' tidak ditemukan di .env!")
        return
    if not api_key:
        print("[ERROR] Variabel 'QDRANT_API_KEY' tidak ditemukan di .env!")
        return

    # Masking API key saat dicetak ke terminal demi keamanan
    masked_key = f"{api_key[:10]}...{api_key[-6:]}" if len(api_key) > 16 else "***"
    print(f"[*] Target Endpoint : {url}")
    print(f"[*] API Key         : {masked_key}")
    print("[*] Menghubungi Qdrant Cloud...")

    # 4. Inisialisasi client dan tes request
    try:
        client = QdrantClient(url=url, api_key=api_key, timeout=10)
        
        # get_collections() mengirim HTTP GET request ke /collections di Qdrant
        # Ini menguji apakah URL dapat dijangkau dan API Key valid.
        response = client.get_collections()
        collections = response.collections

        print("\n" + "=" * 60)
        print("[SUKSES] Koneksi ke Qdrant Cloud berhasil terhubung!")
        print(f"[*] Jumlah koleksi (collections) saat ini : {len(collections)}")
        
        if collections:
            print("[*] Daftar koleksi:")
            for col in collections:
                print(f"    - {col.name}")
        else:
            print("    (Cluster masih kosong, belum ada koleksi dibuat)")
        print("=" * 60)

    except UnexpectedResponse as e:
        print("\n" + "=" * 60)
        print(f"[GAGAL] Respon tidak sesuai (Status Code: {e.status_code}):")
        if e.status_code == 401 or e.status_code == 403:
            print("    Penyebab: API Key salah, kedaluwarsa, atau tidak punya izin akses.")
        else:
            print(f"    Detail: {e}")
        print("=" * 60)

    except ResponseHandlingException as e:
        print("\n" + "=" * 60)
        print("[GAGAL] Tidak dapat menghubungi server / timeout:")
        print("    Penyebab: Periksa koneksi internet atau format QDRANT_URL.")
        print(f"    Detail: {e}")
        print("=" * 60)

    except Exception as e:
        print("\n" + "=" * 60)
        print(f"[GAGAL] Terjadi kesalahan lain: {type(e).__name__} - {e}")
        print("=" * 60)


if __name__ == "__main__":
    check_qdrant_connection()
