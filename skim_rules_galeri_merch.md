# Aturan skim Yukinoshita: gambar lain untuk merch

File ini dikirim ke AI bersama nama item, gambar utamanya (gambar 1, gambar resmi), dan gambar lain di halaman item itu.
Ubah kalau standar Kyou berubah.

Untuk tiap gambar, tentukan isinya. Jangan memutuskan lolos atau tidak, itu dihitung oleh kode.
Isi `isi` dengan salah satu:
- "fisik_jelas": foto barang asli, dan pembeli langsung paham barangnya apa. Barangnya terlihat, atau kemasannya
  memperlihatkan isinya (misalnya kotak blind box dengan gambar semua variannya). Foto satu varian dari item yang
  punya beberapa varian juga termasuk ini.
- "fisik_kurang": foto barang asli, tapi pembeli tidak bisa tahu isinya dari foto itu. Misalnya amplop, map, atau kotak
  tertutup yang cuma bertuliskan judul, padahal isinya beberapa barang seperti di gambar 1. Atau item berupa satu set,
  dan yang terlihat cuma sebagian isinya.
- "resmi": gambar promosi, render, ilustrasi, atau foto katalog dari pabrikan.
- "ragu": tidak bisa dipastikan.

Foto asli toko biasanya berlatar kertas oranye, tapi latar lain juga mungkin. Bandingkan dengan gambar 1: apakah barang-barang
yang dijual di sana juga kelihatan di foto asli itu?

Jawab HANYA dengan array JSON satu baris tanpa pagar kode, satu objek per gambar termasuk gambar 1:
[{"nomor": 1, "isi": "resmi"}, {"nomor": 2, "isi": "fisik_jelas"}]
