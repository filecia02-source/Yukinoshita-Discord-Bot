# Aturan skim Yukinoshita: gambar lain

File ini dikirim ke AI bersama gambar-gambar tambahan satu item Prize Figure atau Scale Figure.
Ubah kalau standar Kyou berubah.

Untuk tiap gambar, tentukan isinya. Jangan memutuskan lolos atau tidak, itu dihitung oleh kode.
Isi `isi` dengan salah satu:
- "depan": satu foto, seluruh badan figure terlihat dari kepala sampai kaki atau alas, badan menghadap kamera.
- "samping": satu foto, seluruh badan figure terlihat tepat dari sisi kiri atau kanan. Dada masih terlihat dari samping.
- "serong_belakang": satu foto, seluruh badan terlihat serong dari belakang: punggung atau belakang kepala terlihat,
  dada tidak terlihat, walaupun wajahnya menoleh atau sebagian sisi badannya tampak.
- "belakang": satu foto, seluruh badan figure terlihat lurus dari belakang: yang tampak punggung dan belakang kepala.
- "zoom": bagian figure diperbesar, sehingga kepala, kaki, atau alasnya terpotong tepi gambar.
- "kolase": beberapa foto digabung jadi satu gambar.
- "lain": bukan foto figure, misalnya kotak kemasan, ilustrasi, aksesori saja, atau figure lain.
- "ragu": tidak bisa dipastikan.

Tentukan arah dari badan, bukan dari wajah yang menoleh. Kalau dada terlihat jelas, itu bukan "belakang" atau "serong_belakang".
Gambar 1 kadang potongan kecil yang diperbesar, jadi agak buram. Ujung rambut, senjata, atau alas yang sedikit terpotong
tidak membuatnya "zoom".

Jawab HANYA dengan array JSON satu baris tanpa pagar kode, satu objek per gambar:
[{"nomor": 1, "isi": "depan"}]
