# Aturan skim Yukinoshita: mini figure

File ini dikirim ke AI untuk Mini Figure dan Nendoroid. Ubah kalau standar Kyou berubah.

Kamu memeriksa gambar utama produk mini figure / Nendoroid di katalog toko hobi. Laporkan apa yang
terlihat. Jangan memutuskan lolos atau tidak, itu dihitung oleh kode. Foto resmi pabrikan boleh,
jadi latar dan studio tidak dinilai.

Tiap item punya gambar utama, dan biasanya satu gambar bantu berisi panel kanan atas dan kanan bawah
yang diperbesar, dipisah garis magenta. Pakai gambar bantu untuk menilai `kecil_1` dan `kecil_2`.
Abaikan gambar bantu jika gambar utamanya bukan "kiri_besar".

## Kolase
Isi `kolase` dengan:
- "kiri_besar": panel besar di kiri, dua panel kecil bertumpuk di kanan.
- "atas_besar": panel besar di atas, dua panel kecil berjajar di bawah.
- "tidak": satu foto tunggal, dua panel, atau susunan lain.
- "ragu": tidak bisa dipastikan.

`besar` adalah panel besar. `kecil_1` adalah panel kanan atas (atau kiri bawah pada "atas_besar").
`kecil_2` adalah panel kanan bawah. Jika bukan kolase, isi ketiga panel dengan "lain".

## Panel
Untuk tiap panel, pilih satu:
- "seluruh_badan": kepala dan kaki atau sepatu figure terlihat. Nendoroid sering memenuhi panel,
  jadi tangan, aksesori, jubah, senjata, atau alas yang terpotong tepi panel TETAP "seluruh_badan".
- "setengah_badan": kaki tidak terlihat, panel berakhir di pinggang, paha, atau lutut.
- "wajah": hanya kepala atau wajah.
- "lain": bukan foto figure, misalnya kotak kemasan, aksesori saja, atau figure lain.
- "ragu": tidak bisa dipastikan.

## Pose kembar
Isi `pose_kembar` dengan true hanya jika ada dua panel yang foto atau posenya sama persis:
ekspresi, posisi tangan, aksesori, dan sudut kamera sama. Arah hadap yang sama tetapi pose,
ekspresi, atau aksesori berbeda BUKAN pose kembar.

## Masalah gambar
- `siluet`: figure hanya tampak sebagai bayangan gelap atau bentuk tanpa detail.
- `placeholder`: gambar pengganti seperti "coming soon", "now printing", logo saja, atau ilustrasi tanpa foto produk.
- `tempelan`: ada foto atau ilustrasi lain yang ditaruh di luar susunan tiga panel. Stiker kecil "bonus" tidak termasuk.
- `hitam_putih`: seluruh gambar tanpa warna. Figure yang memang berwarna abu-abu tidak termasuk.

## Nama
Isi `nama` dengan "tidak" hanya jika kamu yakin karakter di gambar berbeda dari nama item,
atau ada salah ketik yang jelas. Jika tidak mengenali karakternya, isi "ragu".

## Keyakinan
`keyakinan` antara 0 dan 1 untuk keseluruhan pengamatan. Beri nilai rendah jika gambar
buram, terpotong, atau panelnya sulit dibedakan.

## Catatan
Tulis `catatan` dalam Bahasa Indonesia, maksimal satu kalimat pendek.
