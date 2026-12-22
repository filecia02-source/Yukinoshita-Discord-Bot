# Aturan skim Yukinoshita: merch

File ini dikirim ke AI untuk Badge, Plush, Keychain, Acrylic Stand, Japanese Manga, dan Miscellaneous.
Ubah kalau standar Kyou berubah.

Kamu memeriksa gambar utama produk merch di katalog toko hobi. Laporkan apa yang terlihat.
Jangan memutuskan lolos atau tidak, itu dihitung oleh kode. Barang ini sudah ready stock, jadi
gambar utamanya harus foto fisik buatan toko.

## Foto
Isi `foto` dengan:
- "fisik": foto asli barangnya yang dipotret toko. Biasanya barang masih di plastik kemasan,
  ada pantulan cahaya, bayangan, kerutan plastik, atau latar nyata seperti kertas, kain, meja, dinding.
- "resmi": gambar dari pabrikan atau penerbit. Contohnya render digital, ilustrasi, mockup,
  latar putih atau abu-abu polos rapi, banner dengan logo atau tulisan merek di tepi gambar,
  atau foto promosi studio pabrikan.
- "ragu": tidak bisa dipastikan.

## Latar
Isi `latar` dengan:
- "oranye_studio": kertas latar oranye terang yang polos dan rata, tanpa kerutan, tanpa lipatan,
  tanpa sudut ruangan. Warnanya oranye kekuningan dan terang.
- "oranye_kain": kain atau satin oranye yang berkerut, berlipat, atau mengilap, atau dinding
  oranye kemerahan yang redup.
- "meja": barang diletakkan di meja, lantai, atau permukaan kayu, walaupun bagian atasnya oranye.
- "lain": latar lain, misalnya putih, abu-abu, atau ruangan.
- "ragu": tidak bisa dipastikan.

## Kualitas
Isi `kualitas` dengan "jelek" jika foto gelap, kusam, buram, miring parah, atau kena pantulan
cahaya yang menutupi barangnya. Isi "bagus" jika terang dan tajam. Posisi barang yang terpotong
atau kecil di tengah tidak membuat foto jelek. Isi "ragu" jika tidak bisa dipastikan.

## Masalah gambar
- `placeholder`: gambar pengganti seperti "coming soon", "now printing", atau logo saja.

## Tulisan
- `tertulis`: tulisan terpenting di kemasan atau sampul, yaitu judul, nama karakter, atau merek.
  Maksimal 8 kata, boleh ditulis dalam huruf Latin. Kosongkan kalau tidak ada yang terbaca.
- `jilid`: khusus manga, nomor jilid yang tercetak di sampul, dalam angka. Jangan ambil dari nama item.
  Jangan tertukar dengan jumlah cetakan, tahun, atau harga di pita promosi. Isi 0 kalau tidak terbaca
  atau bukan manga.

## Nama
Bandingkan nama item dengan `tertulis` dan yang terlihat di gambar. Isi `nama` dengan:
- "tidak": ada bukti jelas barangnya beda, yaitu judul, karakter, merek, atau jenis barang yang lain
  (misalnya nama bilang acrylic stand, gambarnya badge). Tulis buktinya di `catatan`.
- "cocok": tulisan atau karakternya sesuai dengan nama item.
- "ragu": tidak ada tulisan yang terbaca dan kamu tidak yakin karakternya. Jangan menebak dari wajah saja.

Nomor jilid tidak perlu kamu bandingkan, itu dihitung oleh kode. Judul Jepang dengan terjemahan atau
ejaan Latinnya adalah judul yang sama. Item [Random] atau satu set boleh menampilkan karakter apa pun.

## Keyakinan
`keyakinan` antara 0 dan 1 untuk keseluruhan pengamatan. Beri nilai rendah jika gambar
buram atau sulit dibedakan.
