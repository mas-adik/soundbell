# -*- coding: utf-8 -*-
"""
One-shot read-only test for Solution X100/ZK-compatible device time.

Usage:
    python test_x100_time.py

Optional environment variables:
    SOUNDSBELL_X100_HOST=10.10.21.109
    SOUNDSBELL_X100_PORT=4370
    SOUNDSBELL_X100_TIMEOUT=3
"""

import os
from datetime import datetime

from clock_sync import X100ClockSync


def main():
    host = os.environ.get('SOUNDSBELL_X100_HOST', '10.10.21.109')
    port = int(os.environ.get('SOUNDSBELL_X100_PORT', '4370'))
    timeout = int(os.environ.get('SOUNDSBELL_X100_TIMEOUT', '3'))

    sync = X100ClockSync(host, port=port, timeout=timeout, sync_interval=60)
    print("Testing read-only X100 time sync: {}:{}".format(host, port))
    ok = sync.sync_once()
    status = sync.status()

    print("Local time     : {}".format(datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    print("Device time    : {}".format(status.get('device_time') or '-'))
    print("Reference time : {}".format(status.get('reference_time') or '-'))
    print("Offset seconds : {}".format(status.get('offset_seconds')))
    print("Status         : {}".format('OK' if ok else 'FAILED'))
    if status.get('last_error'):
        print("Error          : {}".format(status.get('last_error')))


if __name__ == '__main__':
    main()
