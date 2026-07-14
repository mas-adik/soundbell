# Histori Pekerjaan - 2026-07-02

## Konteks Proyek

SoundsBell adalah aplikasi Flask ringan untuk memutar announcement/bell di tempat kerja.
Aplikasi berjalan di notebook lama Windows 7 yang standby 24/7, terhubung ke amplifier/speaker dan jaringan WiFi.

Sebelum pekerjaan ini, scheduler memakai jam lokal notebook (`datetime.now()`), sehingga announcement bisa meleset saat jam notebook berubah atau drift.

Target perubahan:
- Jam acuan SoundsBell mengikuti fingerprint Solution X100.
- X100 tetap aman, hanya dibaca waktunya secara read-only.
- Jadwal announcement tetap dikelola di SoundsBell.
- Announcement berbunyi beberapa detik setelah bell X100.
- Delay bisa diatur dari dashboard.
- Aplikasi bisa berjalan hidden/background di Windows.

## Informasi Device X100

- IP: `10.10.21.109`
- Port: `4370`
- Koneksi: jaringan lokal yang sama dengan notebook/laptop.
- Fungsi X100 saat ini: absensi aktual dan bell biasa.
- Aplikasi presensi: custom dari subcont.

Prinsip integrasi:
- Tidak mengubah jam X100.
- Tidak mengambil log absensi.
- Tidak mengubah user/device setting.
- Tidak membuka koneksi persistent.
- Pola koneksi hanya `connect -> get_time -> disconnect`.

## File Yang Ditambahkan

### `clock_sync.py`

Modul read-only untuk membaca waktu X100 memakai library `pyzk`.

Fungsi utama:
- Membaca waktu device.
- Menghitung offset antara jam X100 dan jam lokal.
- Menyediakan `get_reference_time()` untuk scheduler.
- Menyediakan status JSON untuk dashboard.
- Fallback ke jam lokal jika X100/library tidak tersedia.

### `test_x100_time.py`

Script test satu kali untuk membaca jam X100.

Perintah:
```cmd
python test_x100_time.py
```

Hasil test saat development:
```text
Testing read-only X100 time sync: 10.10.21.109:4370
Device time    : 2026-07-02 13:23:37
Offset seconds : 5.836
Status         : OK
```

### `settings.json`

Menyimpan setting lokal aplikasi:
```json
{
  "play_delay_seconds": 3
}
```

Nilai ini bisa diubah dari dashboard.

### `start_bell.bat`

Menjalankan aplikasi dari path Windows:
```bat
@echo off
cd /d C:\soundsbell
python app.py
```

### `start_bell_hidden.vbs`

Menjalankan `start_bell.bat` tanpa jendela CMD terlihat:
```vbscript
Set WshShell = CreateObject("WScript.Shell")
WshShell.Run Chr(34) & "C:\soundsbell\start_bell.bat" & Chr(34), 0
Set WshShell = Nothing
```

### `stop_bell.bat`

Menghentikan proses Python:
```bat
@echo off
taskkill /F /IM python.exe
```

Catatan: ini akan mematikan semua proses `python.exe`. Aman jika notebook hanya dipakai untuk SoundsBell.

## File Yang Diubah

### `app.py`

Perubahan utama:
- Menambahkan konfigurasi X100:
  - `SOUNDSBELL_X100_ENABLED`
  - `SOUNDSBELL_X100_HOST`
  - `SOUNDSBELL_X100_PORT`
  - `SOUNDSBELL_X100_TIMEOUT`
  - `SOUNDSBELL_X100_SYNC_INTERVAL`
  - `SOUNDSBELL_PLAY_DELAY`
- Menambahkan `SETTINGS_FILE`.
- Scheduler memakai `get_reference_time()` dari X100 offset.
- Scheduler interval diubah dari 30 detik menjadi 1 detik.
- Announcement diputar via `play_audio_delayed(...)`.
- Delay dibaca dinamis dari `settings.json`.
- Menambahkan endpoint:
  - `GET /api/settings`
  - `PUT /api/settings`
- Endpoint `/api/status` sekarang mengirim:
  - waktu acuan
  - status clock X100
  - delay aktif

### `templates/index.html`

Perubahan dashboard:
- Menambahkan panel `Status Sinkron Jam`.
- Menampilkan:
  - `Status X100`: Connected/Disconnected
  - `Jam X100 Live`
  - `Jam X100 Last Sync`
  - `Jam Laptop`
  - `Offset`
  - `Last Sync`
- Menambahkan input:
  - `Delay Announcement Setelah Bell X100 (detik)`
- Tombol `Simpan` mengirim `PUT /api/settings`.

### `requirements.txt`

Menambahkan:
```text
pyzk==0.9
```

### `README.md`

Menambahkan catatan dependency `pyzk` dan dokumentasi singkat sinkron jam X100.

## Cara Deploy Ke Notebook Windows

1. Copy folder proyek ke:
```text
C:\soundsbell
```

2. Install dependency:
```cmd
cd C:\soundsbell
pip install -r requirements.txt
```

3. Test X100:
```cmd
python test_x100_time.py
```

Pastikan hasilnya:
```text
Status         : OK
```

4. Jalankan aplikasi normal untuk test:
```cmd
python app.py
```

5. Jalankan background:
```text
double click start_bell_hidden.vbs
```

6. Auto start Windows:
- Tekan `Win + R`
- Ketik `shell:startup`
- Copy `start_bell_hidden.vbs` ke folder Startup.

## DHCP Reservation

Masalah akses dashboard:
- Notebook hanya WiFi.
- IP DHCP bisa berubah.
- Static IP manual di notebook pernah menyebabkan bentrok.

Solusi yang direkomendasikan:
- Jangan set static IP di Windows.
- Gunakan DHCP Reservation di Omada Controller/router.
- Notebook tetap DHCP automatic.
- Omada mengunci IP berdasarkan MAC WiFi notebook.

Contoh:
```text
MAC WiFi Notebook -> 10.10.21.50
```

Langkah umum Omada:
1. Login Omada Controller.
2. Masuk site yang dipakai.
3. Buka `Clients`.
4. Pilih notebook SoundsBell.
5. Cari opsi `Fixed IP`, `Use Fixed IP Address`, atau `DHCP Reservation`.
6. Isi IP yang diinginkan.
7. Save/apply.
8. Reconnect WiFi atau restart notebook.
9. Cek `ipconfig`.
10. Akses dashboard:
```text
http://10.10.21.50:5000
```

Jika Omada hanya mengelola AP dan bukan DHCP server, reservation harus dibuat di router/DHCP server yang sebenarnya.

## Validasi Yang Sudah Dilakukan

Validasi Python:
```text
python3 -m py_compile app.py clock_sync.py test_x100_time.py
```

Validasi JSON:
```text
python3 -m json.tool jadwal.json
python3 -m json.tool settings.json
```

Test read-only X100:
```text
Status         : OK
```

## Catatan Untuk Pekerjaan Berikutnya

Jika perlu troubleshooting:
- Cek dashboard bagian `Status Sinkron Jam`.
- Jika `Disconnected`, jalankan `python test_x100_time.py`.
- Jika error `Library pyzk belum terinstall`, jalankan:
```cmd
python -m pip install pyzk==0.9
```
- Jika dashboard tidak bisa diakses, cek IP notebook dengan:
```cmd
ipconfig
```
- Jika app berjalan background dan perlu dihentikan:
```text
double click stop_bell.bat
```

