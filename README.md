<p align="center"><img src="docs/0-hero.png" alt="Yukinoshita: memeriksa gambar utama produk di kyou.id, lalu menyarankan Checked atau Revision" width="100%"></p>

<h1 align="center">Yukinoshita</h1>

<p align="center">Bot Discord dan extension Chrome untuk pekerjaan DB Image di Kyou:<br>menilai gambar produk kyou.id, membantu revisinya, dan mencatat progresnya.</p>

<p align="center">
  <img src="https://img.shields.io/badge/Tests-200%20passing-2ea44f?logo=pytest&logoColor=white" alt="Tests 200 passing">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white" alt="discord.py 2.7">
  <img src="https://img.shields.io/badge/Chrome%20Extension-MV3-4285F4?logo=googlechrome&logoColor=white" alt="Chrome Extension MV3">
  <img src="https://img.shields.io/badge/AI-Claude%20Haiku%20%2B%20Gemini-8E75B2" alt="AI Claude Haiku + Gemini">
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6" alt="Platform Windows">
  <img src="https://img.shields.io/badge/License-MIT-blue" alt="License MIT">
</p>

<p align="center">
  <a href="#mode-screening"><b>Mode Screening</b></a> •
  <a href="#mode-revisi"><b>Mode Revisi</b></a> •
  <a href="#fitur-discord">Fitur Discord</a> •
  <a href="#pemasangan">Pemasangan</a> •
  <a href="#keamanan-dan-privasi">Privasi</a>
</p>

---

Pekerjaan DB Image dibagi jadi dua mode:

<table>
<tr>
<td width="50%" valign="top">
<h3 align="center"><a href="#mode-screening">Mode Screening</a></h3>
<a href="#mode-screening"><img src="docs/2-riwayat.png" alt="Halaman riwayat: saran yang menunggu persetujuan"></a>
<p>Mencari gambar yang bermasalah. Yukinoshita membuka kyou.id, menilai gambar utama tiap item, lalu menyarankan
<b>Checked</b> atau <b>Revision</b>.</p>
</td>
<td width="50%" valign="top">
<h3 align="center"><a href="#mode-revisi">Mode Revisi</a></h3>
<a href="#mode-revisi"><img src="docs/15-cari-foto.png" alt="Halaman Cari foto: item yang gambarnya kurang"></a>
<p>Membereskan item yang sudah ditandai Revision: <b>cari foto</b>, susun <b>kolase figure</b>, dan cek <b>rak</b> barang
yang perlu difoto.</p>
</td>
</tr>
</table>

## Mode Screening

Yukinoshita membuka halaman kategori di kyou.id dan memeriksa gambar utama tiap item. Staf menyetujui sarannya dari satu
halaman.

- **10 kategori:** Prize Figure, Scale Figure, Mini Figure, Nendoroid, Keychain, Badge, Acrylic Stand, Plush,
  Miscellaneous, dan Japanese Manga.
- **Revision selalu menunggu persetujuan.** Checked juga, kecuali Checked otomatis dinyalakan.
- **Jumlah Checked dan Revision** masuk ke laporan D2D jam 19:00.

![Lima langkah Auto Skim dan daftar pengamannya](docs/3-cara-kerja.png)

### Saran di kartu item

Satu perintah di Discord membuka jendela Chrome terpisah. Halaman berganti sendiri setelah semua kartu dinilai.

![Kartu item Keychain dengan saran Revision, Checked, dan ragu](docs/1-mode-saran.png)

### Persetujuan

Semua saran terkumpul di halaman riwayat. Bisa disaring per kategori, tanggal, atau alasan, lalu disetujui atau ditolak
satu per satu maupun sekaligus.

![Halaman riwayat kategori Badge dengan tiga item dicentang](docs/2-riwayat.png)

Item yang disetujui ditandai di kyou.id oleh Yukinoshita, satu per satu.

![Status antrean penandaan Yukinoshita di kartu item](docs/5-tab-pekerja.png)

Item ragu tidak diberi saran. Sebabnya ditulis di kartu, dan staf yang memilih Checked atau Revision.

![Tab Ragu dengan sebab keraguan di tiap kartu](docs/6-ragu.png)

### Checked otomatis

Bawaannya mati. Kalau dinyalakan, item ditandai Checked tanpa persetujuan hanya jika semua syarat ini terpenuhi:

- hasil penilaiannya Checked tanpa keraguan, dan nama itemnya sudah dicek;
- item punya minimal dua gambar dan belum punya tanda;
- gambarnya tidak berubah sejak dinilai;
- untuk figure, Claude dan Gemini sama-sama setuju.

Cara menyalakannya:

1. **Uji kering** dulu sampai kategorinya lulus: `/skim aksi:Mulai kategori:Keychain otomatis:Uji kering termasuk_lama:True`.
   Penjelasannya [di bawah](#apa-itu-uji-kering).
2. **Nyalakan:** `/skim aksi:Mulai kategori:Keychain otomatis:Checked`. Maksimal 300 item per hari.
3. **Periksa hasilnya** di tab **Otomatis**. Satu item ditandai **Salah** langsung mematikan fitur ini.

![Tab Otomatis dengan contoh acak yang perlu dicek lebih dulu](docs/10-checked-otomatis.png)

Tersedia untuk Keychain, Badge, Acrylic Stand, Miscellaneous, Prize Figure, dan Scale Figure. Beberapa kategori bisa
dijalankan sekaligus lewat `4 merch berurutan`, `Prize + Scale Figure berurutan`, atau `Semua 6 kategori berurutan`.

<a id="apa-itu-uji-kering"></a>
<details>
<summary><b>Apa itu uji kering?</b></summary>

Uji kering adalah latihan sebelum Yukinoshita boleh menandai sendiri. Item dinilai seperti biasa, tapi **tidak ada yang
ditandai di kyou.id**. Item yang seharusnya ditandai otomatis hanya diberi label "akan otomatis" di riwayat, lalu
tebakannya dibandingkan dengan tanda staf.

| Tebakan Yukinoshita | Tanda staf | Artinya |
| --- | --- | --- |
| Checked | Checked | Cocok |
| Checked | Revision | Salah. Kalau fitur otomatis sudah nyala, item bermasalah ini akan lolos |
| Revision atau ragu | Apa saja | Tidak akan ditandai otomatis, staf tetap memutuskan |

Satu kategori lulus kalau dua syarat ini terpenuhi:

- **25 tebakan Checked terakhir semuanya cocok** dengan tanda staf.
- **10 item terakhir yang ditandai Revision oleh staf tidak satu pun ditebak Checked.** Ini memastikan Yukinoshita memang
  mengenali gambar bermasalah, bukan sekadar menebak Checked terus.

`termasuk_lama:True` ikut menilai item yang sudah punya tanda, jadi hasilnya langsung bisa dibandingkan. Tiap kategori
diuji terpisah, dan yang belum lulus tidak bisa dinyalakan. Hasilnya ada di `/skim aksi:Status`.

</details>

### Standar per kategori

AI hanya melaporkan isi gambar. Keputusannya dibuat kode berdasarkan aturan kategori. Untuk merch, kode juga mengukur
warna latarnya. Kalau hasil keduanya bertentangan, item masuk ragu.
Satu pengecualian: latar studio yang warnanya kurang terang di Keychain, Badge, Acrylic Stand, dan Miscellaneous disarankan
Checked, tapi selalu menunggu persetujuan.

| Alasan Revision | Artinya |
| --- | --- |
| **Bad Main Image** | Kolase tidak sesuai standar, atau latarnya bukan kertas oranye terang |
| **Perlu Foto Fisik** | Gambar utama merch masih gambar resmi |
| **Image only 1** | Item cuma punya satu gambar, berlaku di semua kategori |
| **Wrong Item Name** | Barang, nomor jilid, atau ejaan judul seri tidak cocok dengan nama item |

#### Figure dan Nendoroid

![Contoh nyata kolase figure dan Nendoroid yang Checked, ragu, dan Revision](docs/4-standar-figure.jpg)

- **Prize dan Scale Figure:** satu panel zoom, dua panel seluruh badan (depan dan belakang).
  Aturan: [skim_rules.md](skim_rules.md).
- **Nendoroid dan Mini Figure:** tiga panel seluruh badan dengan pose berbeda.
  Aturan: [skim_rules_mini.md](skim_rules_mini.md).
- Kalau kolase belum punya foto belakang, gambar lain di halaman item ikut diperiksa. Fotonya ada: **Revision**. Fotonya
  serong atau panelnya kurang jelas: **ragu**.
- Dugaan barang tidak cocok dengan nama hanya jadi catatan, dan itemnya masuk ragu.

#### Merch

![Contoh nyata Keychain, Badge, Acrylic Stand, Plush, dan Miscellaneous yang Checked, Revision, dan ragu](docs/4-standar-merch.jpg)

- Gambar utama harus foto fisik di kertas oranye terang. Hanya item **Ready Stock** yang dinilai.
  Aturan: [skim_rules_merch.md](skim_rules_merch.md).
- Kalau gambar utamanya masih gambar resmi, gambar lain di halaman item menentukan hasilnya:

| Gambar lain | Hasil |
| --- | --- |
| Ada foto fisik yang jelas | **Revision**, foto itu yang seharusnya jadi gambar utama |
| Foto fisiknya tidak menjelaskan isi item, misalnya set di dalam amplop | **Checked**, tapi selalu menunggu persetujuan |
| Tidak ada foto fisik | Tergantung lokasi barangnya, lihat di bawah |

- Item yang perlu difoto, termasuk foto yang latarnya kain atau redup, dinilai dari toko tempat stoknya berada:

| Stok ada di | Hasil |
| --- | --- |
| SS, Omega, atau RPO BDE | **Revision**, bisa difoto |
| Alpha, tanpa toko di atas | **Ragu**, belum tentu bisa difoto |
| Hanya Delta, Lambda, Beta, Sigma, atau Gamma | **Revision**, tapi belum bisa difoto. Kalau gambarnya cuma satu, alasannya hanya Image only 1 |
| Toko lain, atau stoknya tidak terbaca | **Ragu** |

- Lokasi dan raknya tampil di kartu riwayat, misalnya `SS 1A-05 ×1`. Saringan **Bisa difoto** mengurutkannya per rak.

#### Japanese Manga

![Contoh nyata manga yang Checked dan Revision, termasuk nomor jilid yang tidak cocok](docs/4-standar-manga.jpg)

- Standar fotonya sama dengan merch, dan nomor jilid di sampul dibandingkan dengan nama item.
- Typo judul seri dicek di semua kategori, misalnya "Jujutsu Kaizen" yang seharusnya "Jujutsu Kaisen". Ejaan yang
  sama-sama lazim, seperti Bungo dan Bungou, tidak dianggap typo.

### Hasil uji

Diuji 23 Desember 2026 dengan aturan versi sekarang, dibandingkan dengan tanda staf:

- **Saran Checked cocok 280 dari 280.**
- **Saran Revision cocok 87 dari 224**, jadi Revision tidak pernah otomatis.

<details>
<summary><b>Rincian per kategori</b></summary>

**Saran Checked**, dari [uji kering](#apa-itu-uji-kering):

| Kategori | Cocok | Uji kering |
| --- | --- | --- |
| Acrylic Stand | 69 dari 69 | Lulus |
| Keychain | 59 dari 59 | Lulus |
| Badge | 46 dari 46 | Lulus |
| Miscellaneous | 38 dari 38 | Lulus |
| Scale Figure | 37 dari 37 | Belum, pembanding Revision baru 1 dari 10 |
| Prize Figure | 31 dari 31 | Lulus |

- Untuk 43 Badge dan 14 Keychain, staf memutuskan setelah melihat sarannya. Sisanya sudah bertanda sebelum dinilai.
- Uji langsung pertama: 10 Keychain ditandai otomatis, dan semuanya benar setelah dicek staf.

**Saran Revision lebih sering meleset.** Dari 224 saran yang bisa dibandingkan di hari yang sama, 87 cocok. Dari 137 yang
tidak cocok, 128 adalah item yang sudah bertanda Checked di kyou.id, dan 61 di antara 137 itu dinilai masih memakai gambar
resmi. Karena itu Revision tidak pernah otomatis. Tanda Revision lama di kyou.id belum terbaca saat uji ini, jadi hampir
semua pembanding lamanya bertanda Checked.

</details>

<details>
<summary><b>Uji sebelumnya, 21 sampai 22 Desember 2026</b></summary>

Dibandingkan dengan tanda staf, memakai Claude Haiku:

| Kategori | Item | Saran Checked tepat | Saran Revision tepat | Ragu |
| --- | --- | --- | --- | --- |
| Prize / Scale Figure | 207 | 34 dari 35 | 95 dari 104 | 68 |
| Keychain | 93 | 58 dari 58 | 30 dari 32 | 3 |
| Japanese Manga | 93 | 10 dari 11 | 82 dari 82 | 0 |
| Badge | 78 | 31 dari 31 | 44 dari 44 | 3 |
| Miscellaneous | 41 | 29 dari 29 | 12 dari 12 | 0 |
| Plush | 16 | 2 dari 3 | 12 dari 12 | 1 |
| Acrylic Stand | 13 | 9 dari 9 | 2 dari 2 | 2 |
| Nendoroid / Mini Figure | 8 | 2 dari 2 | 1 dari 1 | 5 |

- Keychain, Badge, Figure, dan Nendoroid dihitung ulang pada item yang juga dipakai memperbaiki aturan, jadi hasil di item
  baru bisa lebih rendah.
- Tiga tanda Badge dikoreksi staf setelah dicek ulang.
- Ke-82 Revision di Japanese Manga adalah item dengan satu gambar. Penilaian fotonya baru teruji di 11 item.
- **Wrong Item Name**, dengan nama yang sengaja ditukar: ketahuan 18 dari 20 jilid manga dan 15 dari 16 merch. Dari 40 nama
  yang benar, 1 keliru dianggap salah.
- **Typo judul seri**, dengan 60 typo buatan: ketahuan 54. Dari 707 nama asli, tidak ada yang keliru dianggap typo.
- **Gambar lain figure:** 19 dari 20 foto belakang dikenali.

</details>

### Perintah skim

| Perintah | Fungsi |
| --- | --- |
| `/skim aksi:Mulai kategori:Badge` | Mulai skim satu kategori |
| `/skim aksi:Riwayat` | Lihat hasil. Persetujuan lewat ikon extension |
| `/skim aksi:Status` | Lihat perkembangan sesi dan uji kering |
| `/skim aksi:Laporan` | Lihat akurasi dibanding tanda staf |
| `/skim aksi:Uji lokasi barang` | Uji pembacaan stok, tanpa mengubah saran atau tanda |
| `/skim aksi:Stop` | Hentikan sesi dan antrean Checked otomatis |

Opsi untuk `aksi:Mulai`:

| Opsi | Fungsi |
| --- | --- |
| `batas:` | Jumlah item maksimal per sesi, bawaannya 100 |
| `otomatis:` | `Uji kering` atau `Checked` |
| `termasuk_lama:True` | Nilai juga item yang sudah punya tanda |
| `mesin:` | Claude Haiku (bawaan) atau Gemini |
| `mode:Saran` | Bawaan. Saran tampil di kartu |
| `mode:Bayangan` | Saran disembunyikan, untuk menguji akurasi |
| `mode:Belajar kategori baru` | Mencatat gambar dan tanda yang sudah ada, tanpa menilai |

Jangan minimize jendela Yukinoshita, karena Chrome memperlambat tab yang tidak terlihat.

## Mode Revisi

Untuk item yang sudah bertanda Revision di kyou.id, baik dari saran Yukinoshita maupun ditandai staf sendiri. Semuanya
dibuka dari extension, dan `/rak` bisa dipakai dari HP.

| Alasan Revision | Dikerjakan di |
| --- | --- |
| **Image only 1** | [Cari foto](#cari-foto) |
| **Bad Main Image** | [Cari foto](#cari-foto), dan [Kolase figure](#kolase-figure) untuk figure |
| **Perlu Foto Fisik** | [Foto fisik per rak](#foto-fisik-per-rak), atau `/rak` di HP |
| **Wrong Item Name** | Belum ada halamannya, namanya dibenerin langsung di kyou.id |

**Perbarui daftar** mengambil semua item Revision dari Image Review di `team.kyou.id`, termasuk yang tidak pernah di-skim
Yukinoshita. Item yang sudah dibenerin otomatis hilang. Tombolnya ada di setiap halaman mode ini.

### Cari foto

Untuk item yang gambarnya cuma satu atau gambar utamanya perlu diganti, dipisah per figure, merch, dan manga.

![Halaman Cari foto dengan daftar merch yang gambarnya cuma satu](docs/15-cari-foto.png)

- **Figure** disusun jadi [kolase](#kolase-figure).
- **Merch dan manga** cukup dicari, dicek, lalu diunduh. Situsnya menyesuaikan: MyFigureCollection, Hpoi, bilibili, dan
  AmiAmi untuk merch, Amazon Jepang dan CDJapan untuk manga.
- **Google Lens** dan **barcode** bisa dipakai untuk semuanya. Di situs mana pun, klik kanan fotonya, lalu pilih
  **Kirim foto ini ke Yukinoshita**.
- **Buka Image Manager** membuka halaman gambar item itu di `team.kyou.id`. Upload dan ganti gambar utama tetap oleh staf.

Hasil unduhan masuk ke `C:/FOFIS/DB image/Yukinoshita`, satu folder per item ID. Tempatnya bisa diganti lewat
`YUKINOSHITA_PHOTO_DIR` di `.env`. File lama tidak pernah ditimpa.

### Kolase figure

Tiga panel: zoom di kiri, depan di kanan atas, belakang di kanan bawah.

![Halaman Cari foto dengan foto figure yang sudah dipilah dan disusun](docs/13-kolase-figure.png)

1. **Cari foto.** Yukinoshita mencari di Otakumode. Kalau tidak ada, buka halaman produknya di MyFigureCollection, Hpoi,
   Entertainment Earth, BigBadToyStore, bilibili, atau situs resmi pabriknya, lalu tekan **Ambil foto dari halaman ini**. Foto dari PC
   juga bisa ditambahkan.
   - **Google Lens** dibuka langsung dengan gambar utama item, tanpa perlu mengunggahnya.
   - **Barcode (JAN)** dibaca dari halaman item di kyou.id, atau diketik sendiri, lalu dipakai mencari di MyFigureCollection,
     Hpoi, dan Google.
   - Di Otakumode, barcode dipakai untuk mencocokkan hasil pencarian. Kalau sama, fotonya langsung diambil.
   - Foto dari halaman dengan barcode yang sama diberi tanda **Barcode cocok**.
2. **Pilah.** AI mengenali foto zoom, depan, dan belakang, lalu membandingkan versinya dengan gambar di kyou.id. Foto yang
   versinya terlihat beda tidak dipasang otomatis.
3. **Atur.** Foto di tiap panel bisa diganti, digeser, dan diperbesar, dan garis pembatasnya bisa putih atau hitam. Setelah
   lengkap, unduh dan upload sendiri ke kyou.id. **Unduh semua foto** menyimpan semua fotonya sekaligus.

![Tombol Ambil foto dari halaman ini di halaman produk](docs/14-ambil-foto.png)

Tidak ada foto buatan AI. Kalau ada sudut yang belum ketemu, kolasenya ditulis belum lengkap dan belum bisa diunduh. Foto
milik penjual atau kolektor tidak dicari otomatis.

### Foto fisik per rak

Dibuka dari tombol **Mode Revisi** di extension. Isinya item dengan alasan Perlu Foto Fisik.

![Daftar barang yang perlu difoto, urut per rak](docs/12-mode-revisi.png)

- **Bisa difoto:** barang yang ada di SS, Omega, atau RPO BDE, diurutkan per rak supaya bisa diambil sekali jalan.
- **Alpha, Toko lain, dan Lokasi belum jelas** dipisah di tab sendiri.
- **Baca lokasi** membuka halaman item yang lokasinya belum terbaca atau sudah lebih dari 7 hari, hanya untuk membaca stoknya.
- **Sudah difoto** hanya catatan di Yukinoshita. Tanda di kyou.id tidak berubah.
- **Dari HP:** `/rak` di Discord menampilkan barang yang raknya sudah diisi, urut rak. Bisa dicari (`/rak cari:genshin`), disaring per toko
  (`/rak toko:Omega`), dan ditandai sudah difoto sambil mengambil barangnya.

#### Lokasi barang

Merch yang perlu foto ulang hanya bisa difoto kalau barangnya ada di toko yang terjangkau. Yukinoshita membaca tabel stok di
halaman item, lalu menulis toko, rak, dan jumlahnya di kartu riwayat.

![Kartu riwayat dengan toko, rak, dan jumlah stok](docs/11-lokasi-barang.png)

## Fitur Discord

### Tanya data skim

Mention `@Yukinoshita`, kirim DM, atau pakai `/tanya`. Data skim hanya dijawab untuk pemilik bot.

![Contoh tanya jawab data skim di Discord](docs/9-obrolan.png)

Contoh pertanyaan: `kemarin aku nandain berapa?`, `keychain hari ini yang only 1 apa aja`, `item 176920 kenapa direvisi`.
Angkanya dihitung kode, AI hanya menyusun kalimatnya.

### Progress KPI

`/progress` menampilkan persen target, jumlah item, pace, dan proyeksi akhir hari. `/progress tampil:Riwayat` menampilkan
capaian hari sebelumnya.

![Contoh hasil /progress dan riwayat KPI di Discord](docs/7-progress.png)

- Angkanya dibaca extension dari halaman Image Review di `team.kyou.id`, jadi tab itu perlu tetap terbuka.
- Setelah **Arrival Mode** dibuka sekali, jumlah barang yang belum dipilah ikut ditampilkan per batch.

### Pesan terjadwal

![Contoh pengingat KPI, akurasi mingguan, dan laporan D2D](docs/8-otomatis.png)

- **Pengingat KPI**, 10:00-19:00 di channel `work`, paling sering tiap 2 jam. Dikirim kalau pace kurang atau ada Arrival yang
  belum dipilah, dan hanya kalau datanya belum lewat 30 menit. Matikan dengan `/progress pengingat:Mati`.
- **Akurasi mingguan**, tiap Senin mulai 09:00 di channel `work`.
- **Laporan D2D**, 19:00 WIB atau lewat `/laporan`. Tanda yang dibuat saat bot mati dikirim ulang oleh extension, atau
  dilengkapi dari angka Image Review.

### Lainnya

- **Rencana kerja:** `/plan` untuk Full Skim atau Full Revisi.
- **Obrolan:** `/tanya` dan `/ringkas`. Bisa membaca gambar, PDF, teks, dan isi tautan.
- **Memori dan pengingat:** `/ingat`, `/memori`, `/ingetin`.

Daftar lengkapnya ada di `/bantuan`.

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

- Revision tidak pernah ditandai tanpa persetujuan. Checked otomatis hanya jalan kalau dinyalakan. Item yang sudah punya
  tanda tidak diubah.
- Extension memakai sesi login di Chrome. Password tidak disimpan.
- Token dan data kerja hanya ada di PC (`.env`, `bot_config.json`, `data/`, `extension/config.local.json`) dan
  dikecualikan dari Git.
- Gambar item dan calon foto kolase dikirim ke Claude atau Gemini untuk dinilai. Saat mengobrol, ringkasan data skim ikut dikirim.

Detailnya di [SECURITY.md](SECURITY.md). Panduan mengubah kode ada di [CONTRIBUTING.md](CONTRIBUTING.md).
Lisensi [MIT](LICENSE).
