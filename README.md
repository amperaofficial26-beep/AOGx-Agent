# AO — Asisten AI by AOGI

Aplikasi chat Streamlit satu halaman untuk **AO**, asisten AI buatan **AOGI (Ampera Official Group Indonesia, Palembang)**. Otaknya adalah model `AO_Qwen3VL_Agent_v1` (Qwen3-VL-4B + Unsloth) yang berjalan di Google Colab GPU T4 dan diakses lewat URL publik Gradio `.gradio.live`.

Fitur: chat, tulis kode, analisis gambar/PDF/file teks, dan tool calling mandiri (`web_search`, `read_url`, `edit_file`) tanpa API pihak ketiga berbayar.

## Struktur

| File | Fungsi |
|---|---|
| `app.py` | UI chat Streamlit, animasi thinking, parsing `<tool_call>`, mode simulasi S/C/A/AF |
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

## Mode Simulasi (tanpa Colab)

Biar bisa mencoba tampilan chat, animasi *thinking*, dan log aktivitas tanpa menyalakan Colab, aplikasi punya **mode Simulasi** yang aktif secara default (bisa dimatikan lewat toggle **Simulasi (tanpa Colab)** di popover **Pengaturan**).

Balasan dibuat lokal dan diberi penanda _"Simulasi lokal"_. Perintah dikenali dari awal pesan (huruf besar/kecil bebas):

| Kode | Fungsi | Log aktivitas yang muncul | Contoh |
|---|---|---|---|
| **S** | Sapaan | `Thinking...` → menyusun sapaan | `S halo AO` |
| **C** | Buatkan kode | `Thinking...` → `Writing...` (diff + file siap unduh) | `C buatkan fungsi palindrom` |
| **A** | Analisa gambar | `Reading...` (dimensi, format, warna dominan, kecerahan dari gambar terlampir) | `A baca gambar ini` + lampirkan gambar |
| **AF** | Analisa file | `Reading...` (jumlah baris/kata + cuplikan awal file terlampir) | `AF ringkas file ini` + lampirkan file |

- Kalau perintah tidak dikenali, AO membalas dengan panduan singkat perintah simulasi. Pesan berisi lampiran gambar/file juga otomatis diarahkan ke `A`/`AF`.
- Setiap fase loading di mode simulasi berjalan **3 detik** (`_sim_step` default `delay=3.0`; perintah `S` = satu fase `Thinking...`). Kecepatan bisa diatur lewat variabel lingkungan `AO_SIM_SPEED` (mis. `AO_SIM_SPEED=0.3` untuk uji otomatis, `0` tanpa jeda).
- Matikan toggle simulasi untuk kembali memakai model di Colab (tetap butuh URL `.gradio.live`).

## Catatan pemakaian

- Lampiran diunggah dari popover **Lampirkan** (ikon paperclip di kolom input, isinya **Tambahkan gambar** / **Tambahkan file**). Begitu dipilih, **preview** kartu lampiran (thumbnail gambar atau ikon ekstensi + nama + ukuran) langsung muncul di **atas kolom input**, lengkap dengan tombol ✕ untuk menghapus semua lampiran. Lampiran terkirim **bersama pesan berikutnya**, lalu pindah ke gelembung pesan pengguna (di kanan). Gambar hanya dilihat model pada pesan itu; untuk bertanya lagi tentang gambar yang sama, unggah ulang.
- Gelembung chat: AO di **kiri** tapi **tanpa bubble** — jawaban AO mengalir langsung di atas latar chat (tanpa kotak/latar panel), sedangkan pesan pengguna tetap di **kanan** dalam bubble ungu. Avatar AI dihapus (tanpa ikon), avatar pengguna tetap ada.
- **Pakai video sendiri (opsional)**: taruh file animasi di `assets/loading.webm` (disarankan — mendukung latar transparan), atau `assets/loading.mp4` / `.gif` (boleh juga bernama `loader.*`). Bila ada beberapa file, urutan prioritas: **webm → mp4 → gif**. Loader otomatis memutar video itu (loop, muted, autoplay, inline) di samping teks fase dengan ukuran **40×40 px** (orb 32×32 px di dalamnya); kalau tidak ada file, aplikasi memakai animasi SVG di bawah. Ukuran maks. 12 MB, sebaiknya persegi 1:1 dan 2–6 detik. Lihat `assets/README.md`.
- Animasi loading bawaan (SVG berurutan, loop 5,6 detik): dua busur tumbuh **dari bawah** membentuk lingkaran → **tetesan naik** ke tengah lingkaran → lingkaran **berputar 2 kali** mengitari titik di tengah → kedua busur **menutup dan menghilang** → titik **jatuh ke bawah** → ulang dari awal. Orb dirender **sekali per jawaban** di iframe sendiri (key `ldrow`), sedangkan label fase (`Thinking...`, `Writing...`, `Reading...`) di-update di luar iframe — jadi animasi **tidak mengulang dari awal saat ganti fase**, melainkan berlanjut mulus. Teks label memakai glow berjalan; mendukung `prefers-reduced-motion` (versi statis).
- Log proses **live tanpa kotak**: baris loader (`st.container(key="ldrow", horizontal=True)`) berisi orb/video loader dalam iframe 40×40 (CSS loader di-*inject* ke dalam iframe juga, jadi animasinya identik) + **label fase glow warna-warni** di sebelahnya. Baris log (centang + detail) dirender di bawah baris loader, bukan di dalamnya. Saat selesai, setiap baris ditandai centang hijau; tombol kirim berubah menjadi tombol stop selama proses berjalan.
- Saat proses berjalan, klik tombol stop menghentikan proses; tekan **Enter** untuk mengirim pesan (Shift+Enter menambah baris baru).
- Butuh **Streamlit ≥ 1.48** karena memakai `st.container(horizontal=...)`, `border=False`, dan `st.popover`.
- `edit_file` bekerja pada file teks/kode yang sudah diunggah (maks. 8000 karakter). Hasil edit tersimpan di memori sesi dan bisa diunduh lewat tombol di bawah jawaban.
- `read_url` hanya menerima `http`/`https` dan menolak alamat jaringan privat/localhost.
- Kontrak API: `messages_json`, `image_file`, `temperature` (0,4), `max_new_tokens` (512) ke `/chat`. Nama parameter di `app.py` dan `colab_server.py` harus tetap sama.
