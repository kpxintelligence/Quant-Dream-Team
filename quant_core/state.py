"""Private atomic files and a durable, idempotent execution journal.

No broker credentials are read at import time. Resource holds survive a crash;
only a verified terminal execution or reconciliation may release them.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import fcntl
import json
import math
import os
import re
import sqlite3
import tempfile
import uuid


class SafetyError(RuntimeError):
    pass


def state_dir():
    return Path(os.environ.get("QUANT_STATE_DIR", str(Path.home() / ".vibe-trading")))


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def number(value, *, minimum=None):
    result = float(value)
    if not math.isfinite(result) or (minimum is not None and result < minimum):
        raise SafetyError("Invalid or missing numeric data")
    return result


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return {} if default is None else default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
        return data
    except (ValueError, OSError) as exc:
        raise SafetyError(f"Cannot read state: {path.name}") from exc


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, allow_nan=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def file_lock(name, root=None):
    root = Path(root or state_dir()) / "locks"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = root / (sha256(name.encode()).hexdigest() + ".lock")
    with open(path, "a", encoding="utf-8") as file:
        os.chmod(path, 0o600)
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SafetyError(
                "Another operation is using this account or state"
            ) from exc
        try:
            yield
        finally:
            fcntl.flock(file, fcntl.LOCK_UN)


def update_json(path, changes):
    with file_lock(str(Path(path).resolve()), Path(path).parent):
        data = read_json(path)
        data.update(changes)
        atomic_json(path, data)
        return data


def halted(root=None):
    return (Path(root or state_dir()) / "HALT_ALL_TRADING.lock").exists()


class Journal:
    TERMINAL = {
        "completed",
        "dry_run",
        "noop",
        "failed",
        "halted",
        "blocked",
        "partial",
    }

    def __init__(self, root=None):
        self.root = Path(root or state_dir())
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.root / "execution.sqlite"
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
                    status TEXT NOT NULL, result TEXT, created TEXT NOT NULL, updated TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS orders (
                    client_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, venue TEXT NOT NULL,
                    symbol TEXT NOT NULL, side TEXT NOT NULL, amount REAL NOT NULL,
                    status TEXT NOT NULL, data TEXT NOT NULL, updated TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS holds (
                    resource TEXT PRIMARY KEY, job_id TEXT NOT NULL, reason TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS snapshots (
                    mode TEXT NOT NULL, scope TEXT NOT NULL, timestamp TEXT NOT NULL,
                    data TEXT NOT NULL, PRIMARY KEY(mode, scope, timestamp));
                CREATE TABLE IF NOT EXISTS contexts (job_id TEXT PRIMARY KEY, data TEXT NOT NULL);
            """)
        os.chmod(self.path, 0o600)

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def create(self, kind, payload, request_id=None):
        key = request_id or uuid.uuid4().hex
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", key):
            raise SafetyError(
                "request_id must contain 8–80 letters, digits, '_' or '-'"
            )
        encoded = json.dumps(payload, sort_keys=True, allow_nan=False)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT kind,payload FROM jobs WHERE id=?", (key,)
            ).fetchone()
            if row and (row["kind"] != kind or row["payload"] != encoded):
                raise SafetyError("request_id was already used for a different command")
            if not row:
                now = utc_now()
                db.execute(
                    "INSERT INTO jobs VALUES (?,?,?,?,?,?,?)",
                    (key, kind, encoded, "queued", None, now, now),
                )
        return self.get(key)

    def get(self, job_id):
        with self.db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise SafetyError("Unknown job")
        result = dict(row)
        result["payload"] = json.loads(result["payload"])
        result["result"] = json.loads(result["result"]) if result["result"] else None
        return result

    def recent(self, limit=30):
        with self.db() as db:
            rows = db.execute(
                "SELECT id FROM jobs ORDER BY created DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self.get(row["id"]) for row in rows]

    def context(self, job_id, data=None):
        with self.db() as db:
            if data is not None:
                db.execute(
                    "INSERT OR REPLACE INTO contexts VALUES (?,?)",
                    (job_id, json.dumps(data, allow_nan=False)),
                )
            row = db.execute(
                "SELECT data FROM contexts WHERE job_id=?", (job_id,)
            ).fetchone()
        return json.loads(row["data"]) if row else {}

    def finish(self, job_id, status, **result):
        result.update(status=status, job_id=job_id)
        with self.db() as db:
            db.execute(
                "UPDATE jobs SET status=?,result=?,updated=? WHERE id=?",
                (status, json.dumps(result, allow_nan=False), utc_now(), job_id),
            )
            if status in self.TERMINAL:
                db.execute("DELETE FROM holds WHERE job_id=?", (job_id,))
        return result

    def claim(self, job_id, resources):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if job["status"] != "queued":
                raise SafetyError(
                    "This job was already started; inspect or reconcile its recorded orders"
                )
            for resource in resources:
                hold = db.execute(
                    "SELECT job_id FROM holds WHERE resource=?", (resource,)
                ).fetchone()
                if hold:
                    raise SafetyError(
                        f"Account needs reconciliation: job {hold['job_id']}"
                    )
            for resource in resources:
                db.execute(
                    "INSERT INTO holds VALUES (?,?,?)",
                    (resource, job_id, "Execution in progress or interrupted"),
                )
            db.execute(
                "UPDATE jobs SET status='running',updated=? WHERE id=?",
                (utc_now(), job_id),
            )

    def release(self, job_id):
        with self.db() as db:
            db.execute("DELETE FROM holds WHERE job_id=?", (job_id,))

    def order(self, job_id, client_id, venue, symbol, side, amount, status, data):
        # Store the normalized fields only, never raw exchange info or credentials.
        keep = {
            k: data.get(k)
            for k in (
                "id",
                "clientOrderId",
                "status",
                "filled",
                "remaining",
                "average",
                "cost",
                "fee",
                "fees",
                "base_filled",
                "error",
            )
            if k in data
        }
        with self.db() as db:
            db.execute(
                "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(client_id) DO UPDATE SET status=excluded.status,data=excluded.data,updated=excluded.updated",
                (
                    client_id,
                    job_id,
                    venue,
                    symbol,
                    side,
                    amount,
                    status,
                    json.dumps(keep, allow_nan=False),
                    utc_now(),
                ),
            )

    def orders(self, job_id):
        with self.db() as db:
            rows = db.execute(
                "SELECT * FROM orders WHERE job_id=? ORDER BY rowid", (job_id,)
            ).fetchall()
        return [{**dict(row), "data": json.loads(row["data"])} for row in rows]

    def snapshot(self, mode, scope, data):
        stamp = data.get("updated_at", utc_now())
        with self.db() as db:
            db.execute(
                "INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?)",
                (mode, scope, stamp, json.dumps(data, allow_nan=False)),
            )
            db.execute(
                "DELETE FROM snapshots WHERE mode=? AND scope=? AND timestamp NOT IN (SELECT timestamp FROM snapshots WHERE mode=? AND scope=? ORDER BY timestamp DESC LIMIT 2000)",
                (mode, scope, mode, scope),
            )

    def history(self, mode, scope="alpha", limit=500):
        with self.db() as db:
            rows = db.execute(
                "SELECT data FROM snapshots WHERE mode=? AND scope=? ORDER BY timestamp DESC LIMIT ?",
                (mode, scope, limit),
            ).fetchall()
        return [json.loads(row["data"]) for row in reversed(rows)]


def atomic_text(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
