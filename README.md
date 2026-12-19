# Yukinoshita Discord Bot

Asisten AI untuk pekerjaan DB Image di Kyou. Fitur utamanya **Auto Skim**: menilai gambar utama
figure di kyou.id dan menampilkan saran Checked / Revision langsung di halamannya. Di Discord,
Yukinoshita juga membantu obrolan, riset, plan kerja, dan laporan harian. Memakai Gemini API.

## Auto Skim

![Mode saran: kartu oranye, hijau, dan abu-abu beserta panel Yukinoshita](docs/1-mode-saran.png)

- **Saran di kartu:** oranye = Revision beserta alasannya, hijau = Checked, abu-abu = ragu, cek sendiri.
- **Setujui sekaligus:** satu klik menandai semua saran Revision yang tercentang di halaman.
- **Pindah halaman otomatis:** melewati halaman yang sudah beres, berhenti di halaman yang masih ada
  item belum ditandai.
- **Aman dari salah timpa:** item yang sudah punya tanda dilewati, dan proses berhenti kalau satu gagal.
- **Riwayat dan laporan:** semua hasil bisa dicek lagi, disaring, dan diambil sebagai CSV.

Penilaian berjalan otomatis, tetapi **tanda Revision baru dikirim setelah disetujui**. Checked dan ragu
tetap ditandai sendiri. Status: uji coba, khusus Prize Figure dan Scale Figure, hanya di PC Windows.

### Riwayat

![Halaman riwayat skim](docs/2-riwayat.png)

### Cara kerja dan hasil uji

![Alur kerja, standar yang diperiksa, hasil uji, dan batasannya](docs/3-cara-kerja-dan-hasil.png)

Uji 62 item Prize Figure (19 Desember 2026): 33 dari 36 saran Revision dan 7 dari 9 saran Checked sesuai
penilaian staf, 17 item ragu. Aturannya sudah diperbaiki setelah itu, tetapi belum diuji ulang dengan item baru.

Cara memasangnya ada di [Memasang Auto Skim](#memasang-auto-skim).

## Fitur lain

- **Obrolan:** mention `@Yukinoshita` atau `/tanya`. Bisa membaca gambar, PDF, dan file teks.
- **Riset:** `/riset` (cepat), `/riset_dalam` (lewat `agy`), `/ringkas` (teks atau tautan).
- **Plan kerja & D2D:** `/plan` untuk mode Full Skim / Full Revisi, `/laporan` untuk format D2D,
  dan laporan otomatis jam 19:00 WIB.
- **Memori:** `/ingat`, `/pelajari`, `/memori`, `/memori_server`, `/konteks`.
- **Pengingat:** `/ingetin` dan pengingat istirahat di server terdaftar.
- **DM:** `/dm_mulai`, `/dm_selesai` (juga versi `_id`), dan `/rekap_chat`.
- **Akses PC (khusus owner):** `/pc`, `/build`, `/kuota`.
- **Lainnya:** `/model`, `/status`, `/reset`, `/bantuan`, `/matikan`.

Bot otomatis pindah ke API key atau model Gemini lain saat terkena limit.

## Struktur folder

```text
bot.py               Titik masuk (jangan diganti namanya, lihat catatan)
start_silent.vbs     Jalankan bot di latar belakang Windows
yukinoshita_bot/
  bot.py             Client Discord, command, plan kerja, dan Gemini
  pc_agent.py        Akses PC dan delegasi ke agy
  skim_agent.py      Penilai skim dan server lokal untuk extension
  chat_log.py        Catatan chat ke database aplikasi desktop Rea
  bot_telemetry.py   Status bot untuk aplikasi desktop Rea
  cli.py             Ngobrol dengan Yukinoshita lewat terminal
extension/           Extension Chrome untuk membaca kartu kyou.id
skim_rules.md        Aturan skim yang dikirim ke Gemini
tools/               Skrip bantu
docs/                Gambar untuk README
tests/               Unit test
data/                Memori, plan, dan riwayat chat (tidak masuk git)
arsip/               File lama yang tidak dipakai kode (tidak masuk git)
bot_config.json      Pengaturan bot (tidak masuk git)
```

Catatan: `bot.py` dan `bot_config.json` harus tetap di folder utama karena dipakai
aplikasi desktop Rea. `bot.py` juga dipanggil oleh Termux dan `start_silent.vbs`.

## Persiapan

1. Buat bot di Discord Developer Portal dan aktifkan **Message Content Intent**.
2. Undang bot ke server dengan scope `bot` dan `applications.commands`.
3. Salin `.env.example` menjadi `.env`, lalu isi `DISCORD_TOKEN`, `GEMINI_API_KEY`, dan `OWNER_ID`.
4. Pasang dependency dan jalankan:

   ```powershell
   python -m pip install -r requirements.txt
   python bot.py
   ```

Di Termux perintahnya sama. `/pc`, `/build`, dan `/riset_dalam` hanya untuk PC Windows.

## Memasang Auto Skim

1. Jalankan bot di PC sekali. Bot membuat `extension/config.local.json` (token lokal, tidak masuk git).
2. Di `chrome://extensions`, aktifkan **Developer mode**, klik **Load unpacked**, pilih folder `extension/`.
3. Pasang Pillow: `python -m pip install pillow`. Tanpa ini bot tetap jalan, tapi panel kecil yang
   terpotong dan pita hitam lebih sering lolos.
4. Ketik `/skim aksi:Mulai`, lalu buka filter Scale Figure atau Prize Figure di kyou.id.
5. Saran muncul di kartu: oranye = Revision, hijau = Checked, abu-abu = ragu. Lepas centang yang tidak
   setuju, lalu tekan **Setujui saran Revision**. Checked dan ragu tetap ditandai sendiri.
6. **Pindah halaman otomatis** melewati halaman yang semua itemnya sudah ditandai, lalu berhenti di
   halaman yang masih ada item belum ditandai.
7. Riwayat semua item: klik ikon extension, atau `/skim aksi:Riwayat`. Akurasi: `/skim aksi:Laporan`.

Pakai `mode:Bayangan` untuk menyembunyikan saran saat menguji akurasi. Bot tidak pernah menandai tanpa
tombol setuju, melewati item yang sudah punya tanda, dan berhenti di kegagalan pertama.

Hasil disimpan di `data/skim.sqlite3`. Model dan batas request harian diatur lewat
`YUKINOSHITA_SKIM_MODELS` dan `YUKINOSHITA_SKIM_MAX_REQUESTS`.

## Perintah lain

```powershell
python -m yukinoshita_bot.cli            # chat lewat terminal
python bot.py --import-chat-history      # impor riwayat chat ke aplikasi Rea
python -m unittest discover -s tests     # jalankan test
```

## Data & privasi

`.env`, `bot_config.json`, `data/`, dan `arsip/` berisi token atau data pribadi dan
sudah dikecualikan di `.gitignore`, begitu juga `extension/config.local.json`. Cadangkan sendiri kalau
pindah perangkat, karena tidak ikut ter-clone dari GitHub. Jangan upload lewat web GitHub, karena cara itu
mengabaikan `.gitignore`.
