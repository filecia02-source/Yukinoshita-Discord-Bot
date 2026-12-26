# Fitur Yukinoshita

Rincian aturan dan pilihan per 26 Desember 2026. Gambar dan cara pakainya ada di [README.md](README.md).

## 1. Mode Screening

### Pilihan `/skim aksi:Mulai`

| Pilihan | Isi |
| --- | --- |
| `kategori` | Satu kategori, `4 merch berurutan`, `Prize + Scale Figure berurutan`, atau `Semua 6 kategori berurutan` |
| `batas` | Jumlah item maksimal, bawaannya 100 |
| `otomatis` | `Uji kering` atau `Checked` |
| `termasuk_lama` | Nilai juga item yang sudah punya tanda |
| `stok` | Figure dan Nendoroid bebas. Merch Ready Stock, atau Pre Order dengan aturan PO di bawah |
| `mesin` | Claude Haiku (bawaan) atau Gemini |
| `mode` | `Saran` (bawaan), `Bayangan` untuk menguji akurasi tanpa menampilkan saran, atau `Belajar kategori baru` untuk mencatat tanpa menilai |

Skim berhenti sendiri setelah halaman terakhir, termasuk kalau daftarnya menyusut di tengah jalan.

`/skim aksi:Uji lokasi barang` menguji pembacaan stok tanpa mengubah saran atau tanda.

### Aturan figure

- Prize dan Scale Figure: zoom di kiri, depan di kanan atas, belakang di kanan bawah, latarnya sama.
- Nendoroid dan Mini Figure: tiga panel seluruh badan dengan pose berbeda, tanpa zoom.
- Kalau kolasenya belum punya foto belakang, gambar lain di item itu ikut dicek. Ada foto belakangnya berarti Revision. Kalau
  fotonya serong atau kurang jelas, ragu.
- Barang yang kelihatannya beda dengan nama item masuk ragu.

### Aturan merch

Kalau gambar utamanya masih gambar resmi, gambar lainnya ikut dicek:

| Gambar lain | Hasil |
| --- | --- |
| Ada foto fisik yang jelas | Revision, foto itu yang harusnya jadi gambar utama |
| Foto fisiknya tidak memperlihatkan isi barang | Checked, menunggu persetujuan |
| Tidak ada foto fisik | Lihat lokasi barangnya |

Item yang perlu difoto dicek lokasinya:

| Stok ada di | Hasil |
| --- | --- |
| SS, Omega, atau RPO BDE | Revision, bisa difoto |
| Alpha | Ragu |
| Hanya Delta, Lambda, Beta, Sigma, atau Gamma | Revision, belum bisa difoto. Kalau gambarnya cuma satu, alasannya hanya Image only 1 |
| Toko lain, atau tidak terbaca | Ragu |

- Kode ikut mengukur warna latar. Kalau hasilnya beda dengan AI, item masuk ragu.
- Latar studio yang agak gelap di Keychain, Badge, Acrylic Stand, dan Miscellaneous disarankan Checked, tapi tetap menunggu
  persetujuan.
- Manga memakai aturan yang sama, ditambah nomor jilid di sampul harus cocok dengan nama item.

### Merch Pre Order

Untuk Plush, Keychain, Badge, Acrylic Stand, dan Miscellaneous dengan `stok:Pre Order`. Barangnya belum ada, jadi gambar tidak
dinilai AI. Kode hanya mengecek gambar utama ukuran penuh harus 1:1 (Bad Main Image), gambarnya lebih dari satu (Image only 1), dan
nama item. Checked tetap menunggu persetujuan. Gambar yang bukan 1:1 dibenerin di tab [Bukan 1:1](#bukan-11).

### Typo judul seri

Dicek di semua kategori, misalnya "Jujutsu Kaizen" yang harusnya "Jujutsu Kaisen". Ejaan yang sama-sama lazim, seperti Bungo dan
Bungou, tidak dianggap typo.

### Halaman Screening

- Saringan kategori, tanggal, alasan, dan lokasi.
- Alasan Revision yang tidak cocok bisa dibuang sebelum disetujui.
- Saran yang sudah ditolak bisa dikembalikan.

### Checked otomatis

Item ditandai tanpa persetujuan kalau semua ini terpenuhi:

- hasilnya Checked tanpa keraguan, dan nama itemnya sudah dicek;
- punya minimal dua gambar dan belum bertanda;
- gambarnya tidak berubah sejak dinilai;
- untuk figure, Claude dan Gemini sama-sama setuju.

Tersedia untuk Keychain, Badge, Acrylic Stand, Miscellaneous, Prize Figure, dan Scale Figure, setelah kategorinya lulus
[uji kering](README.md#uji-kering).

## 2. Mode Revisi

**Perbarui daftar** membaca antrean Revision di Image Review lewat jendela sendiri. Daftar yang berubah selama dibaca tidak
membuatnya gagal. Kartu yang formatnya tidak dikenal dihitung sebagai item yang tidak terbaca. Kalau banyak item tidak terbaca,
daftar lama tetap dipakai.

### Cari foto

| Jenis | Situs |
| --- | --- |
| Figure | Otakumode (otomatis), MyFigureCollection, Hpoi, Entertainment Earth, BigBadToyStore, bilibili, situs resmi |
| Merch | MyFigureCollection, Hpoi, bilibili, AmiAmi |
| Manga | Amazon Jepang, CDJapan |

- Google Lens dan barcode bisa dipakai untuk semua jenis. Barcode dibaca dari halaman item, atau diketik sendiri.
- Gambar yang disalin dari situs mana pun bisa ditempel dengan Ctrl+V. MyFigureCollection hanya bisa lewat cara ini.
- Foto dari halaman dengan barcode yang sama diberi tanda **Barcode cocok**.
- Foto dari situs yang belum diizinkan baru bisa diunduh setelah tombol **Izinkan membaca foto** ditekan, sekali per situs.

### Kolase figure

- Foto yang versinya kelihatan beda dengan gambar di kyou.id tidak dipasang otomatis.
- Kolase baru bisa diunduh kalau ketiga panelnya terisi.
- Foto milik penjual atau kolektor tidak dicari otomatis.

### Bukan 1:1

- Hanya item Pre Order yang kamu tandai Revision, supaya revisinya masuk Revisi kelar di Image Review.
- **Jadikan 1:1** menambah latar putih di sisi yang kurang, tanpa memotong. PNG-nya disimpan di folder foto.
- Setiap halaman Revisi dibuka, gambar utama di kyou.id dicek ulang. Yang sudah 1:1 keluar dari daftar.

### Foto fisik

- **Baca lokasi** membaca stok item yang belum tercatat atau sudah lebih dari 7 hari.
- **Sudah difoto** hanya catatan di Yukinoshita, tanda di kyou.id tidak berubah. Dari tab itu, **Buka Image Manager** membuka
  halaman upload di team.kyou.id.
- `/rak` hanya menampilkan barang yang raknya sudah diisi. Contoh: `/rak cari:genshin`, `/rak toko:Omega`.

## 3. KPI dan laporan

| Fitur | Isi |
| --- | --- |
| `/progress` | Persen target, jumlah item, pace, proyeksi, dan Arrival yang belum dipilah. Saat Revision Mode, angkanya Revisi kelar |
| `/progress tampil:Riwayat` | Capaian hari sebelumnya |
| Pengingat KPI | 10:00 sampai 19:00 di channel `work`, paling sering tiap 2 jam. Matikan dengan `/progress pengingat:Mati` |
| Laporan D2D | Jam 19:00 WIB, atau lewat `/laporan`. Screening dari jumlah Revision, Skim Image dari jumlah Checked, Audit DB dari Revisi kelar di Image Review, ditambah item yang ditandai Sudah diupload atau Sudah difoto setelah halaman itu terakhir terbaca. Ketiganya masuk di mode Full Skim maupun Full Revisi. Arrival diisi sendiri |
| Akurasi mingguan | Senin mulai 09:00 di channel `work` |
| `/plan` | Plan kerja harian, Full Skim atau Full Revisi |

Tanda yang dibuat saat bot mati dikirim ulang oleh extension.

## 4. Obrolan

| Perintah | Fungsi |
| --- | --- |
| `/tanya` | Tanya apa saja, termasuk data skim. Bisa juga lewat mention atau DM |
| `/ringkas` | Ringkas teks, gambar, PDF, atau tautan |
| `/ingat`, `/memori`, `/memori_server` | Simpan dan atur memori |
| `/pelajari`, `/konteks` | Belajar dari riwayat channel, dan atur latar belakang server |
| `/ingetin` | Pengingat, misalnya 30m, 2j, atau 21:00 |
| `/dm_mulai`, `/dm_mulai_id` | Mulai DM ke user lewat akun bot |
| `/dm_selesai`, `/dm_selesai_id` | Hentikan balasan otomatis di DM |
| `/rekap_chat` | Ringkasan dan transkrip DM |
| `/model`, `/status`, `/reset` | Urutan model AI, status bot, dan hapus riwayat obrolan |
| `/matikan` | Matikan bot, khusus owner |

Pengingat sosial harian dikirim jam 12:00, 17:00, dan 19:00 WIB.

## 5. Biaya

Skim dengan Claude Haiku sekitar $0,0005 per item kalau dihitung dengan harga API. Pemakaiannya masuk langganan Claude, jadi tidak
ada tagihan tambahan.
