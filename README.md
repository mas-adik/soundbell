# 🔔 SoundsBell — Automated Network Bell System

Sistem bel otomatis yang berjalan di **Windows 7 (32-bit)** dan dikontrol via dashboard web dari HP/laptop dalam jaringan lokal.

## Target Environment
| Komponen | Spesifikasi |
|----------|-------------|
| OS | Windows 7 Ultimate/Professional (32-bit / x86) |
| CPU | Intel Atom N2600 (Dual Core 1.6 GHz) |
| RAM | 2GB DDR3 |
| Audio | 3.5mm Analog → External Amplifier/Speaker |
| Network | WiFi/LAN lokal dengan IP Statis |

## Fitur
- 📅 **Scheduler Otomatis** — Bel berbunyi sesuai jadwal (jam & hari)
- 🌐 **Web Dashboard** — Kelola jadwal dari HP/laptop via browser
- 🔔 **Bunyi Sekarang** — Trigger manual untuk pengumuman darurat
- 📁 **Upload MP3** — Upload file audio langsung dari dashboard
- ⚡ **Ringan** — Dioptimalkan untuk Intel Atom + 2GB RAM

## Struktur File
```
/soundsbell
├── app.py              # Backend (Flask + APScheduler + pygame)
├── jadwal.json         # Database jadwal (JSON)
├── requirements.txt    # Dependencies
├── static/
│   ├── audio/          # File MP3 (bel_masuk.mp3, dsb)
│   └── css/            # (opsional)
└── templates/
    └── index.html      # Dashboard Web
```

## Tech Stack
- **Python 3.8.10** (32-bit) — versi terakhir yang didukung Windows 7
- **Flask 2.2.5** — Web framework ringan
- **APScheduler 3.10.4** — Background scheduler
- **pygame 2.5.2** — Audio engine (sangat ringan untuk Atom)
- **JSON file** — Pengganti SQL database

---

## 📦 Panduan Instalasi

### 1. Install Python 3.8.10 (32-bit)
Download dari: https://www.python.org/downloads/release/python-3810/

> Pilih **Windows x86 executable installer** (BUKAN x86-64).
> Centang **"Add Python to PATH"** saat install.

### 2. Install Dependencies
Buka **Command Prompt** (`cmd`), navigasi ke folder project, lalu jalankan:

```cmd
cd C:\soundsbell
pip install -r requirements.txt
```

Atau install satu per satu:

```cmd
pip install Flask==2.2.5
pip install Werkzeug==2.2.3
pip install APScheduler==3.10.4
pip install pygame==2.5.2
pip install pyzk==0.9
```

### 3. Letakkan File Audio
Salin file MP3 ke folder `static/audio/`:
```
static/audio/bel_masuk.mp3
static/audio/bel_istirahat.mp3
static/audio/bel_pulang.mp3
```

### 4. Jalankan Aplikasi
```cmd
cd C:\soundsbell
python app.py
```
Dashboard akan aktif di: `http://localhost:5000`

Dari perangkat lain (HP/laptop), buka: `http://[IP_PC]:5000`
> Cek IP PC dengan: `ipconfig` di Command Prompt.

---



## Sinkron Jam ke Fingerprint Solution X100

SoundsBell dapat memakai jam fingerprint X100 sebagai acuan scheduler tanpa mengubah jam Windows. Komunikasi bersifat read-only: aplikasi hanya connect, membaca waktu device, lalu disconnect.

Default koneksi:
```
IP   : 10.10.21.109
Port : 4370
```

Test baca jam X100 satu kali:
```cmd
python test_x100_time.py
```

Konfigurasi dapat dioverride lewat environment variable:
```cmd
set SOUNDSBELL_X100_HOST=10.10.21.109
set SOUNDSBELL_X100_PORT=4370
set SOUNDSBELL_PLAY_DELAY=3
python app.py
```

Jika X100 tidak terbaca atau hasil sinkronisasi sudah kedaluwarsa, scheduler benar-benar beralih ke jam laptop dan dashboard menampilkan mode fallback. IP dan port X100 dapat diubah dari panel **Koneksi Fingerprint X100** tanpa restart aplikasi. Gunakan **Tes Koneksi**, lalu **Simpan & Reconnect**. Konfigurasi disimpan di `settings.json`.

---

## Akses Operator dan Admin

Dashboard terbuka dalam mode operator. Operator dapat melihat status dan jadwal serta memakai **Bunyi Sekarang** dan **Stop**, tetapi tidak dapat mengubah jadwal, audio, delay, atau koneksi X100.

Klik **Login Admin** untuk membuka pengaturan. Pada instalasi pertama, PIN default adalah `1234`. Segera ubah melalui panel koneksi X100 setelah login. PIN disimpan sebagai hash, bukan teks biasa. Sesi admin berakhir otomatis setelah 15 menit dan dapat dioverride dengan environment variable:

```cmd
set SOUNDSBELL_ADMIN_PIN=PIN_AWAL_ANDA
set SOUNDSBELL_ADMIN_SESSION_MINUTES=15
python app.py
```

`SOUNDSBELL_ADMIN_PIN` hanya digunakan ketika hash PIN belum pernah dibuat. Setelah itu gunakan fitur **Ganti PIN** pada dashboard.

---

## Ketahanan Data dan Audio

SoundsBell menyimpan perubahan JSON secara atomik dan mempertahankan salinan valid terakhir dengan akhiran `.bak`, misalnya `jadwal.json.bak` dan `settings.json.bak`. Jika file utama rusak akibat listrik padam saat penulisan, aplikasi membaca backup dan memulihkan file utama otomatis.

Pemutaran audio memakai antrean sehingga announcement yang datang berdekatan tidak saling memotong. Halaman **Audio** menampilkan kondisi engine, file aktif, jumlah antrean, waktu playback terakhir, dan riwayat berhasil/gagal. Jika perangkat audio belum siap saat Windows menyala, dashboard dan scheduler tetap hidup; login admin lalu tekan **Coba Aktifkan Ulang Audio** setelah perangkat tersedia. Tombol **Stop** menghentikan audio aktif sekaligus membersihkan antrean.

---

## 🔥 Panduan Firewall Windows 7 (Inbound Rule Port 5000)

Agar dashboard bisa diakses dari HP/laptop lain dalam jaringan, port 5000 harus dibuka di Windows Firewall.

### Langkah-langkah:

1. **Buka Windows Firewall with Advanced Security**
   - Klik **Start** → ketik `wf.msc` → tekan **Enter**

2. **Buat Inbound Rule Baru**
   - Klik **Inbound Rules** di panel kiri
   - Klik **New Rule...** di panel kanan

3. **Konfigurasi Rule:**
   - **Rule Type:** pilih **Port** → klik **Next**
   - **Protocol:** pilih **TCP**
   - **Specific local ports:** ketik **5000** → klik **Next**
   - **Action:** pilih **Allow the connection** → klik **Next**
   - **Profile:** centang **Domain**, **Private**, **Public** → klik **Next**
   - **Name:** ketik **SoundsBell Dashboard** → klik **Finish**

4. **Verifikasi**
   - Dari HP, buka browser → akses `http://[IP_PC]:5000`
   - Contoh: `http://192.168.1.100:5000`

---

## 🚀 Auto-Start saat Windows Boot

Agar SoundsBell berjalan otomatis saat netbook dinyalakan:

1. Buat file `start_bell.bat` di folder project:
   ```bat
   @echo off
   cd /d C:\soundsbell
   python app.py
   ```

2. Tekan `Win + R` → ketik `shell:startup` → Enter

3. Salin (copy) file `start_bell.bat` ke folder Startup yang terbuka

---

## 📱 Cara Penggunaan Dashboard

Dashboard memakai empat menu agar nyaman di HP:

- **Beranda**: status X100/jam fallback dan kontrol bunyi manual.
- **Jadwal**: daftar jadwal; tombol tambah, edit, toggle, dan hapus muncul setelah login admin.
- **Audio**: koleksi MP3; upload tersedia untuk admin.
- **Pengaturan**: login admin, delay announcement, IP/port X100, reconnect, sync manual, dan ganti PIN.

Pada HP navigasi berada tetap di bawah layar. Pada desktop navigasi berubah menjadi sidebar di sisi kiri.

### Shortcut dengan Ikon di HP

Dashboard menyediakan Web App Manifest, favicon, dan Apple Touch Icon. Setelah deploy versi terbaru, hapus shortcut SoundsBell lama dari Home Screen, buka ulang dashboard di browser, kemudian pilih **Add to Home Screen/Tambahkan ke Layar Utama**. Shortcut baru akan memakai ikon lonceng SoundsBell dan terbuka dalam tampilan standalone bila didukung browser.

Jika ikon lama masih tampil, bersihkan cache browser untuk alamat dashboard lalu buat ulang shortcut.


1. Buka browser di HP → akses `http://[IP_PC]:5000`
2. **Tambah Jadwal**: Klik "+ Tambah" → isi waktu, pilih hari, pilih file audio
3. **Edit Jadwal**: Klik ikon ✏️ pada jadwal yang ingin diubah
4. **Hapus Jadwal**: Klik ikon 🗑️ dan konfirmasi
5. **Toggle On/Off**: Klik toggle switch untuk aktifkan/nonaktifkan jadwal
6. **Bunyi Sekarang**: Pilih file audio → klik "🔔 Bunyi Sekarang"
7. **Upload Audio**: Pilih file MP3 → klik "Upload"