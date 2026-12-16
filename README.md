# AO — Asisten AI by AOGI

Aplikasi chat Streamlit satu halaman untuk **AO**, asisten AI buatan **AOGI (Ampera Official Group Indonesia, Palembang)**. Otaknya adalah model `AO_Qwen3VL_Agent_v1` (Qwen3-VL-4B + Unsloth) yang berjalan di Google Colab GPU T4 dan diakses lewat URL publik Gradio `.gradio.live`.

Fitur: chat, tulis kode, analisis gambar/PDF/file teks, dan tool calling mandiri (`web_search`, `read_url`, `edit_file`) tanpa API pihak ketiga berbayar.

## Struktur

| File | Fungsi |
|---|---|
| `app.py` | UI chat Streamlit, animasi thinking, parsing `<tool_call>` |
| `tools.py` | `web_search` (ddgs), `read_url` (requests + BeautifulSoup), `edit_file` |
| `colab_server.py` | Server Gradio untuk Colab (`api_name="/chat"`) |
| `requirements.txt` | Dependensi aplikasi Streamlit |
| `.streamlit/config.toml` | Tema gelap |

## 1. Jalankan server di Google Colab

1. Buka Colab, pilih **Runtime → Change runtime type → T4 GPU**.
2. Pastikan folder model ada di `MyDrive/AO_Qwen3VL_Agent_v1`.
3. Unggah `colab_server.py` ke Colab, lalu di sel baru jalankan:
   ```python
   %run colab_server.py
   ```
   Izinkan akses Google Drive saat diminta. Script memasang `unsloth` bila belum ada.
4. Tunggu hingga muncul `Running on public URL: https://xxxx.gradio.live`, lalu salin URL tersebut. Biarkan sel tetap berjalan.

> URL `.gradio.live` berubah setiap sesi dan kedaluwarsa bila Colab terputus. Jika AO tidak menjawab, jalankan ulang server dan tempel URL baru.

## 2. Jalankan aplikasi Streamlit

Lokal:
```bash
pip install -r requirements.txt
streamlit run app.py
```
Buka **⚙️ Kontrol** di pojok kanan atas, tempel URL `.gradio.live`, lalu mulai chat.

## 3. Deploy ke Streamlit Community Cloud

1. Push repositori ini ke GitHub.
2. Di [share.streamlit.io](https://share.streamlit.io) buat app baru dengan main file `app.py`.
3. Di **Settings → Secrets** isi:
   ```toml
   COLAB_API_URL = "https://xxxx.gradio.live"
   ```
   Perbarui secret ini setiap kali URL Colab berubah, atau tempel URL langsung di ⚙️ Kontrol.

## Catatan pemakaian

- Tombol **Gambar** / **File** ada langsung di kolom input (bukan popup). File yang dipilih tampil sebagai chip di kolom chat bersama pesan dan terkirim **bersama pesan berikutnya**; setelah terkirim, chip pindah ke gelembung pesan pengguna (di kanan). Gambar hanya dilihat model pada pesan itu; untuk bertanya lagi tentang gambar yang sama, unggah ulang.
- Gelembung chat: AO di **kiri**, pengguna di **kanan**. Animasi *thinking* memakai tiga titik gradien yang memantul.
- `edit_file` bekerja pada file teks/kode yang sudah diunggah (maks. 8000 karakter). Hasil edit tersimpan di memori sesi dan bisa diunduh lewat tombol di bawah jawaban.
- `read_url` hanya menerima `http`/`https` dan menolak alamat jaringan privat/localhost.
- Kontrak API: `messages_json`, `image_file`, `temperature` (0,4), `max_new_tokens` (512) ke `/chat`. Nama parameter di `app.py` dan `colab_server.py` harus tetap sama.
- Memerlukan **Streamlit ≥ 1.48** (memakai `st.container(horizontal=...)`).
