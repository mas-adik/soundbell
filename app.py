# -*- coding: utf-8 -*-
"""
SoundsBell - Automated Network Bell System
Compatible with Python 3.8.10 (32-bit) on Windows 7
"""

import os
import json
import uuid
import threading
import ipaddress
import time
import hashlib
import hmac
import secrets
import shutil
import queue
from functools import wraps
from datetime import datetime, timedelta

from flask import (
    Flask, render_template, request, jsonify, session
)
from werkzeug.utils import secure_filename
from apscheduler.schedulers.background import BackgroundScheduler
try:
    import pygame
except ImportError:
    pygame = None

from clock_sync import X100ClockSync

# ============================================================
# Configuration
# ============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JADWAL_FILE = os.path.join(BASE_DIR, 'jadwal.json')
SETTINGS_FILE = os.path.join(BASE_DIR, 'settings.json')
AUDIO_DIR = os.path.join(BASE_DIR, 'static', 'audio')
ALLOWED_EXTENSIONS = {'.mp3'}
X100_ENABLED = os.environ.get('SOUNDSBELL_X100_ENABLED', '1') == '1'
X100_HOST = os.environ.get('SOUNDSBELL_X100_HOST', '10.10.21.109')
X100_PORT = int(os.environ.get('SOUNDSBELL_X100_PORT', '4370'))
X100_TIMEOUT_SECONDS = int(os.environ.get('SOUNDSBELL_X100_TIMEOUT', '3'))
X100_SYNC_INTERVAL_SECONDS = int(os.environ.get('SOUNDSBELL_X100_SYNC_INTERVAL', '60'))
X100_STALE_AFTER_SECONDS = int(os.environ.get('SOUNDSBELL_X100_STALE_AFTER', '180'))
DEFAULT_ANNOUNCEMENT_DELAY_SECONDS = int(os.environ.get('SOUNDSBELL_PLAY_DELAY', '3'))
ANNOUNCEMENT_LOG_FILE = os.path.join(BASE_DIR, 'announcement_history.json')

# ============================================================
# Flask App
# ============================================================
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # Max upload 16MB

# Thread lock for JSON file operations
_lock = threading.Lock()

# Data recovery notices exposed in system status.
_data_recovery_events = []

# Track last played time per schedule to avoid double-trigger
_last_played = {}  # type: dict

# Initialized from persistent settings after helper definitions.
clock_sync = None

# Audio is initialized through a resilient worker after helper definitions.

# ============================================================
# Day Mapping (Indonesian)
# ============================================================
HARI_MAP = {
    0: 'Senin',
    1: 'Selasa',
    2: 'Rabu',
    3: 'Kamis',
    4: 'Jumat',
    5: 'Sabtu',
    6: 'Minggu'
}


# ============================================================
# Helper Functions
# ============================================================
def load_jadwal():
    """Load schedule, falling back to the last valid backup."""
    with _lock:
        data = _read_json_with_backup(JADWAL_FILE, [])
    return data if isinstance(data, list) else []


def save_jadwal(data):
    """Save schedule to JSON file (thread-safe)."""
    with _lock:
        _atomic_json_write(JADWAL_FILE, data)


def _read_json_with_backup(path, default):
    """Read primary JSON, then its .bak copy when primary is damaged."""
    for candidate in (path, path + ".bak"):
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                data = json.load(f)
            if candidate.endswith(".bak"):
                event = {
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "file": os.path.basename(path),
                    "message": "Memakai backup karena file utama rusak"
                }
                try:
                    _atomic_json_write(path, data)
                except IOError:
                    pass
                if not _data_recovery_events or _data_recovery_events[0].get("file") != event["file"]:
                    _data_recovery_events.insert(0, event)
                del _data_recovery_events[20:]
                print("[RECOVERY] {}".format(event["message"] + ": " + event["file"]))
            return data
        except (IOError, ValueError):
            continue
    return default


def _atomic_json_write(path, data):
    """Atomically write JSON and preserve the last valid version as .bak."""
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as current:
                json.load(current)
            shutil.copy2(path, path + ".bak")
        except (IOError, ValueError):
            pass
    os.replace(temp_path, path)


def load_settings():
    """Load local app settings and merge nested X100 defaults."""
    defaults = {
        "play_delay_seconds": DEFAULT_ANNOUNCEMENT_DELAY_SECONDS,
        "x100": {
            "enabled": X100_ENABLED,
            "host": X100_HOST,
            "port": X100_PORT,
            "timeout_seconds": X100_TIMEOUT_SECONDS,
            "sync_interval_seconds": X100_SYNC_INTERVAL_SECONDS,
            "stale_after_seconds": X100_STALE_AFTER_SECONDS
        }
    }
    with _lock:
        data = _read_json_with_backup(SETTINGS_FILE, defaults)
    if not isinstance(data, dict):
        return defaults
    x100_data = data.get("x100", {})
    defaults.update(data)
    defaults["x100"] = dict({
        "enabled": X100_ENABLED,
        "host": X100_HOST,
        "port": X100_PORT,
        "timeout_seconds": X100_TIMEOUT_SECONDS,
        "sync_interval_seconds": X100_SYNC_INTERVAL_SECONDS,
        "stale_after_seconds": X100_STALE_AFTER_SECONDS
    })
    if isinstance(x100_data, dict):
        defaults["x100"].update(x100_data)
    return defaults


def save_settings(data):
    """Save local app settings atomically."""
    with _lock:
        _atomic_json_write(SETTINGS_FILE, data)


def _pin_hash(pin, salt):
    """Derive a non-reversible PIN hash using the standard library."""
    value = hashlib.pbkdf2_hmac(
        "sha256", str(pin).encode("utf-8"), bytes.fromhex(salt), 120000
    )
    return value.hex()


def ensure_security_settings():
    """Create first-run session secret and admin PIN hash."""
    settings = load_settings()
    security = settings.get("security", {})
    changed = False
    if not isinstance(security, dict):
        security = {}
    if not security.get("session_secret"):
        security["session_secret"] = secrets.token_hex(32)
        changed = True
    if not security.get("pin_salt") or not security.get("pin_hash"):
        salt = secrets.token_hex(16)
        initial_pin = os.environ.get("SOUNDSBELL_ADMIN_PIN", "1234")
        security["pin_salt"] = salt
        security["pin_hash"] = _pin_hash(initial_pin, salt)
        changed = True
    settings["security"] = security
    if changed:
        save_settings(settings)
    return security


def verify_admin_pin(pin):
    security = load_settings().get("security", {})
    if not isinstance(pin, str) or not security.get("pin_salt"):
        return False
    candidate = _pin_hash(pin, security["pin_salt"])
    return hmac.compare_digest(candidate, security.get("pin_hash", ""))


def admin_required(function):
    """Require a valid signed admin session."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return jsonify({"error": "Login admin diperlukan"}), 401
        return function(*args, **kwargs)
    return wrapped


def get_x100_settings(settings=None):
    """Return normalized persisted X100 settings."""
    if settings is None:
        settings = load_settings()
    data = settings.get("x100", {})
    return {
        "enabled": bool(data.get("enabled", True)),
        "host": str(data.get("host", X100_HOST)).strip(),
        "port": int(data.get("port", X100_PORT)),
        "timeout_seconds": int(data.get("timeout_seconds", X100_TIMEOUT_SECONDS)),
        "sync_interval_seconds": int(data.get("sync_interval_seconds", X100_SYNC_INTERVAL_SECONDS)),
        "stale_after_seconds": int(data.get("stale_after_seconds", X100_STALE_AFTER_SECONDS))
    }


def apply_x100_settings(settings=None):
    """Apply saved X100 settings without restarting SoundsBell."""
    config = get_x100_settings(settings)
    clock_sync.update_config(
        config["host"], port=config["port"], enabled=config["enabled"],
        timeout=config["timeout_seconds"],
        sync_interval=config["sync_interval_seconds"],
        stale_after=config["stale_after_seconds"]
    )
    return config


_audio_lock = threading.Lock()
_audio_queue = queue.Queue()
_audio_state = {
    "ready": False, "error": "Belum diinisialisasi", "current_file": None,
    "queue_size": 0, "last_started": None, "worker_started": False
}


def record_announcement(source, filename, success, detail=""):
    """Keep the newest 200 playback attempts."""
    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": source,
        "file_audio": filename,
        "success": bool(success),
        "detail": detail
    }
    with _lock:
        history = _read_json_with_backup(ANNOUNCEMENT_LOG_FILE, [])
        if not isinstance(history, list):
            history = []
        history.insert(0, entry)
        _atomic_json_write(ANNOUNCEMENT_LOG_FILE, history[:200])
    return entry


# Initialize persistent security before the clock and routes.
_security = ensure_security_settings()
app.secret_key = _security["session_secret"]
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(
    minutes=int(os.environ.get("SOUNDSBELL_ADMIN_SESSION_MINUTES", "15"))
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Read-only clock sync initialized from persistent settings.
_initial_x100 = get_x100_settings()
clock_sync = X100ClockSync(
    _initial_x100["host"],
    port=_initial_x100["port"],
    enabled=_initial_x100["enabled"],
    timeout=_initial_x100["timeout_seconds"],
    sync_interval=_initial_x100["sync_interval_seconds"],
    stale_after=_initial_x100["stale_after_seconds"]
)


def get_play_delay_seconds():
    """Return configured delay before scheduled announcement playback."""
    settings = load_settings()
    try:
        value = int(settings.get('play_delay_seconds', DEFAULT_ANNOUNCEMENT_DELAY_SECONDS))
    except (TypeError, ValueError):
        value = DEFAULT_ANNOUNCEMENT_DELAY_SECONDS
    return max(0, min(value, 300))


def get_audio_files():
    """List available MP3 files in audio directory."""
    if not os.path.exists(AUDIO_DIR):
        return []
    files = [f for f in os.listdir(AUDIO_DIR) if f.lower().endswith('.mp3')]
    files.sort()
    return files


def initialize_audio_engine():
    """Initialize or retry pygame mixer without stopping the web app."""
    with _audio_lock:
        if pygame is None:
            _audio_state["ready"] = False
            _audio_state["error"] = "Library pygame belum terinstall"
            return False
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
            pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=4096)
            _audio_state["ready"] = True
            _audio_state["error"] = ""
            return True
        except Exception as exc:
            _audio_state["ready"] = False
            _audio_state["error"] = str(exc)
            print("[AUDIO] Inisialisasi gagal: {}".format(exc))
            return False


def get_audio_status():
    with _audio_lock:
        status = dict(_audio_state)
        status["queue_size"] = _audio_queue.qsize()
        if pygame is not None and _audio_state["ready"]:
            try:
                status["is_playing"] = bool(pygame.mixer.music.get_busy())
            except Exception:
                status["is_playing"] = False
        else:
            status["is_playing"] = False
    return status


def _audio_worker():
    while True:
        item = _audio_queue.get()
        filename = item["filename"]
        source = item["source"]
        filepath = os.path.join(AUDIO_DIR, filename)
        try:
            with _audio_lock:
                _audio_state["current_file"] = filename
                _audio_state["queue_size"] = _audio_queue.qsize()
                if not _audio_state["ready"]:
                    raise RuntimeError(_audio_state["error"] or "Audio belum siap")
                pygame.mixer.music.load(filepath)
                pygame.mixer.music.play()
                _audio_state["last_started"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print("[PLAY] Memutar: {}".format(filename))
            record_announcement(source, filename, True)
            while True:
                with _audio_lock:
                    busy = bool(pygame.mixer.music.get_busy()) if _audio_state["ready"] else False
                if not busy:
                    break
                time.sleep(0.2)
        except Exception as exc:
            detail = "Gagal memutar: {}".format(exc)
            print("[ERROR] {}: {}".format(filename, exc))
            record_announcement(source, filename, False, detail)
        finally:
            with _audio_lock:
                _audio_state["current_file"] = None
                _audio_state["queue_size"] = _audio_queue.qsize()
            _audio_queue.task_done()


def start_audio_worker():
    if _audio_state["worker_started"]:
        return
    worker = threading.Thread(target=_audio_worker, name="soundsbell-audio")
    worker.daemon = True
    worker.start()
    _audio_state["worker_started"] = True


def play_audio(filename, source="manual"):
    """Validate and enqueue audio so announcements never cut each other off."""
    if not filename:
        record_announcement(source, "", False, "Nama file audio kosong")
        return False
    safe_filename = os.path.basename(filename)
    filepath = os.path.join(AUDIO_DIR, safe_filename)
    if safe_filename != filename or not os.path.exists(filepath):
        record_announcement(source, filename, False, "File audio tidak ditemukan")
        return False
    if not get_audio_status()["ready"]:
        record_announcement(source, safe_filename, False, _audio_state["error"])
        return False
    _audio_queue.put({"filename": safe_filename, "source": source})
    with _audio_lock:
        _audio_state["queue_size"] = _audio_queue.qsize()
    print("[QUEUE] Audio masuk antrean: {}".format(safe_filename))
    return True


def stop_audio():
    """Stop current playback and clear pending announcements."""
    cleared = 0
    while True:
        try:
            _audio_queue.get_nowait()
            _audio_queue.task_done()
            cleared += 1
        except queue.Empty:
            break
    with _audio_lock:
        try:
            if pygame is not None and _audio_state["ready"]:
                pygame.mixer.music.stop()
        except Exception as exc:
            _audio_state["error"] = str(exc)
            return False
        finally:
            _audio_state["queue_size"] = 0
    print("[AUDIO] Stop; {} antrean dibersihkan".format(cleared))
    return True


initialize_audio_engine()
start_audio_worker()


def get_reference_time():
    """Return X100-adjusted time when available, otherwise local time."""
    return clock_sync.get_reference_time()


def play_audio_delayed(filename, delay_seconds, source="schedule"):
    """Play audio after a short delay without blocking the scheduler."""
    if delay_seconds <= 0:
        play_audio(filename, source=source)
        return

    timer = threading.Timer(
        delay_seconds, play_audio, args=[filename], kwargs={"source": source}
    )
    timer.daemon = True
    timer.start()


# ============================================================
# Scheduler Job
# ============================================================
def cek_jadwal():
    """Check current time against all schedules and play audio if matched."""
    now = get_reference_time()
    waktu_sekarang = now.strftime('%H:%M')
    hari_sekarang = HARI_MAP.get(now.weekday(), '')

    jadwal_list = load_jadwal()
    for item in jadwal_list:
        if not item.get('aktif', False):
            continue

        jadwal_id = item.get('id', '')
        waktu_jadwal = item.get('waktu', '')
        hari_jadwal = item.get('hari', [])

        if waktu_jadwal == waktu_sekarang and hari_sekarang in hari_jadwal:
            # Prevent double-play within the same minute
            last = _last_played.get(jadwal_id)
            if last is not None:
                delta = time.monotonic() - last
                if delta < 65:
                    continue

            _last_played[jadwal_id] = time.monotonic()
            keterangan = item.get('keterangan', '')
            file_audio = item.get('file_audio', '')
            print("[SCHEDULER] Jadwal cocok: {} - {}".format(
                keterangan, waktu_sekarang
            ))
            play_audio_delayed(
                file_audio, get_play_delay_seconds(),
                source='schedule:' + clock_sync.status().get('mode', 'LOCAL')
            )


def sync_x100_clock():
    """Refresh X100 clock offset if the configured interval has elapsed."""
    if clock_sync.sync_if_due():
        status = clock_sync.status()
        print("[X100] Sync OK. Offset: {} detik".format(
            status.get('offset_seconds')
        ))


# Initialize scheduler
scheduler = BackgroundScheduler(daemon=True)
scheduler.add_job(
    cek_jadwal,
    'interval',
    seconds=1,
    id='cek_jadwal',
    max_instances=1
)

scheduler.add_job(
    sync_x100_clock,
    'interval',
    seconds=10,
    id='sync_x100_clock',
    max_instances=1
)


def validate_x100_payload(data, current=None):
    """Validate and normalize editable X100 connection settings."""
    if not isinstance(data, dict):
        raise ValueError("Data tidak valid")
    result = dict(current or get_x100_settings())
    if "enabled" in data:
        if not isinstance(data["enabled"], bool):
            raise ValueError("Enabled harus true atau false")
        result["enabled"] = data["enabled"]
    if "host" in data:
        host = str(data["host"]).strip()
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            raise ValueError("IP X100 tidak valid")
        if address.version != 4:
            raise ValueError("IP X100 harus IPv4")
        result["host"] = host

    numeric_fields = {
        "port": (1, 65535, "Port"),
        "timeout_seconds": (1, 30, "Timeout"),
        "sync_interval_seconds": (10, 3600, "Interval sync"),
        "stale_after_seconds": (10, 86400, "Batas fallback")
    }
    for field, limits in numeric_fields.items():
        if field not in data:
            continue
        try:
            value = int(data[field])
        except (TypeError, ValueError):
            raise ValueError("{} harus berupa angka".format(limits[2]))
        if value < limits[0] or value > limits[1]:
            raise ValueError("{} harus {} sampai {}".format(
                limits[2], limits[0], limits[1]
            ))
        result[field] = value
    return result


# ============================================================
# Flask Routes - Pages
# ============================================================
@app.route('/')
def index():
    """Render main dashboard."""
    return render_template('index.html')


# ============================================================
# Flask Routes - API
# ============================================================
@app.route('/api/status', methods=['GET'])
def api_status():
    """Get server status and current time."""
    now = get_reference_time()
    return jsonify({
        'status': 'running',
        'waktu': now.strftime('%H:%M:%S'),
        'tanggal': now.strftime('%d-%m-%Y'),
        'hari': HARI_MAP.get(now.weekday(), ''),
        'is_playing': get_audio_status()['is_playing'],
        'audio': get_audio_status(),
        'data_recovery': _data_recovery_events[:5],
        'clock': clock_sync.status(),
        'play_delay_seconds': get_play_delay_seconds()
    })


@app.route('/api/settings', methods=['GET'])
@admin_required
def api_get_settings():
    """Get local app settings."""
    settings = load_settings()
    settings['play_delay_seconds'] = get_play_delay_seconds()
    settings.pop('security', None)
    return jsonify(settings)


@app.route('/api/settings', methods=['PUT'])
@admin_required
def api_update_settings():
    """Update local app settings."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Data tidak valid'}), 400

    settings = load_settings()
    if 'play_delay_seconds' in data:
        try:
            value = int(data.get('play_delay_seconds'))
        except (TypeError, ValueError):
            return jsonify({'error': 'Delay harus berupa angka'}), 400
        if value < 0 or value > 300:
            return jsonify({'error': 'Delay harus 0 sampai 300 detik'}), 400
        settings['play_delay_seconds'] = value

    save_settings(settings)
    settings.pop('security', None)
    return jsonify(settings)


@app.route('/api/jadwal', methods=['GET'])
def api_get_jadwal():
    """Get all schedules."""
    return jsonify(load_jadwal())


@app.route('/api/jadwal', methods=['POST'])
@admin_required
def api_add_jadwal():
    """Add a new schedule entry."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Data tidak valid'}), 400

    jadwal_list = load_jadwal()
    new_item = {
        'id': str(uuid.uuid4())[:8],
        'waktu': data.get('waktu', '07:00'),
        'hari': data.get('hari', []),
        'file_audio': data.get('file_audio', ''),
        'keterangan': data.get('keterangan', ''),
        'aktif': data.get('aktif', True)
    }
    jadwal_list.append(new_item)
    save_jadwal(jadwal_list)
    return jsonify(new_item), 201


@app.route('/api/jadwal/<jadwal_id>', methods=['PUT'])
@admin_required
def api_update_jadwal(jadwal_id):
    """Update an existing schedule entry."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Data tidak valid'}), 400

    jadwal_list = load_jadwal()
    for item in jadwal_list:
        if item['id'] == jadwal_id:
            item['waktu'] = data.get('waktu', item['waktu'])
            item['hari'] = data.get('hari', item['hari'])
            item['file_audio'] = data.get('file_audio', item['file_audio'])
            item['keterangan'] = data.get('keterangan', item['keterangan'])
            item['aktif'] = data.get('aktif', item['aktif'])
            save_jadwal(jadwal_list)
            return jsonify(item)

    return jsonify({'error': 'Jadwal tidak ditemukan'}), 404


@app.route('/api/jadwal/<jadwal_id>', methods=['DELETE'])
@admin_required
def api_delete_jadwal(jadwal_id):
    """Delete a schedule entry."""
    jadwal_list = load_jadwal()
    new_list = [item for item in jadwal_list if item['id'] != jadwal_id]

    if len(new_list) == len(jadwal_list):
        return jsonify({'error': 'Jadwal tidak ditemukan'}), 404

    save_jadwal(new_list)
    return jsonify({'message': 'Jadwal berhasil dihapus'})


@app.route('/api/jadwal/<jadwal_id>/toggle', methods=['POST'])
@admin_required
def api_toggle_jadwal(jadwal_id):
    """Toggle active/inactive status of a schedule."""
    jadwal_list = load_jadwal()
    for item in jadwal_list:
        if item['id'] == jadwal_id:
            item['aktif'] = not item.get('aktif', True)
            save_jadwal(jadwal_list)
            return jsonify(item)

    return jsonify({'error': 'Jadwal tidak ditemukan'}), 404


@app.route('/api/bunyi', methods=['POST'])
def api_bunyi_sekarang():
    """Manual trigger - play audio immediately."""
    data = request.get_json()
    filename = None
    if data:
        filename = data.get('file_audio')

    # If no file specified, use first available
    if not filename:
        audio_files = get_audio_files()
        if not audio_files:
            return jsonify({
                'error': 'Tidak ada file audio di folder static/audio/'
            }), 404
        filename = audio_files[0]

    success = play_audio(filename, source='manual')
    if success:
        return jsonify({'message': 'Masuk antrean: {}'.format(filename),
                        'audio': get_audio_status()})
    return jsonify({'error': 'Gagal memutar: {}'.format(filename)}), 500


@app.route('/api/stop', methods=['POST'])
def api_stop():
    """Stop currently playing audio."""
    success = stop_audio()
    return jsonify({'message': 'Audio dihentikan', 'success': success,
                    'audio': get_audio_status()})


@app.route('/api/audio-files', methods=['GET'])
def api_audio_files():
    """List available MP3 files."""
    return jsonify(get_audio_files())


@app.route('/api/upload', methods=['POST'])
@admin_required
def api_upload():
    """Upload a new MP3 file."""
    if 'file' not in request.files:
        return jsonify({'error': 'Tidak ada file yang dipilih'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Nama file kosong'}), 400

    # Check extension
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return jsonify({'error': 'Hanya file .mp3 yang diterima'}), 400

    filename = secure_filename(file.filename)
    if not filename:
        return jsonify({'error': 'Nama file tidak valid'}), 400

    filepath = os.path.join(AUDIO_DIR, filename)
    file.save(filepath)
    return jsonify({
        'message': 'Upload berhasil: {}'.format(filename),
        'filename': filename
    }), 201


@app.route("/api/x100/config", methods=["GET"])
@admin_required
def api_x100_config():
    """Return editable X100 connection settings."""
    return jsonify(get_x100_settings())


@app.route("/api/x100/config", methods=["PUT"])
@admin_required
def api_update_x100_config():
    """Persist X100 settings, apply them, then reconnect immediately."""
    try:
        config = validate_x100_payload(request.get_json(), get_x100_settings())
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    settings = load_settings()
    settings["x100"] = config
    save_settings(settings)
    apply_x100_settings(settings)
    connected = clock_sync.sync_once() if config["enabled"] else False
    return jsonify({"message": "Konfigurasi X100 disimpan",
                    "connected": connected, "config": config,
                    "clock": clock_sync.status()})


@app.route("/api/x100/test", methods=["POST"])
@admin_required
def api_test_x100_connection():
    """Test candidate settings without replacing the active connection."""
    try:
        config = validate_x100_payload(request.get_json() or {}, get_x100_settings())
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    probe = X100ClockSync(
        config["host"], port=config["port"], enabled=True,
        timeout=config["timeout_seconds"],
        sync_interval=config["sync_interval_seconds"],
        stale_after=config["stale_after_seconds"]
    )
    connected = probe.sync_once()
    return jsonify({"connected": connected, "clock": probe.status()})


@app.route("/api/x100/sync", methods=["POST"])
@admin_required
def api_sync_x100_now():
    """Force an immediate sync using the active settings."""
    connected = clock_sync.sync_once()
    return jsonify({"connected": connected, "clock": clock_sync.status()})


@app.route("/api/announcement-history", methods=["GET"])
@admin_required
def api_announcement_history():
    """Return recent playback attempts."""
    try:
        limit = max(1, min(int(request.args.get("limit", 50)), 200))
    except (TypeError, ValueError):
        limit = 50
    with _lock:
        history = _read_json_with_backup(ANNOUNCEMENT_LOG_FILE, [])
    return jsonify(history[:limit] if isinstance(history, list) else [])


@app.route("/api/audio/status", methods=["GET"])
def api_audio_status():
    return jsonify(get_audio_status())


@app.route("/api/audio/reinitialize", methods=["POST"])
@admin_required
def api_audio_reinitialize():
    ready = initialize_audio_engine()
    return jsonify({"ready": ready, "audio": get_audio_status()})


@app.route("/api/auth/status", methods=["GET"])
def api_auth_status():
    return jsonify({"admin": bool(session.get("admin"))})


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    data = request.get_json() or {}
    pin = data.get("pin", "")
    if not verify_admin_pin(pin):
        return jsonify({"error": "PIN admin salah"}), 401
    session.clear()
    session["admin"] = True
    session.permanent = True
    return jsonify({"message": "Login admin berhasil", "admin": True})


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    session.clear()
    return jsonify({"message": "Logout berhasil", "admin": False})


@app.route("/api/auth/pin", methods=["PUT"])
@admin_required
def api_change_admin_pin():
    data = request.get_json() or {}
    new_pin = str(data.get("new_pin", ""))
    if not new_pin.isdigit() or len(new_pin) < 4 or len(new_pin) > 12:
        return jsonify({"error": "PIN baru harus 4 sampai 12 digit"}), 400
    settings = load_settings()
    security = settings.get("security", {})
    salt = secrets.token_hex(16)
    security["pin_salt"] = salt
    security["pin_hash"] = _pin_hash(new_pin, salt)
    settings["security"] = security
    save_settings(settings)
    return jsonify({"message": "PIN admin berhasil diubah"})


# ============================================================
# Main Entry Point
# ============================================================
if __name__ == '__main__':
    # Create audio directory if not exists
    os.makedirs(AUDIO_DIR, exist_ok=True)

    # Create default jadwal.json if not exists
    if not os.path.exists(JADWAL_FILE):
        save_jadwal([])

    print("=" * 50)
    print("  SoundsBell - Automated Network Bell System")
    print("=" * 50)
    print("  Dashboard : http://0.0.0.0:5000")
    print("  Audio Dir : {}".format(AUDIO_DIR))
    print("  Clock Src : X100 {}:{} ({})".format(
        X100_HOST,
        X100_PORT,
        'enabled' if X100_ENABLED else 'disabled'
    ))
    print("  Delay     : {} detik".format(get_play_delay_seconds()))
    print("=" * 50)

    # Start scheduler
    clock_sync.sync_once()
    scheduler.start()
    print("[OK] Scheduler berjalan (cek setiap 1 detik).")

    # Start Flask server
    try:
        app.run(
            host='0.0.0.0',
            port=5000,
            debug=False,
            use_reloader=False
        )
    except KeyboardInterrupt:
        pass
    finally:
        scheduler.shutdown()
        if pygame is not None and pygame.mixer.get_init():
            pygame.mixer.quit()
        print("[SHUTDOWN] Aplikasi dihentikan.")
