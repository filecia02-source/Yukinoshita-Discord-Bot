# Keamanan

## Yang tidak pernah masuk repo

- `.env`: token Discord, token Claude (`CLAUDE_CODE_OAUTH_TOKEN`), API key Gemini, ID pemilik dan channel.
- `bot_config.json`, `data/`, `arsip/`: memori, riwayat chat, plan kerja, dan hasil skim (`data/skim.sqlite3`).
- `extension/config.local.json`: token lokal antara extension dan bot.

Semuanya sudah ada di `.gitignore`. Jangan upload lewat web GitHub, karena cara itu mengabaikan `.gitignore`.

## Batasan yang sengaja dipasang

- Server skim hanya mendengar di `127.0.0.1` dan menolak permintaan tanpa token lokal extension.
- Extension tidak menandai item apa pun tanpa persetujuan, melewati item yang sudah punya tanda, dan berhenti
  di kegagalan pertama. Password kyou.id tidak pernah disimpan; yang dipakai sesi login di Chrome.
- Di `team.kyou.id`, extension hanya membaca teks halaman Image Review. Yang disimpan cuma angka KPI
  dan daftar barang Arrival yang belum dipilah, di PC ini.
- Untuk figure yang butuh dicek, extension membuka halaman itemnya di tab belakang jendela Yukinoshita, satu per satu,
  dan hanya membaca alamat gambarnya.
- Claude dijalankan lewat `claude -p` dengan semua tool PC dimatikan, dan hanya
  untuk permintaan pemilik bot.
- Bot tidak punya perintah untuk membuka file atau menjalankan program di PC. Data kerja hanya dibagikan ke pemilik bot.

## Melaporkan masalah keamanan

Jangan buka issue publik untuk celah keamanan atau token yang bocor. Hubungi pemilik repo secara pribadi
lewat GitHub. Kalau token sempat ter-commit, anggap bocor: buat ulang tokennya dulu, baru hapus dari riwayat Git.
