<p align="center"><img src="docs/0-hero.png" alt="Yukinoshita: Personal Image Manager untuk tim DB Image Kyou" width="100%"></p>

<h1 align="center">Yukinoshita</h1>

<p align="center"><b>Auto Skim kyou.id, persetujuan dari riwayat, laporan D2D otomatis, dan asisten Discord<br>untuk pekerjaan DB Image di Kyou</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/Tests-99%20passing-2ea44f?logo=pytest&logoColor=white" alt="Tests 99 passing">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white" alt="discord.py 2.7">
  <img src="https://img.shields.io/badge/Chrome%20Extension-MV3%20v0.9.0-4285F4?logo=googlechrome&logoColor=white" alt="Chrome Extension MV3 v0.9.0">
  <img src="https://img.shields.io/badge/AI-Gemini%20%2B%20Claude%20Haiku-8E75B2?logo=googlegemini&logoColor=white" alt="AI Gemini + Claude Haiku">
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white" alt="Platform Windows">
  <img src="https://img.shields.io/badge/License-MIT-blue" alt="License MIT">
</p>

<p align="center">
  <a href="#auto-skim">Auto Skim</a> •
  <a href="#cara-kerja-dan-hasil-uji">Hasil uji</a> •
  <a href="#fitur-lain">Fitur lain</a> •
  <a href="#struktur-folder">Struktur</a> •
  <a href="#persiapan">Persiapan</a> •
  <a href="#memasang-auto-skim">Memasang Auto Skim</a> •
  <a href="#data--privasi">Privasi</a>
</p>

---

**Yukinoshita** adalah asisten AI untuk pekerjaan DB Image di Kyou. Fitur utamanya **Auto Skim**: menilai
gambar utama figure, Nendoroid, dan merch di kyou.id, lalu menampilkan saran Checked / Revision langsung di
halamannya. Tidak ada yang ditandai sebelum kamu setujui. Di Discord, Yukinoshita juga membantu obrolan, riset,
plan kerja, dan laporan D2D harian. Memakai Claude Haiku 5.5, dengan Gemini sebagai cadangan.

> **Keamanan dan privasi:** repo ini tidak berisi token, API key, ID server, atau data kerja. Semuanya dibaca
> dari file lokal yang dikecualikan Git (`.env`, `bot_config.json`, `data/`, `extension/config.local.json`).
> Lihat [SECURITY.md](SECURITY.md).

## Auto Skim

![Jendela Yukinoshita: kartu oranye, hijau, dan abu-abu beserta panel status sesi](docs/1-mode-saran.png)

- **Jendela sendiri per kategori:** `/skim aksi:Mulai kategori:Keychain` membuka jendela kyou.id khusus
  Yukinoshita yang pindah halaman sendiri. Kamu tetap skim kategori lain di tabmu.
- **Saran di kartu:** oranye = Revision beserta alasannya, hijau = Checked, abu-abu = ragu, cek sendiri.
- **Setujui di riwayat:** Setujui atau Tolak per item atau sekaligus, untuk Revision dan Checked. Tab pekerja
  di belakang menandainya seperti kamu menekan tombolnya.
- **Aman dari salah timpa:** item yang sudah punya tanda dilewati, dan proses berhenti kalau satu gagal.
- **Laporan D2D otomatis:** jumlah Revision dan Checked masuk laporan jam 19:00.

Penilaian berjalan otomatis, tetapi **tanda Revision dan Checked baru dikirim setelah disetujui** (Checked
hanya lewat riwayat). Ragu tetap ditandai sendiri. Status: uji coba, hanya di PC Windows. Figure dan Nendoroid sudah
dipakai kerja; merch baru diuji dengan 9 gambar contoh dan belum lewat uji Bayangan.

### Riwayat

![Halaman riwayat skim](docs/2-riwayat.png)

### Cara kerja dan hasil uji

![Alur kerja, standar yang diperiksa, hasil uji, dan batasannya](docs/3-cara-kerja-dan-hasil.png)

Uji ulang 21 Desember 2026 dengan aturan terbaru (v5), item yang sama untuk kedua mesin. Dibandingkan dengan
tanda yang kamu buat sendiri di kyou.id:

| Diuji | Gemini 3.5 Flash-Lite | Claude Haiku 5.5 |
| --- | --- | --- |
| 116 figure: saran Revision tepat | 48 dari 64 | 53 dari 81 |
| 116 figure: saran Checked tepat | 23 dari 23 | 13 dari 14 |
| 116 figure: ragu | 29 | 21 |
| 5 Nendoroid bagus: dinilai Checked | 5 dari 5 | 1 dari 5 |
| 9 gambar contoh merch: tepat | 9 dari 9 | 9 dari 9 |
| Waktu per 10 item | ±11 detik | ±5 detik |

Sebagian item pernah dipakai menyetel aturan, dan gambar yang sudah diperbaiki setelah ditandai bisa terhitung
meleset. Gemini tetap bawaan karena saran Revision-nya lebih jarang salah dan Nendoroid-nya lebih akurat. Haiku
lebih cepat, tetapi terlalu sering menyarankan Revision. Pilih mesinnya lewat `/skim mesin:`. Haiku jalan 2 item
per panggilan, 10 panggilan sekaligus; Gemini 10 item per panggilan, satu per satu.

### Aturan per kategori

- **Prize / Scale Figure:** kolase 3 panel, panel besar zoom, panel kecil seluruh badan depan dan belakang
  (`skim_rules.md`).
- **Mini Figure / Nendoroid:** kolase 3 panel, semua panel seluruh badan (tangan atau alas terpotong tepi
  tetap boleh), tanpa dua panel berpose sama. Foto resmi boleh. Bukan kolase, panel setengah badan / wajah,
  atau pose kembar = Bad Main Image (`skim_rules_mini.md`).
- **Badge, Plush, Keychain, Acrylic Stand, Japanese Manga, Miscellaneous:** hanya ready stock. Gambar utama harus foto
  fisik berlatar kertas oranye terang. Masih gambar resmi = Perlu Foto Fisik + Bad Main Image. Kain,
  meja, atau oranye redup = Bad Main Image (`skim_rules_merch.md`). Warna latar diukur kode juga, kalau
  bertentangan dengan AI hasilnya ragu.
- Gambar cuma 1 = Image only 1 di semua kategori.

`/skim aksi:Mulai mode:Belajar` mencatat gambar dan tanda yang sudah ada sebagai contoh, tanpa memanggil
AI dan tanpa menandai.

Cara memasangnya ada di [Memasang Auto Skim](#memasang-auto-skim).

## Fitur lain

- **Obrolan:** mention `@Yukinoshita` atau `/tanya`. Bisa membaca gambar, PDF, dan file teks.
- **Riset:** `/riset` (cepat), `/riset_dalam` (lewat `agy`), `/ringkas` (teks atau tautan).
- **Plan kerja & D2D:** `/plan` untuk mode Full Skim / Full Revisi, `/laporan` untuk format D2D,
  dan laporan otomatis jam 19:00 WIB.
  Screening dan Skim Image di D2D diisi otomatis dari tandamu di kyou.id (Screening = jumlah Revision,
  Skim Image = jumlah Checked), dihitung sejak laporan sebelumnya. Jumlah yang kamu ketik sendiri tetap
  didahulukan. Hanya tanda dari Chrome yang memasang extension saat Yukinoshita sedang jalan.
- **Memori:** `/ingat`, `/pelajari`, `/memori`, `/memori_server`, `/konteks`.
- **Pengingat:** `/ingetin` dan pengingat istirahat di server terdaftar.
- **DM:** `/dm_mulai`, `/dm_selesai` (juga versi `_id`), dan `/rekap_chat`.
- **Akses PC (khusus owner):** `/pc`, `/build`, `/kuota`.
- **Lainnya:** `/model`, `/status`, `/reset`, `/bantuan`, `/matikan`.

Untuk sekarang bot khusus pemiliknya: orang lain hanya dibalas singkat. Claude dipakai lewat `claude -p`
dengan semua tool PC dimatikan (kecuali pencarian web). Kalau Claude terkena limit, chat otomatis pindah ke
Gemini. Balasan ke bot Rea dan DM yang dibuka lewat `/dm_mulai` selalu memakai Gemini.

## Struktur folder

```text
bot.py               Titik masuk (jangan diganti namanya, lihat catatan)
start_silent.vbs     Jalankan bot di latar belakang Windows
yukinoshita_bot/
  bot.py             Client Discord, command, plan kerja, dan Gemini
  pc_agent.py        Akses PC dan delegasi ke agy
  claude_client.py   Sambungan ke Claude Haiku lewat `claude -p`
  skim_agent.py      Penilai skim dan server lokal untuk extension
  chat_log.py        Catatan chat ke database aplikasi desktop Rea
  bot_telemetry.py   Status bot untuk aplikasi desktop Rea
  cli.py             Ngobrol dengan Yukinoshita lewat terminal
extension/           Extension Chrome untuk membaca kartu kyou.id
skim_rules.md        Aturan skim Prize / Scale Figure yang dikirim ke AI
skim_rules_merch.md  Aturan skim merch
skim_rules_mini.md   Aturan skim mini figure / Nendoroid
tools/               Skrip bantu
docs/                Gambar untuk README
tests/               Unit test
data/                Memori, plan, dan riwayat chat (tidak masuk git)
arsip/               File lama yang tidak dipakai kode (tidak masuk git)
bot_config.json      Pengaturan bot (tidak masuk git)
```

Catatan: `bot.py` dan `bot_config.json` harus tetap di folder utama karena dipakai
aplikasi desktop Rea. `bot.py` juga dipanggil oleh `start_silent.vbs`.

## Persiapan

1. Buat bot di Discord Developer Portal dan aktifkan **Message Content Intent**.
2. Undang bot ke server dengan scope `bot` dan `applications.commands`.
3. Salin `.env.example` menjadi `.env`, lalu isi `DISCORD_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN`,
   `GEMINI_API_KEY`, dan `OWNER_ID`. Token Claude dibuat dengan `claude setup-token` (perlu Claude Code).
4. Pasang dependency dan jalankan:

   ```powershell
   python -m pip install -r requirements.txt
   python bot.py
   ```

Bot ini dijalankan di PC Windows.

## Memasang Auto Skim

1. Jalankan bot di PC sekali. Bot membuat `extension/config.local.json` (token lokal, tidak masuk git).
2. Di `chrome://extensions`, aktifkan **Developer mode**, klik **Load unpacked**, pilih folder `extension/`.
3. Pasang Pillow: `python -m pip install pillow`. Tanpa ini bot tetap jalan, tapi panel kecil yang
   terpotong dan pita hitam lebih sering lolos.
4. Ketik `/skim aksi:Mulai kategori:Keychain`. Extension membuka jendela Chrome baru khusus Yukinoshita
   di filter itu dan pindah halaman sendiri setelah semua item di halaman dinilai. `stok:` kosong berarti
   merch Ready Stock dan figure semua stok. Merch Pre Order ditolak.
   - Jangan minimize jendela itu, karena Chrome memperlambat tab yang tidak terlihat.
   - Tabmu sendiri tidak diganggu. Kalau filter tab Yukinoshita diubah atau tabnya ditutup, sesi berhenti.
   - Kalau selesai, notifnya muncul di kiri bawah halaman kyou.id sampai ditutup.
   - Tanpa `kategori:`, skim jalan di tab mana pun yang kamu buka, seperti versi lama.
   - Tab Yukinoshita tidak punya tombol Setujui. Saran Revision-nya dikumpulkan di riwayat (lihat langkah 7).
5. Saran muncul di kartu: oranye = Revision, hijau = Checked, abu-abu = ragu. Lepas centang yang tidak
   setuju, lalu tekan **Setujui saran Revision**. Saran Checked disetujui dari riwayat, ragu ditandai sendiri.
6. **Pindah halaman otomatis** melewati halaman yang semua itemnya sudah ditandai, lalu berhenti di
   halaman yang masih ada item belum ditandai.
7. Riwayat semua item: klik ikon extension, atau `/skim aksi:Riwayat`. Tampilan awalnya **Perlu disetujui**:
   saran Revision dan Checked yang belum ditandai. Tiap item punya tombol **Setujui** dan **Tolak**, alasannya bisa
   dibuang dulu, dan beberapa item bisa dicentang lalu disetujui sekaligus. Yang disetujui ditandai satu
   per satu oleh **tab pekerja**: jendela kyou.id yang dibuka di belakang (jangan diminimize), mencari item lewat namanya, memilih
   kartu berdasarkan ID, lalu menekan Revision dan alasannya seperti kamu. Statusnya terlihat di riwayat.
   Yang ditolak tercatat di laporan. Akurasi: `/skim aksi:Laporan`.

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
