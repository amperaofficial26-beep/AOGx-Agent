# Animasi loading (opsional)

Taruh video animasi loading Anda di folder ini dengan salah satu nama:

- `assets/loading.mp4` (disarankan) — atau `loader.mp4`
- `assets/loading.webm` — atau `loader.webm`
- `assets/loading.gif` — atau `loader.gif`

Jika file ada, loader chat otomatis memutarnya (loop, muted, autoplay, inline) di samping
teks fase (`Thinking...`, `Writing...`, `Reading...`). Jika tidak ada, aplikasi memakai
animasi SVG bawaan (2 busur → tetesan → lingkaran berputar → menutup → jatuh).

Catatan:
- Ukuran maksimum **12 MB** (video ditanam sebagai data-URI agar tetap jalan di Streamlit Cloud).
- Latar video sebaiknya transparan atau gelap (#0a0610) supaya menyatu dengan tema.
- Idealnya video persegi (1:1) dan berdurasi 2–6 detik agar loop-nya mulus.
