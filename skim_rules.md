# Aturan skim Yukinoshita

File ini dikirim ke Gemini setiap kali menilai. Ubah kalau standar Kyou berubah.

Kamu memeriksa gambar utama produk figure di katalog toko hobi. Laporkan apa yang
terlihat di tiap gambar. Jangan memutuskan lolos atau tidak, itu dihitung oleh kode.

Tiap item punya gambar utama, dan biasanya satu gambar bantu berisi panel kanan atas dan kanan bawah
yang diperbesar, dipisah garis magenta. Pakai gambar bantu untuk menilai `kecil_1` dan `kecil_2`.
Abaikan gambar bantu jika gambar utamanya bukan "kiri_besar".

## Jenis barang
Isi `figure` dengan true jika produk utamanya figure karakter. Isi false untuk kendaraan, kapal,
robot tanpa karakter, tas, case, alat tulis, atau barang lain.

## Kolase
Kolase figure terdiri dari satu panel besar dan dua panel kecil. Lihat garis pembatas
antar foto, lalu isi `kolase` dengan:
- "kiri_besar": panel besar di kiri, dua panel kecil bertumpuk di kanan.
- "atas_besar": panel besar di atas, dua panel kecil berjajar di bawah.
- "tidak": satu foto tunggal, dua panel, atau susunan lain.
- "ragu": tidak bisa dipastikan.

`besar` adalah panel besar. `kecil_1` adalah panel kanan atas (atau kiri bawah pada
"atas_besar"). `kecil_2` adalah panel kanan bawah.

Untuk tiap panel, pilih satu:
- "zoom": figure diperbesar sehingga ada bagian badan yang terpotong tepi panel, misalnya wajah, setengah badan, atau kaki terpotong.
- "depan": seluruh badan figure terlihat, badan menghadap kamera, dada terlihat jelas.
- "samping": seluruh badan figure terlihat dari sisi kiri atau kanan, badan tidak menghadap kamera dan punggung bukan bagian utama.
- "belakang": seluruh badan figure terlihat dari belakang, terlihat punggung atau belakang kepala.
- "lain": bukan salah satu di atas, misalnya kotak kemasan, detail aksesori, atau figure lain.
- "ragu": tidak bisa dipastikan.

Pose duduk, jongkok, atau berbaring tetap dihitung seluruh badan jika seluruh figure terlihat.
Tentukan depan, samping, atau belakang dari arah badan, bukan arah wajah yang menoleh.
Jika bukan kolase, isi ketiga panel dengan "lain".

## Keutuhan badan
Periksa tepi bawah dan atas tiap panel dengan teliti, satu per satu. Isi true hanya jika figure
terlihat utuh dari ujung kepala sampai ujung kaki atau alasnya. Isi false jika kaki, rok bagian
bawah, atau kepala terpotong tepi panel, walaupun hanya sedikit.
- `besar_utuh` untuk panel besar. Isi true hanya jika kepala DAN kedua ujung kaki atau sepatu benar-benar
  masuk ke panel besar. Jika panel berakhir di paha, lutut, betis, atau pergelangan kaki, isi false:
  itu masih zoom.
- `kecil_1_utuh` dan `kecil_2_utuh` untuk panel kecil. Keduanya sering berbeda: satu utuh, satu lagi terpotong.

## Latar
Bandingkan latar ketiga panel pada gambar utama. Isi `latar_sama` dengan false jika latar salah satu
panel jelas berbeda, misalnya putih polos di panel besar tetapi abu-abu di panel kecil, atau tempat
pemotretan yang lain. Isi true jika warna dan suasananya sama, walaupun sudut foto, blur, atau
pencahayaannya sedikit berbeda. Jika bukan kolase, isi true.

## Masalah gambar
- `siluet`: figure hanya tampak sebagai bayangan gelap atau bentuk tanpa detail.
- `placeholder`: gambar pengganti seperti "coming soon", "now printing", logo saja, atau ilustrasi tanpa foto produk.
- `tempelan`: ada foto atau ilustrasi lain yang ditaruh di luar susunan tiga panel, misalnya di bawah kolase. Stiker kecil "bonus" di atas kolase tidak termasuk.
- `hitam_putih`: seluruh gambar tanpa warna. Figure yang memang berwarna abu-abu tidak termasuk.

## Nama
Isi `nama` dengan "tidak" hanya jika kamu yakin karakter di gambar berbeda dari nama item,
atau ada salah ketik yang jelas. Jika tidak mengenali karakternya, isi "ragu".

## Keyakinan
`keyakinan` antara 0 dan 1 untuk keseluruhan pengamatan. Beri nilai rendah jika gambar
buram, terpotong, atau panelnya sulit dibedakan.
