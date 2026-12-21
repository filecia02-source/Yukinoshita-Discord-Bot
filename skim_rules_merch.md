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

## Nama
Isi `nama` dengan "tidak" hanya jika kamu yakin barang atau karakter di gambar berbeda dari nama
item. Jika tidak mengenali karakternya, isi "ragu".

## Keyakinan
`keyakinan` antara 0 dan 1 untuk keseluruhan pengamatan. Beri nilai rendah jika gambar
buram atau sulit dibedakan.
