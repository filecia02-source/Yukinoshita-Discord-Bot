<p align="center"><img src="docs/0-hero.png" alt="Yukinoshita" width="100%"></p>

<h1 align="center">Yukinoshita</h1>

<p align="center">Bot Discord dan extension Chrome untuk kerjaan DB Image di Kyou.</p>

<p align="center">
  <img src="https://img.shields.io/badge/Tests-212%20passing-2ea44f?logo=pytest&logoColor=white" alt="Tests 212 passing">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white" alt="discord.py 2.7">
  <img src="https://img.shields.io/badge/Chrome%20Extension-MV3-4285F4?logo=googlechrome&logoColor=white" alt="Chrome Extension MV3">
  <img src="https://img.shields.io/badge/AI-Claude%20Haiku%20%2B%20Gemini-8E75B2" alt="AI Claude Haiku + Gemini">
  <img src="https://img.shields.io/badge/License-MIT-blue" alt="License MIT">
</p>

<p align="center">
  <a href="#mode-screening"><b>Mode Screening</b></a> •
  <a href="#mode-revisi"><b>Mode Revisi</b></a> •
  <a href="#discord">Discord</a> •
  <a href="#pemasangan">Pemasangan</a> •
  <a href="#hasil-uji">Hasil uji</a>
</p>

<table>
<tr>
<td width="50%" valign="top">
<h3 align="center"><a href="#mode-screening">Mode Screening</a></h3>
<a href="#mode-screening"><img src="docs/2-riwayat.png" alt="Halaman Screening"></a>
<p align="center">Cek gambar item di kyou.id, lalu tandai Checked atau Revision.</p>
</td>
<td width="50%" valign="top">
<h3 align="center"><a href="#mode-revisi">Mode Revisi</a></h3>
<a href="#mode-revisi"><img src="docs/15-cari-foto.png" alt="Halaman Cari foto"></a>
<p align="center">Cari foto pengganti, bikin kolase figure, dan cek rak barang.</p>
</td>
</tr>
</table>

## Mode Screening

Mulai dari Discord:

```text
/skim aksi:Mulai kategori:Badge
```

Yukinoshita membuka kategorinya di jendela Chrome sendiri, lalu memberi saran di tiap item. Item yang sudah punya tanda
dilewati. Jendelanya jangan di-minimize, nanti jadi lambat.

![Saran di kartu item](docs/1-mode-saran.png)

Klik ikon extension untuk membuka halaman **Screening**, lalu setujui atau tolak sarannya. Bisa beberapa item sekaligus. Yang
disetujui ditandai Yukinoshita di kyou.id.

![Halaman Screening](docs/2-riwayat.png)

Kalau Yukinoshita tidak yakin, itemnya masuk tab **Ragu** dan kamu yang menentukan.

![Tab Ragu](docs/6-ragu.png)

### Standar gambar

| Kategori | Gambar utama yang benar |
| --- | --- |
| Prize Figure, Scale Figure | Kolase zoom, depan, dan belakang |
| Nendoroid, Mini Figure | Kolase tiga pose seluruh badan |
| Keychain, Badge, Acrylic Stand, Plush, Miscellaneous | Foto fisik di kertas oranye terang |
| Merch Pre Order | Gambar resmi 1:1, lebih dari satu gambar |
| Japanese Manga | Sama seperti merch, nomor jilidnya harus cocok |

![Contoh figure dan Nendoroid](docs/4-standar-figure.jpg)

![Contoh merch](docs/4-standar-merch.jpg)

![Contoh manga](docs/4-standar-manga.jpg)

| Alasan Revision | Kapan dipakai |
| --- | --- |
| Bad Main Image | Kolasenya salah, atau latarnya bukan oranye terang |
| Perlu Foto Fisik | Merch masih memakai gambar resmi |
| Image only 1 | Gambarnya cuma satu |
| Wrong Item Name | Barang, nomor jilid, atau judul serinya beda dengan nama item |

Aturan rincinya ada di [FITUR.md](FITUR.md#aturan-merch).

### Checked otomatis

Item yang jelas sudah benar bisa langsung ditandai Checked, maksimal 600 per hari. Bawaannya mati, dan kategorinya harus
lulus [uji kering](#uji-kering) dulu. Revision selalu menunggu persetujuanmu.

```text
/skim aksi:Mulai kategori:Keychain otomatis:Checked
```

Hasilnya dicek di tab **Otomatis**. Satu item saja ditandai **Salah**, fitur ini mati.

![Tab Otomatis](docs/10-checked-otomatis.png)

### Perintah skim

| Perintah | Fungsi |
| --- | --- |
| `/skim aksi:Mulai` | Mulai skim satu kategori atau beberapa berurutan |
| `/skim aksi:Status` | Lihat perkembangan |
| `/skim aksi:Riwayat` | Lihat hasil |
| `/skim aksi:Laporan` | Lihat akurasi |
| `/skim aksi:Stop` | Berhenti |

## Mode Revisi

Buka **Revisi** di extension, lalu tekan **Perbarui daftar** untuk mengambil semua item Revision dari Image Review. Item yang sudah dibenerin hilang dari daftar.

| Alasan Revision | Kerjakan di |
| --- | --- |
| Image only 1, Bad Main Image | [Cari foto](#cari-foto) |
| Bad Main Image di merch Pre Order | [Bukan 1:1](#bukan-11) |
| Perlu Foto Fisik | [Foto fisik](#foto-fisik) |
| Wrong Item Name | Langsung di kyou.id |

### Cari foto

![Halaman Cari foto](docs/15-cari-foto.png)

Cari fotonya lewat Google Lens, barcode, atau nama. Tombol ke MyFigureCollection, Hpoi, bilibili, AmiAmi, dan Amazon Jepang
muncul sesuai jenis barangnya.

Buka halaman barangnya, lalu tekan **Ambil foto dari halaman ini**. Kalau tombolnya tidak ada, klik kanan fotonya dan pilih
**Kirim foto ini ke Yukinoshita**.

MyFigureCollection menolak dua cara itu. Klik kanan fotonya, pilih **Salin gambar**, lalu tekan **Ctrl+V** di Cari foto.

![Tombol Ambil foto dari halaman ini](docs/14-ambil-foto.png)

Unduh fotonya, tekan **Buka Image Manager**, lalu upload.

### Kolase figure

Yukinoshita memilih foto zoom, depan, dan belakang, lalu menyusunnya. Foto, posisi, ukuran, dan warna garisnya bisa diganti.
Semua fotonya foto asli, bukan buatan AI.

![Kolase figure](docs/13-kolase-figure.png)

### Bukan 1:1

Isinya item Pre Order yang kamu tandai Revision karena gambar utamanya bukan 1:1. Tekan **Jadikan 1:1**, lalu upload PNG-nya
lewat Image Manager. Latarnya ditambah putih, tidak ada yang dipotong. Itemnya hilang sendiri setelah gambar di kyou.id sudah 1:1.

### Foto fisik

Barang di SS, Omega, dan RPO BDE diurutkan per rak supaya bisa diambil sekali jalan. Alpha dan toko lain ada di tab sendiri.

![Daftar foto fisik per rak](docs/12-mode-revisi.png)

Setelah difoto, tekan **Sudah difoto**. Itemnya pindah ke tab sebelah, lengkap dengan tombol ke Image Manager untuk upload.

Dari HP, pakai `/rak` di Discord untuk cek rak, cari barang, menandai yang sudah difoto, dan membuka Image Manager.

![/rak di Discord: barang per rak, tandai sudah difoto, pindah halaman](docs/16-rak.png)

## Discord

### Progress KPI

`/progress` membaca angka dari Image Review, termasuk Revisi kelar saat Revision Mode, jadi tab itu harus tetap terbuka.

![Progress KPI](docs/7-progress.png)

### Pesan terjadwal

![Pengingat KPI, akurasi mingguan, dan laporan D2D](docs/8-otomatis.png)

### Tanya data skim

Mention `@Yukinoshita`, kirim DM, atau pakai `/tanya`. Data skim hanya dijawab untuk pemilik bot.

![Tanya data skim](docs/9-obrolan.png)

Perintah lainnya ada di `/bantuan`.

## Pemasangan

Butuh Windows, Python 3.13, dan Chrome yang sudah login ke kyou.id.

1. Buat bot di Discord Developer Portal, nyalakan **Message Content Intent**, lalu undang dengan scope `bot` dan
   `applications.commands`.
2. Salin `.env.example` jadi `.env`, lalu isi `DISCORD_TOKEN`, `OWNER_ID`, `GEMINI_API_KEY`, dan `CLAUDE_CODE_OAUTH_TOKEN`
   (dari `claude setup-token`).
3. Jalankan bot:

   ```powershell
   python -m pip install -r requirements.txt pillow
   python bot.py
   ```

4. Buka `chrome://extensions`, nyalakan **Developer mode**, klik **Load unpacked**, lalu pilih folder `extension/`.

Token dan data kerja hanya disimpan di PC. Gambar item dikirim ke Claude atau Gemini untuk dinilai, dan ringkasan data skim
ikut dikirim saat kamu bertanya. Selengkapnya di [SECURITY.md](SECURITY.md).

Mau mengubah kodenya? Baca [CONTRIBUTING.md](CONTRIBUTING.md). Lisensi [MIT](LICENSE).

## Hasil uji

Saran Yukinoshita dibandingkan dengan tanda staf, 23 Desember 2026. Scale Figure diuji lagi 24 Desember.

| Kategori | Saran Checked cocok | Uji kering |
| --- | --- | --- |
| Acrylic Stand | 69 dari 69 | Lulus |
| Keychain | 59 dari 59 | Lulus |
| Badge | 46 dari 46 | Lulus |
| Miscellaneous | 38 dari 38 | Lulus |
| Scale Figure | 309 dari 309 | Belum, baru ada 1 dari 10 pembanding Revision |
| Prize Figure | 31 dari 31 | Lulus |

Pada 43 Badge dan 14 Keychain, staf sudah melihat sarannya sebelum memutuskan.

Saran Revision cocok 87 dari 224. Dari 137 yang tidak cocok, 128 sudah bertanda Checked di kyou.id. Tanda Revision lama belum
terbaca waktu itu, jadi pembandingnya hampir semua Checked.

Pada uji Scale Figure 24 Desember, 110 item yang sudah bertanda Checked disarankan Revision. Paling sering karena foto kecilnya
terpotong atau zoom. Aturannya dipertahankan, karena gambarnya memang belum sesuai standar.

### Uji kering

Latihan sebelum Checked otomatis boleh dinyalakan. Item dinilai seperti biasa, tapi tidak ada yang ditandai di kyou.id.
Tebakannya lalu dicocokkan dengan tanda staf.

Satu kategori lulus kalau 25 tebakan Checked terakhir cocok semua, dan 10 Revision terakhir dari staf tidak ada yang ditebak
Checked.

```text
/skim aksi:Mulai kategori:Keychain otomatis:Uji kering termasuk_lama:True
```

<details>
<summary>Hasil 21 sampai 22 Desember 2026</summary>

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

Keychain, Badge, Figure, dan Nendoroid diuji pada item yang juga dipakai memperbaiki aturannya, jadi hasil di item baru bisa
lebih rendah. Tiga tanda Badge dikoreksi staf setelah dicek ulang. Semua Revision manga adalah item dengan satu gambar.

| Uji lain | Hasil |
| --- | --- |
| Nama manga yang sengaja ditukar | Ketahuan 18 dari 20 |
| Nama merch yang sengaja ditukar | Ketahuan 15 dari 16 |
| Nama yang benar | 1 dari 40 keliru dianggap salah |
| Typo judul seri buatan | Ketahuan 54 dari 60 |
| Nama asli tanpa typo | 0 dari 707 keliru dianggap typo |
| Foto belakang figure | Dikenali 19 dari 20 |

</details>
