# Animasi loading (opsional)

Taruh video animasi loading Anda di folder ini dengan salah satu nama:

- `assets/loading.webm` (disarankan — mendukung latar transparan/alpha) — atau `loader.webm`
- `assets/loading.mp4` — atau `loader.mp4`
- `assets/loading.gif` — atau `loader.gif`

Jika ada beberapa file sekaligus, urutan prioritas yang dipakai: **webm → mp4 → gif**
(webm dipilih lebih dulu karena bisa berlatar transparan).

Jika file ada, loader chat otomatis memutarnya (loop, muted, autoplay, inline) di samping
teks fase (`Thinking...`, `Writing...`, `Reading...`) pada ukuran 52×52 px. Jika tidak ada,
aplikasi memakai animasi SVG bawaan (2 busur → tetesan → lingkaran berputar → menutup → jatuh).

File bawaan saat ini:
- `assets/loading.mp4` — video asli (latar hitam).
- `assets/loading.webm` — versi transparan (latar dihapus, crop persegi, 256×256, VP9 + alpha) dari video yang sama.

Catatan:
- Ukuran maksimum **12 MB** (video ditanam sebagai data-URI agar tetap jalan di Streamlit Cloud).
- Latar video sebaiknya transparan (webm) atau gelap (#0a0610) supaya menyatu dengan tema.
- Idealnya video persegi (1:1) dan berdurasi 2–6 detik agar loop-nya mulus.
