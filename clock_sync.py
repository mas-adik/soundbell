# -*- coding: utf-8 -*-
"""
Read-only clock synchronization for ZK-compatible attendance devices.

This module never writes to the device. It only connects, reads the device
time, calculates an offset from the local computer clock, then disconnects.
"""

import threading
from datetime import datetime, timedelta


class X100ClockSync(object):
    """Maintain a local clock offset based on the fingerprint device time."""

    def __init__(self, host, port=4370, enabled=True, timeout=3, sync_interval=60,
                 stale_after=21600):
        self.host = host
        self.port = int(port)
        self.enabled = bool(enabled)
        self.timeout = int(timeout)
        self.sync_interval = int(sync_interval)
        self.stale_after = int(stale_after)

        self._lock = threading.Lock()
        self._offset = None
        self._last_sync = None
        self._last_error = ''
        self._last_device_time = None
        self._last_local_time = None
        self._last_attempt = None
        self._syncing = False

    def get_reference_time(self):
        """Return device-adjusted time only while the sync is trustworthy."""
        now = datetime.now()
        with self._lock:
            offset = self._offset
            last_sync = self._last_sync
            last_error = self._last_error
        fresh = (
            last_sync is not None and
            (now - last_sync).total_seconds() <= self.stale_after
        )
        if offset is None or not fresh or last_error:
            return now
        return now + offset

    def update_config(self, host, port=4370, enabled=True, timeout=3,
                      sync_interval=60, stale_after=180):
        """Apply connection settings at runtime and discard the old offset."""
        with self._lock:
            self.host = host
            self.port = int(port)
            self.enabled = bool(enabled)
            self.timeout = int(timeout)
            self.sync_interval = int(sync_interval)
            self.stale_after = int(stale_after)
            self._offset = None
            self._last_sync = None
            self._last_error = ""
            self._last_device_time = None
            self._last_local_time = None
            self._last_attempt = None

    def sync_once(self):
        """Read the device time once and update the local offset."""
        if not self.enabled:
            self._set_error('X100 sync disabled')
            return False

        with self._lock:
            if self._syncing:
                return False
            self._syncing = True

        conn = None
        with self._lock:
            host = self.host
            port = self.port
            timeout = self.timeout
            self._last_attempt = datetime.now()
        try:
            try:
                from zk import ZK
            except ImportError:
                self._set_error('Library pyzk belum terinstall')
                return False

            zk = ZK(
                host,
                port=port,
                timeout=timeout,
                password=0,
                force_udp=False,
                ommit_ping=True
            )
            conn = zk.connect()
            device_time = conn.get_time()
            local_time = datetime.now()

            with self._lock:
                self._offset = device_time - local_time
                self._last_sync = local_time
                self._last_device_time = device_time
                self._last_local_time = local_time
                self._last_error = ''
            return True
        except Exception as exc:
            self._set_error(str(exc))
            return False
        finally:
            if conn is not None:
                try:
                    conn.disconnect()
                except Exception:
                    pass
            with self._lock:
                self._syncing = False

    def sync_if_due(self):
        """Sync only when no recent sync exists."""
        if not self.enabled:
            return False

        with self._lock:
            last_sync = self._last_sync

        if last_sync is not None:
            age = (datetime.now() - last_sync).total_seconds()
            if age < self.sync_interval:
                return False

        return self.sync_once()

    def status(self):
        """Return JSON-serializable clock sync status."""
        local_now = datetime.now()
        reference_now = self.get_reference_time()
        with self._lock:
            offset = self._offset
            last_sync = self._last_sync
            last_error = self._last_error
            last_device_time = self._last_device_time
            last_local_time = self._last_local_time
            last_attempt = self._last_attempt

        age = None
        fresh = False
        if last_sync is not None:
            age = int((local_now - last_sync).total_seconds())
            fresh = age <= self.stale_after

        return {
            'enabled': self.enabled,
            'host': self.host,
            'port': self.port,
            'connected': bool(last_sync is not None and fresh and not last_error),
            'fresh': bool(fresh),
            'last_error': last_error,
            'last_sync': self._fmt(last_sync),
            'last_attempt': self._fmt(last_attempt),
            'last_sync_age_seconds': age,
            'offset_seconds': self._seconds(offset),
            'device_time': self._fmt(last_device_time),
            'local_time_at_sync': self._fmt(last_local_time),
            'local_time': self._fmt(local_now),
            'reference_time': self._fmt(reference_now),
            'mode': 'X100' if offset is not None and fresh and not last_error else 'LOCAL'
        }

    def _set_error(self, message):
        with self._lock:
            self._last_error = message

    @staticmethod
    def _fmt(value):
        if value is None:
            return None
        return value.strftime('%Y-%m-%d %H:%M:%S')

    @staticmethod
    def _seconds(value):
        if isinstance(value, timedelta):
            return round(value.total_seconds(), 3)
        return None
