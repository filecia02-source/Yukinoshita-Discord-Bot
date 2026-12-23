<p align="center"><img src="docs/0-hero.png" alt="Yukinoshita memeriksa gambarnya, kamu yang memutuskan" width="100%"></p>

<h1 align="center">Yukinoshita</h1>

<p align="center"><b>Yukinoshita memeriksa gambarnya. Kamu yang memutuskan.</b><br>Auto Skim untuk kyou.id, progress KPI, dan laporan harian, semuanya dari Discord.</p>

<p align="center">
  <img src="https://img.shields.io/badge/Tests-161%20passing-2ea44f?logo=pytest&logoColor=white" alt="Tests 161 passing">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white" alt="discord.py 2.7">
  <img src="https://img.shields.io/badge/Chrome%20Extension-MV3-4285F4?logo=googlechrome&logoColor=white" alt="Chrome Extension MV3">
  <img src="https://img.shields.io/badge/AI-Claude%20Haiku%20%2B%20Gemini-8E75B2" alt="AI Claude Haiku + Gemini">
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6" alt="Platform Windows">
  <img src="https://img.shields.io/badge/License-MIT-blue" alt="License MIT">
</p>

<p align="center">
  <a href="#auto-skim">Auto Skim</a> •
  <a href="#hasil-uji">Hasil uji</a> •
  <a href="#cara-pakai">Cara pakai</a> •
  <a href="#pemasangan">Pemasangan</a> •
  <a href="#tanya-data-lewat-obrolan">Tanya data</a> •
  <a href="#fitur-discord-lainnya">Fitur Discord lainnya</a> •
  <a href="#keamanan-dan-privasi">Privasi</a>
</p>

---

Mengecek ratusan gambar produk satu per satu itu melelahkan, dan yang keliru gampang terlewat. Yukinoshita membuka
halamannya, memeriksa tiap gambar utama, lalu menyarankan **Checked** atau **Revision** lengkap dengan alasannya. Kamu
tinggal mengecek dan menyetujui.

- **Skim per kategori.** Figure, Nendoroid, merch, dan manga, masing-masing dengan standarnya sendiri.
- **Kamu pegang keputusan akhir.** Revision selalu menunggu persetujuanmu. Checked juga, kecuali kamu menyalakan
  Checked otomatis.
- **Laporan terisi sendiri.** Jumlah Checked dan Revision langsung masuk ke D2D jam 19:00.

Bentuknya bot Discord dan extension Chrome, dibuat untuk pekerjaan DB Image di Kyou.

## Auto Skim

![Alur Auto Skim dari Discord sampai laporan, beserta pengamannya](docs/3-cara-kerja.png)

### 1. Pilih kategori, sisanya jalan sendiri

Satu perintah di Discord, lalu Yukinoshita membuka jendela Chrome-nya sendiri, menilai semua kartu, dan pindah ke
halaman berikutnya. Tabmu tidak diganggu.

![Jendela Yukinoshita dengan saran Revision, Checked, dan ragu di kartu item](docs/1-mode-saran.png)

| Warna | Arti |
| --- | --- |
| Oranye | **Revision**: ada yang perlu diperbaiki, alasannya tertulis di kartu |
| Hijau | **Checked**: gambar sudah sesuai standar |
| Abu-abu | **Ragu**: Yukinoshita tidak yakin, jadi kamu yang memutuskan |

### 2. Cek sekilas, setujui sekaligus

Semua saran terkumpul di satu halaman. Saring per kategori, tanggal, atau alasan, pilih yang sudah kamu cek, lalu
setujui atau tolak bersamaan. Ada alasan yang kurang pas? Klik untuk membuangnya.

![Halaman riwayat disaring ke Acrylic Stand dengan tiga item dipilih](docs/2-riwayat.png)

Begitu disetujui, tab pekerja menandainya di kyou.id satu per satu. Kamu bisa lanjut mengecek yang lain.

![Status antrean tab pekerja di kartu item](docs/5-tab-pekerja.png)

Yang meragukan tidak ditebak. Item **ragu** menunggu di tab sendiri: klik **Checked**, atau pilih alasannya lalu klik
**Revision**.

![Tab Ragu dengan tombol Checked, Revision, dan pilihan alasan](docs/6-ragu.png)

#### Checked otomatis (bawaannya mati)

Item yang benar-benar sesuai aturan bisa ditandai Checked tanpa menunggu persetujuan. Syaratnya: tidak ada keraguan,
nama sudah dicek, gambarnya masih sama, dan belum punya tanda. Untuk figure, Claude dan Gemini harus sama-sama setuju.

1. **Uji kering dulu:** `/skim aksi:Mulai kategori:Keychain otomatis:Uji kering termasuk_lama:True`. Tidak ada yang
   ditandai. Hasilnya dibandingkan dengan tanda yang sudah ada, dan kategori itu lulus setelah 25 cocok berturut-turut,
   ditambah 10 item Revision terakhir yang tidak satu pun disarankan Checked.
   Mau sekaligus? Pilih `kategori:4 merch berurutan`, `Prize + Scale Figure berurutan`, atau `Semua 6 kategori berurutan`.
2. **Nyalakan:** `/skim aksi:Mulai kategori:Keychain otomatis:Checked`, maksimal 300 item per hari.
3. **Cek hasilnya** di tab **Otomatis** pada halaman riwayat. Kalau satu saja salah, fitur ini mati sampai kamu
   nyalakan lagi.

Tersedia untuk Keychain, Badge, Acrylic Stand, Miscellaneous, Prize Figure, dan Scale Figure. `/skim aksi:Stop`
langsung menghentikan antreannya. Item otomatis yang belum kamu cek tidak dihitung sebagai saran yang tepat.

### 3. Tiap kategori punya standarnya

![Contoh gambar yang sesuai standar dan yang perlu diperbaiki untuk tiap kategori](docs/4-standar.png)

| Kategori | Standar gambar utama | Aturan lengkap |
| --- | --- | --- |
| Prize / Scale Figure | Kolase 3 panel: satu zoom, dua seluruh badan (depan dan belakang) | [skim_rules.md](skim_rules.md) |
| Nendoroid / Mini Figure | Kolase 3 panel, semuanya seluruh badan, tanpa pose kembar | [skim_rules_mini.md](skim_rules_mini.md) |
| Keychain, Badge, Acrylic Stand, Plush, Miscellaneous, Japanese Manga | Foto fisik di kertas oranye terang, khusus Ready Stock | [skim_rules_merch.md](skim_rules_merch.md) |

- **Image only 1:** gambar item cuma satu, berlaku di semua kategori.
- **Perlu Foto Fisik:** merch masih memakai gambar resmi.
- **Bad Main Image:** bukan kolase yang benar, atau latarnya kain, meja, atau oranye redup.
- **Wrong Item Name:** barang di gambar tidak cocok dengan nama item. Di manga, nomor jilid di sampul dibandingkan
  dengan nomor di nama item. Untuk figure, dugaan ini hanya jadi catatan dan itemnya masuk ragu.
- **Typo judul seri** juga masuk Wrong Item Name, di semua kategori. Misalnya "Jujutsu Kaizen" yang seharusnya
  "Jujutsu Kaisen". Ejaan yang sama-sama benar, seperti Bungo dan Bungou, tidak dianggap typo.

Untuk Prize dan Scale Figure, Yukinoshita juga mengecek gambar lain di halaman itemnya kalau gambar utama belum punya
foto belakang. Kalau ternyata ada, sarannya jadi **Revision**. Kalau fotonya serong atau
panel di gambar utama kurang jelas, hasilnya ragu.

Untuk merch yang gambar utamanya masih gambar resmi, gambar lain di halamannya juga dicek:

- Ada foto fisik yang jelas: **Revision**, karena foto itu yang seharusnya jadi gambar utama.
- Foto fisiknya tidak menjelaskan isi item, misalnya set di dalam amplop: **Checked**, gambar resmi memang yang dipakai.
  Ini selalu menunggu persetujuanmu, tidak pernah Checked otomatis.
- Tidak ada foto fisik: **Revision**, perlu difoto.

AI hanya melaporkan apa yang terlihat. Keputusannya dibuat oleh kode, yang juga mengukur sendiri warna latar merch.
Kalau keduanya bertentangan, hasilnya ragu.

## Hasil uji

Dibandingkan dengan tanda yang dibuat staf di kyou.id, Desember 2026, dengan mesin AI bawaan tiap kategori:

| Kategori | Mesin | Item | Saran Checked tepat | Saran Revision tepat | Ragu |
| --- | --- | --- | --- | --- | --- |
| Keychain | Claude Haiku | 93 | 58 dari 58 | 30 dari 32 | 3 |
| Badge | Claude Haiku | 78 | 31 dari 31 | 44 dari 44 | 3 |
| Japanese Manga | Claude Haiku | 93 | 10 dari 11 | 82 dari 82 | 0 |
| Miscellaneous | Claude Haiku | 41 | 29 dari 29 | 12 dari 12 | 0 |
| Plush | Claude Haiku | 16 | 2 dari 3 | 12 dari 12 | 1 |
| Acrylic Stand | Claude Haiku | 13 | 9 dari 9 | 2 dari 2 | 2 |
| Prize / Scale Figure | Claude Haiku | 207 | 34 dari 35 | 95 dari 104 | 68 |
| Nendoroid / Mini Figure | Claude Haiku | 8 | 2 dari 2 | 1 dari 1 | 5 |

- Angka Keychain, Badge, Figure, dan Nendoroid dihitung ulang pada item yang juga dipakai memperbaiki aturan. Hasil di
  item baru bisa lebih rendah.
- Sekitar sepertiga Figure dinilai ragu. Itu sengaja: item yang sering salah dilihat AI diserahkan ke staf.
- Tiga tanda Badge dikoreksi staf setelah dicek ulang.
- Ke-82 Revision di Japanese Manga adalah item yang gambarnya cuma satu, jadi penilaian fotonya baru teruji di 11 item.
- Contoh Plush dan Acrylic Stand masih sedikit. Nendoroid baru 8 item.
- **Wrong Item Name** diuji dengan nama yang sengaja ditukar: ketahuan 18 dari 20 jilid manga dan 15 dari 16 merch.
  Dari 40 nama yang benar, 1 keliru dianggap salah.
- **Typo judul seri** diuji AI dengan 60 typo buatan: ketahuan 54. Dari 707 nama asli, tidak ada yang keliru dianggap typo.
- **Cek gambar lain:** 19 dari 20 foto belakang dikenali. Di uji pertama langsung di kyou.id, 7 dari 8 figure yang dicek
  bisa disimpulkan, dan 1 di antaranya keliru. Penyebabnya sudah diperbaiki.

## Cara pakai

Semua lewat perintah `/skim` di Discord:

| Perintah | Fungsi |
| --- | --- |
| `/skim aksi:Mulai kategori:Badge` | Mulai skim satu kategori |
| `/skim aksi:Riwayat` | Lihat hasil, atau klik ikon extension untuk menyetujui |
| `/skim aksi:Status` | Lihat perkembangan sesi |
| `/skim aksi:Laporan` | Lihat akurasi dibanding tandamu |
| `/skim aksi:Stop` | Hentikan sesi |

Opsi tambahan untuk `aksi:Mulai`:

- `mode:Saran` (bawaan) menampilkan saran di kartu.
- `mode:Bayangan` menguji akurasi: saran disembunyikan, kamu menandai dan pindah halaman seperti biasa.
- `mode:Belajar kategori baru` mencatat gambar dan tanda yang sudah ada, tanpa menilai.
- `mesin:` mengganti AI. Kalau kosong, semua kategori memakai Claude Haiku. Pilihan lainnya Gemini.
- `batas:` jumlah item maksimal per sesi, bawaannya 100.

Jangan minimize jendela Yukinoshita dan tab pekerja, karena Chrome memperlambat tab yang tidak terlihat.

## Pemasangan

Butuh PC Windows, Python 3.13, dan Chrome yang sudah login ke kyou.id.

1. Buat bot di Discord Developer Portal, aktifkan **Message Content Intent**, lalu undang dengan scope `bot` dan
   `applications.commands`.
2. Salin `.env.example` menjadi `.env`, lalu isi `DISCORD_TOKEN`, `OWNER_ID`, `CLAUDE_CODE_OAUTH_TOKEN` (dari
   `claude setup-token`, perlu Claude Code), dan `GEMINI_API_KEY`.
3. Pasang dependency dan jalankan bot:

   ```powershell
   python -m pip install -r requirements.txt pillow
   python bot.py
   ```

4. Di `chrome://extensions`, aktifkan **Developer mode**, klik **Load unpacked**, lalu pilih folder `extension/`.
   Jalankan bot lebih dulu, karena bot yang membuat token lokal untuk extension.
5. Di Discord, ketik `/skim aksi:Mulai kategori:Badge`.

## Tanya data lewat obrolan

Tidak perlu hafal perintah. Mention `@Yukinoshita`, kirim DM, atau pakai `/tanya`, lalu tanya seperti ke teman kerja.
Jawabannya memakai data terbaru, dan hanya untuk pemilik bot.

![Contoh tanya jawab data skim di Discord](docs/9-obrolan.png)

Coba tanyakan:

- `minta data screening terbaru`
- `kemarin aku nandain berapa? kategori apa aja`
- `keychain hari ini yang only 1 apa aja`
- `item 176920 kenapa direvisi`
- `masih ada yang ragu ga?`
- `progress hari ini sudah berapa?`

Angkanya dihitung oleh kode, AI hanya menyusun kalimatnya. Untuk memulai skim atau menandai item, tetap pakai `/skim`
dan halaman riwayat.

### Progress KPI

Sudah sampai mana hari ini, dan masih terkejar atau tidak? Ketik `/progress` untuk melihat persen target, jumlah item,
pace, dan proyeksi akhir hari.

Angkanya dibaca extension dari halaman Image Review di `team.kyou.id`, jadi biarkan tab itu terbuka. Kalau datanya
sudah lama, jam terakhirnya ikut ditulis.

![Contoh hasil /progress dan riwayat KPI di Discord](docs/7-progress.png)

- `/progress tampil:Riwayat`: capaian per hari, plus berapa kali target tercapai minggu dan bulan ini.
- Buka **Arrival Mode** sekali, lalu `/progress` ikut menampilkan jumlah barang yang belum dipilah per batch. Daftar
  barangnya bisa ditanya lewat obrolan.
- Pengingat di channel `work` (10:00-19:00) kalau pace kurang untuk mengejar target, paling sering tiap 2 jam, dan kalau ada
  Arrival yang belum dipilah. Datanya paling lama 30 menit, jadi buka tab Image Review sesekali atau taruh di jendela
  yang tetap terlihat. Matikan dengan `/progress pengingat:Mati`.

## Fitur Discord lainnya

Hal rutin yang tidak perlu kamu ingat lagi:

![Contoh pengingat KPI, akurasi mingguan, dan laporan D2D yang dikirim otomatis](docs/8-otomatis.png)

- **Laporan D2D:** `/laporan`, dan otomatis jam 19:00 WIB. Jumlah Revision dan Checked dari kyou.id terisi sendiri.
  Tanda yang dibuat saat bot mati dikirim ulang oleh extension, atau dilengkapi dari angka Image Review.
- **Akurasi mingguan:** tiap Senin mulai 09:00 di channel `work`, per kategori, dengan peringatan kalau turun.
- **Rencana kerja:** `/plan` untuk Full Skim atau Full Revisi.
- **Obrolan:** mention `@Yukinoshita`, `/tanya`, `/ringkas`. Bisa membaca gambar, PDF, teks, dan isi tautan.
- **Memori dan pengingat:** `/ingat`, `/memori`, `/ingetin`.

Daftar lengkapnya ada di `/bantuan`.

## Struktur folder

```text
bot.py               Titik masuk
yukinoshita_bot/     Kode bot: Discord, penilai skim, Claude, dan Gemini
extension/           Extension Chrome untuk kyou.id dan Image Review
skim_rules*.md       Aturan penilaian yang dikirim ke AI
tests/               Unit test: python -m unittest discover -s tests
docs/                Gambar README
```

## Keamanan dan privasi

- Revision tidak pernah ditandai tanpa persetujuanmu. Checked otomatis hanya jalan kalau kamu nyalakan. Item yang
  sudah punya tanda tidak diubah.
- Extension memakai sesi login di Chrome. Password tidak disimpan.
- Token dan data kerja hanya ada di PC (`.env`, `bot_config.json`, `data/`, `extension/config.local.json`) dan
  dikecualikan dari Git.
- Gambar item dikirim ke Claude atau Gemini untuk dinilai. Saat kamu mengobrol, ringkasan data skim ikut dikirim.

Detailnya di [SECURITY.md](SECURITY.md). Panduan mengubah kode ada di [CONTRIBUTING.md](CONTRIBUTING.md).
Lisensi [MIT](LICENSE).
