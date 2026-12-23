# Berkontribusi

Bot ini dipakai untuk pekerjaan DB Image di Kyou, jadi perubahan harus aman untuk data kerja yang sungguhan.

## Sebelum mengirim perubahan

1. Jalankan semua test: `python -m unittest discover -s tests -p "test_*.py"`.
2. Cek sintaks extension: `node --check extension/<file>.js` untuk tiap file yang diubah.
3. Kalau extension berubah, naikkan `version` di `extension/manifest.json`.
4. Kalau aturan skim berubah (`skim_rules*.md` atau `decide_*` di `skim_agent.py`), naikkan `RULES_VERSION`
   dan tambahkan test. Untuk merch atau mini, pakai gambar contoh di `tests/fixtures/skim/`.
5. Jangan pernah commit `.env`, `data/`, `bot_config.json`, atau `extension/config.local.json`.

## Aturan perilaku Auto Skim

- Tidak boleh ada jalur yang menandai Revision tanpa klik persetujuan dari pemilik akun.
- Checked tanpa persetujuan hanya lewat `auto_mark.py`: bawaannya mati dan kategorinya harus lulus uji kering.
- Item yang sudah punya tanda tidak boleh diubah.
- Kalau ragu, keluarkan status `ragu`, jangan menebak.

## Gaya

- Teks untuk pengguna (Discord, extension, README) ditulis dalam bahasa Indonesia yang singkat dan jelas.
- Komentar kode menjelaskan alasan, bukan mengulang isi kodenya.
