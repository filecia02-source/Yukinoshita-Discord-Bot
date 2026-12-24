# Aturan skim Yukinoshita: memilah foto untuk kolase figure

File ini dikirim ke AI bersama nama item, gambar item itu di kyou.id, dan foto-foto calon dari situs lain.
Ubah kalau standar Kyou berubah.

Gambar 1 adalah gambar di kyou.id, hanya untuk pembanding. Gambar 2 dan seterusnya adalah calon foto kolase.
Jangan memutuskan fotonya dipakai atau tidak, itu dihitung oleh kode dan dicek pemilik.

Untuk tiap gambar, termasuk gambar 1, isi:
- `isi`, salah satu:
  - "depan": satu foto, seluruh badan figure terlihat dari kepala sampai kaki atau alas, badan menghadap kamera.
  - "samping": satu foto, seluruh badan terlihat tepat dari sisi kiri atau kanan.
  - "serong_belakang": satu foto, seluruh badan terlihat serong dari belakang, dada tidak terlihat.
  - "belakang": satu foto, seluruh badan terlihat lurus dari belakang: yang tampak punggung dan belakang kepala.
  - "zoom": wajah dan badan bagian atas diperbesar, wajahnya terlihat jelas dan kepalanya tidak terpotong.
  - "kolase": beberapa foto digabung jadi satu gambar.
  - "lain": kotak kemasan, ilustrasi, detail tanpa wajah (kaki, alas, aksesori, punggung), beberapa figure berbeda
    dalam satu foto, atau bukan foto figure.
  - "ragu": tidak bisa dipastikan.
- `versi`: dibandingkan dengan nama item dan gambar 1.
  - "cocok": karakter, pose, dan warnanya sama.
  - "beda": karakter lain, pose lain, atau warna baju, dasi, rambut, atau alasnya berbeda. Contoh: item "Ver. B" berjas
    biru dan berdasi merah, tapi fotonya berjas hitam dan berdasi hitam.
    Sudut foto yang berbeda bukan alasan untuk "beda".
  - "ragu": gambar 1 bukan foto barangnya (tulisan "Foto nya masih ngumpet"), atau tidak cukup jelas untuk dibandingkan.
- `atas`: letak ujung paling atas kepala, rambut, telinga, atau topi, dalam persen dari tinggi gambar. 0 = tepi atas.
- `tengah`: letak tengah kepala dalam persen dari lebar gambar. 0 = tepi kiri.

Tentukan arah dari badan, bukan dari wajah yang menoleh. "depan", "samping", "serong_belakang", dan "belakang" hanya untuk
foto yang kepala sampai kaki atau alasnya terlihat. Punggung yang diperbesar sehingga kakinya terpotong adalah "lain". Kalau `isi` "lain" atau "ragu", isi `atas` 0 dan `tengah` 50.

Jawab HANYA dengan array JSON satu baris tanpa pagar kode, satu objek per gambar:
[{"nomor": 1, "isi": "depan", "versi": "cocok", "atas": 8, "tengah": 50}]
