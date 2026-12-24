# Fitur Yukinoshita

Ringkasan semua fitur per 24 Desember 2026. Yukinoshita adalah bot Discord dan extension Chrome untuk pekerjaan DB Image
di Kyou. Penjelasan lengkap dan gambar contohnya ada di [README.md](README.md).

## 1. Mode Screening

Yukinoshita membuka halaman kategori di kyou.id, memeriksa gambar utama tiap item, lalu menyarankan **Checked** atau
**Revision** beserta alasannya.

- **10 kategori:** Prize Figure, Scale Figure, Mini Figure, Nendoroid, Keychain, Badge, Acrylic Stand, Plush,
  Miscellaneous, dan Japanese Manga.
- **Jendela sendiri:** satu perintah `/skim` membuka jendela Chrome terpisah dengan filter kategori yang dipilih. Tab
  kerjamu tidak terganggu. Halaman berganti sendiri, dan notif muncul di kyou.id kalau sudah selesai.
- **Beberapa kategori berurutan:** `4 merch berurutan`, `Prize + Scale Figure berurutan`, atau
  `Semua 6 kategori berurutan`.
- **Mesin AI:** Claude Haiku (bawaan, lewat langganan Claude) atau Gemini (API key gratis). AI hanya melaporkan isi
  gambar. Keputusannya dibuat kode berdasarkan aturan kategori.
- **Item yang sudah bertanda dilewati**, kecuali `termasuk_lama:True`.

### Mode skim

| Mode | Fungsi |
| --- | --- |
| Saran | Bawaan. Saran tampil di kartu item |
| Bayangan | Saran disembunyikan, untuk menguji akurasi |
| Belajar kategori baru | Mencatat gambar dan tanda yang sudah ada, tanpa menilai |

### Standar per kategori

| Kategori | Standar gambar utama |
| --- | --- |
| Prize dan Scale Figure | Kolase: panel kiri zoom, kanan atas seluruh badan depan, kanan bawah seluruh badan belakang, latar sama |
| Nendoroid dan Mini Figure | Kolase tiga panel seluruh badan dengan pose atau posisi berbeda, tanpa zoom |
| Merch (Keychain, Badge, Acrylic Stand, Plush, Miscellaneous) | Foto fisik di kertas oranye terang. Hanya Ready Stock yang dinilai |
| Japanese Manga | Sama dengan merch, ditambah nomor jilid di sampul harus cocok dengan nama item |

- **Gambar lain ikut dicek:**
  - Figure: kalau kolasenya belum punya foto belakang.
  - Merch: kalau gambar utamanya masih gambar resmi.
- **Lokasi barang merch:** item yang perlu difoto dicek dulu lokasinya. Kalau adanya di Alpha, hasilnya ragu.
  Toko dan raknya tampil di halaman riwayat, dan bisa disaring dengan **Bisa difoto**.
- **Typo judul seri** dicek di semua kategori, misalnya "Jujutsu Kaizen" yang seharusnya "Jujutsu Kaisen".
- **Ragu:** item yang tidak yakin dinilai tidak diberi saran. Sebabnya ditulis, dan kamu yang memutuskan.

### Alasan Revision

| Alasan | Artinya |
| --- | --- |
| Bad Main Image | Kolase tidak sesuai standar, atau latarnya bukan kertas oranye terang |
| Perlu Foto Fisik | Gambar utama merch masih gambar resmi |
| Image only 1 | Item cuma punya satu gambar |
| Wrong Item Name | Barang, nomor jilid, atau ejaan judul seri tidak cocok dengan nama item |

### Persetujuan dari halaman riwayat

- Semua saran terkumpul di halaman riwayat extension. Isinya tab **Perlu disetujui**, **Ragu**, **Otomatis**, dan
  **Ditolak**.
- Bisa disaring per kategori, tanggal, atau alasan.
- Saran bisa disetujui atau ditolak satu per satu maupun sekaligus.
- **Setujui:** Yukinoshita menandai item itu di kyou.id dari jendela belakang, satu per satu, lengkap dengan status
  antreannya.
- **Batalkan tolak:** saran yang sudah ditolak bisa dikembalikan.
- **Revision tidak pernah ditandai tanpa persetujuanmu.**

### Checked otomatis

Bawaannya mati. Kalau dinyalakan, item ditandai Checked tanpa persetujuan hanya jika:

- hasilnya Checked tanpa keraguan, dan nama itemnya sudah dicek;
- item punya minimal dua gambar dan belum punya tanda;
- gambarnya tidak berubah sejak dinilai;
- untuk figure, Claude dan Gemini sama-sama setuju.

Pengamannya:

- **Uji kering dulu:** kategori lulus kalau 25 saran Checked terakhir cocok dengan tandamu, dan 10 Revision terakhir
  tidak ada yang disarankan Checked.
- **Batas harian:** maksimal 300 item per hari.
- **Cek hasil:** hasilnya dicek di tab **Otomatis**. Satu item ditandai **Salah** langsung mematikan fitur ini.
- **Kategori yang lulus (23 Des):** Keychain, Badge, Acrylic Stand, Miscellaneous, dan Prize Figure. Scale Figure belum.

### Perintah `/skim`

| Perintah | Fungsi |
| --- | --- |
| `/skim aksi:Mulai kategori:X` | Mulai skim. Opsinya `batas`, `otomatis`, `stok`, `mode`, `mesin`, dan `termasuk_lama` |
| `/skim aksi:Status` | Perkembangan sesi, Checked otomatis, dan hasil uji kering |
| `/skim aksi:Riwayat` | Buka hasil skim |
| `/skim aksi:Laporan` | Akurasi dibanding tandamu |
| `/skim aksi:Stop` | Hentikan sesi dan antrean Checked otomatis |

## 2. Mode Revisi

Untuk item yang sudah bertanda Revision, baik dari saran Yukinoshita maupun ditandai staf sendiri.

- **Perbarui daftar** membaca antrean Revision di Image Review lewat jendela sendiri, hanya setelah tombolnya ditekan. Kalau
  banyak item tidak terbaca, daftar lama dipertahankan.

### Cari foto

- Berisi item bertanda Revision yang gambarnya cuma satu (figure, merch, dan manga) atau gambar utamanya perlu diganti
  (figure dan merch).
- Foto dicari lewat Google Lens, barcode, atau nama. Klik kanan foto di situs mana pun untuk mengirimnya ke item yang sedang
  dibuka.
- Mencari foto figure di Otakumode, atau mengambilnya lewat tombol **Ambil foto dari halaman ini** di MyFigureCollection, Hpoi,
  Entertainment Earth, BigBadToyStore, bilibili, dan situs resmi pabrik.
- AI memilah foto zoom, depan, dan belakang, lalu memberi tanda kalau versinya terlihat beda.
- Kolase tiga panel tersusun otomatis. Fotonya bisa diganti, digeser, dan diperbesar sebelum diunduh.
- Garis pembatasnya bisa putih atau hitam, dan semua foto figure bisa diunduh sekaligus ke `C:/FOFIS/DB image/Yukinoshita`.
- **Buka Image Manager** membuka halaman gambar item itu di team.kyou.id. Upload tetap dilakukan sendiri.

### Foto fisik per rak

- Dibuka dari tombol **Mode Revisi** di extension. Isinya item yang perlu foto fisik, urut per rak.
- Tab **Bisa difoto** (SS, Omega, RPO BDE), **Alpha**, **Toko lain**, **Lokasi belum jelas**, dan **Sudah difoto**.
- **Baca lokasi** membaca stok item yang lokasinya belum tercatat, tanpa mengubah tandanya.
- `/rak` di Discord untuk mengecek rak dan mencari barang dari HP.

## 3. KPI dan laporan

- **`/progress`:** persen target, jumlah item, pace, dan proyeksi akhir hari, dibaca dari Image Review di team.kyou.id.
  `tampil:Riwayat` menampilkan capaian hari sebelumnya. Jumlah barang Arrival yang belum dipilah juga ikut ditampilkan.
- **Pengingat KPI:** 10:00–19:00 di channel `work`, paling sering tiap 2 jam, kalau pace kurang atau ada Arrival
  belum dipilah. Matikan dengan `/progress pengingat:Mati`.
- **Laporan D2D:** otomatis jam 19:00 WIB, atau lewat `/laporan`.
  - Screening diisi dari jumlah Revision, Skim Image dari jumlah Checked. Arrival kamu isi sendiri.
  - Tanda yang dibuat saat bot mati dikirim ulang oleh extension.
- **Akurasi mingguan:** tiap Senin mulai 09:00 di channel `work`.
- **`/plan`:** atur dan lihat Plan Kerja harian (Full Skim atau Full Revisi).

## 4. Obrolan dan asisten

- **Tanya data skim:** mention `@Yukinoshita`, DM, atau `/tanya`. Contohnya: "kemarin aku nandain berapa?" atau
  "item 176920 kenapa direvisi". Angkanya dihitung kode, AI hanya menyusun kalimat. Data skim hanya dijawab untuk
  pemilik bot.
- **`/ringkas`:** meringkas teks panjang atau isi tautan. Bisa membaca gambar, PDF, dan teks.
- **Memori:**
  - `/ingat` menyimpan catatan.
  - `/memori` mengelola memori pribadi.
  - `/memori_server` mengelola memori anggota server.
  - `/pelajari` belajar dari riwayat channel atau teks.
  - `/konteks` mengatur latar belakang khusus server.
- **Pengingat:**
  - `/ingetin` untuk pengingat kustom, misalnya 30m, 2j, atau 21:00.
  - Pengingat sosial harian jam 12:00, 17:00, dan 19:00 WIB.
- **DM lewat bot:**
  - `/dm_mulai` dan `/dm_mulai_id` memulai DM ke user lewat akun bot.
  - `/dm_selesai` dan `/dm_selesai_id` menghentikan balasan otomatis.
  - `/rekap_chat` menampilkan ringkasan dan transkrip DM.
- **Lainnya:** `/model` (urutan model AI), `/status`, `/reset` (riwayat obrolan channel), `/bantuan`, dan
  `/matikan` (khusus owner).

## 5. Keamanan dan biaya

- Token dan data kerja hanya ada di PC: `.env`, `bot_config.json`, `data/`, dan `extension/config.local.json`. Semuanya
  dikecualikan dari Git.
- Extension memakai sesi login Chrome. Password tidak disimpan.
- Gambar item dikirim ke Claude atau Gemini untuk dinilai.
- **Biaya Claude Haiku untuk skim:** sekitar $0,0005 per item kalau dihitung dengan harga API. Totalnya sekitar $0,89
  untuk 1.684 item (22–23 Des). Pemakaiannya masuk ke langganan Claude, jadi tidak ada tagihan tambahan.
