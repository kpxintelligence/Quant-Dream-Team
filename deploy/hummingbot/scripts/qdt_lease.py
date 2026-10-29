"""Read a short-lived heartbeat; allow at most two seconds of VM clock skew."""
import json
import time
from pathlib import Path


class LeaseReader:
    def __init__(self, root=Path('/qdt-state')):
        self.root = root
        self.last = None

    def status(self, now=None):
        cached = False
        try:
            lease = json.loads((self.root / 'lease.json').read_text())
            float(lease['updated_at'])
            if not isinstance(lease['allow'], bool):
                raise ValueError('invalid permission')
            self.last = lease
        except (OSError, ValueError, KeyError, TypeError):
            # Docker Desktop bind mounts can briefly miss an atomic rename.
            # Reuse only the remainder of a previously read lease, never extend it.
            cached = True
        if self.last is None:
            return False, 'lease unavailable or invalid'
        age = (time.time() if now is None else now) - float(self.last['updated_at'])
        valid = -2 <= age < 45 and self.last['allow'] is True
        valid = valid and not (self.root / 'HALT_ALL_TRADING.lock').exists()
        return valid, f"lease age={age:.2f}s; cached={cached}; reason={self.last.get('reason', 'unspecified')}"


def lease_status(root=Path('/qdt-state'), now=None):
    return LeaseReader(root).status(now)
