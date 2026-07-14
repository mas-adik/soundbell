# Histori Pekerjaan - 2026-07-14

## Tujuan

Memperbaiki SoundsBell setelah mati listrik menyebabkan IP X100 berubah dan announcement tidak terdengar, sekaligus menyederhanakan dashboard dan melindungi pengaturan administratif.

## Fase 1 - Ketahanan X100 dan Scheduler

- Fallback benar-benar memakai jam laptop ketika X100 offline, error, atau data sinkronisasi stale.
- Offset lama X100 tidak lagi dipakai tanpa batas.
- Pencegahan trigger ganda memakai monotonic clock agar aman ketika sumber waktu berpindah.
- Konfigurasi IP/port X100 disimpan dan dapat diterapkan tanpa restart.
- Dashboard menyediakan Tes Koneksi, Simpan & Reconnect, dan Sync Sekarang.
- Ditambahkan API konfigurasi, tes, sync, dan riwayat announcement.
- Playback mencatat sumber waktu dan hasilnya.

## Fase 2 - Operator dan Admin

- Dashboard default berada dalam mode operator.
- Operator dapat melihat status/jadwal serta memakai Bunyi Sekarang dan Stop.
- Perubahan jadwal, upload, delay, X100, dan riwayat dilindungi sesi admin.
- PIN disimpan sebagai PBKDF2-SHA256 dengan salt.
- Secret sesi dibuat otomatis dan persisten.
- Sesi admin berakhir otomatis setelah 15 menit.
- PIN awal instalasi pertama adalah `1234` atau nilai `SOUNDSBELL_ADMIN_PIN`.

## Fase 3 - UI Mobile-first

- Dashboard dibagi menjadi Beranda, Jadwal, Audio, dan Pengaturan.
- HP memakai bottom navigation.
- Desktop memakai sidebar kiri.
- Kontrol admin hanya tampil setelah login.
- Koleksi audio ditampilkan dalam daftar ringkas.
- Pengaturan delay dan X100 dipindahkan ke halaman Pengaturan.

## Fase 4 - Ketahanan Data dan Audio

- Penulisan JSON bersifat atomik.
- Versi valid sebelumnya disimpan sebagai `.bak`.
- File utama yang rusak dipulihkan otomatis dari backup.
- Kegagalan inisialisasi audio tidak lagi mematikan dashboard atau scheduler.
- Playback memakai antrean agar announcement tidak saling memotong.
- Stop menghentikan audio aktif dan membersihkan antrean.
- Admin dapat mencoba inisialisasi ulang audio tanpa restart.
- Halaman Audio menampilkan status engine, file aktif, antrean, error, dan riwayat.

## Validasi

- Syntax Python dan JavaScript valid.
- JSON valid.
- Unit test fallback X100 dan konfigurasi runtime lulus.
- Audit perlindungan 13 endpoint admin lulus.
- Tes hash PIN lulus.
- Tes recovery JSON rusak dari `.bak` lulus.
- Struktur audio worker dan antrean tervalidasi.
- Pengujian aktual di notebook lulus: dashboard, audio, X100, fallback, pengaturan persisten, auto-start, dan pemulihan setelah notebook mati karena baterai habis.

## Shortcut Home Screen

- Ditambahkan ikon lonceng SoundsBell resolusi tinggi.
- Ditambahkan favicon, Apple Touch Icon, theme color, metadata standalone, dan Web App Manifest.
- Shortcut lama di HP harus dihapus dan dibuat ulang agar ikon baru digunakan.

## Catatan Repository

`settings.json`, backup runtime, history playback, cache Python, dan MP3 upload diabaikan oleh Git. Hal ini penting karena `settings.json` produksi berisi hash PIN serta secret sesi. Aplikasi dapat membuat settings runtime saat pertama dijalankan.

