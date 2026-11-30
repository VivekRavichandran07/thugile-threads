"""Save a verified production SQLite snapshot, optionally refreshing local inventory.db."""

import argparse
import base64
from contextlib import closing
from datetime import datetime, timezone
import gzip
import hashlib
from pathlib import Path
import sqlite3
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BACKUP_DIR = Path.home() / ".local" / "state" / "thugile-threads" / "db-backups"
REMOTE_EXPORT = """
import base64, gzip, hashlib, os, sqlite3, tempfile
from contextlib import closing
from pathlib import Path

source_path = Path(os.environ.get("DATABASE_PATH") or "/data/inventory.db")
with tempfile.TemporaryDirectory() as temp_dir:
    snapshot = Path(temp_dir) / "inventory.db"
    with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as source:
        with closing(sqlite3.connect(snapshot)) as destination:
            source.backup(destination)
    data = snapshot.read_bytes()
    print("SQLITE_SHA256=" + hashlib.sha256(data).hexdigest())
    print("SQLITE_DATA=" + base64.b64encode(gzip.compress(data)).decode("ascii"))
"""


def readonly_connection(path):
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def verify(path):
    with closing(readonly_connection(path)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("SQLite integrity check failed.")
        tables = ("products", "users", "orders")
        return {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}


def copy_database(source, destination):
    with closing(readonly_connection(source)) as reader:
        with closing(sqlite3.connect(destination, timeout=30)) as writer:
            reader.backup(writer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-local", action="store_true")
    args = parser.parse_args()

    result = subprocess.run(
        [
            "railway", "ssh", "--project", "d5993a4b-742d-4740-a8d0-22a0883d59f9",
            "--environment", "e7f24d83-a104-42f4-8454-aa7d14981214",
            "--service", "ef365bd2-f843-4af4-88b2-1edc9deabf4c",
            "--", "/app/.venv/bin/python", "-c", REMOTE_EXPORT,
        ],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=180,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Railway database export failed (SSH exit {result.returncode}): "
            f"{result.stderr.decode(errors='replace').strip()}"
        )
    fields = dict(
        line.split(b"=", 1) for line in result.stdout.splitlines()
        if line.startswith((b"SQLITE_SHA256=", b"SQLITE_DATA="))
    )
    if fields.keys() != {b"SQLITE_SHA256", b"SQLITE_DATA"}:
        raise RuntimeError("Railway SSH did not return a complete database snapshot.")
    data = gzip.decompress(base64.b64decode(fields[b"SQLITE_DATA"], validate=True))
    if hashlib.sha256(data).hexdigest().encode() != fields[b"SQLITE_SHA256"]:
        raise RuntimeError("Railway database snapshot checksum does not match.")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    BACKUP_DIR.chmod(0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    snapshot = BACKUP_DIR / f"railway-{stamp}.db"
    with tempfile.TemporaryDirectory(dir=BACKUP_DIR) as temp_dir:
        pending = Path(temp_dir) / "inventory.db"
        pending.write_bytes(data)
        pending.chmod(0o600)
        counts = verify(pending)
        pending.rename(snapshot)
    print(f"Verified production snapshot: {snapshot} ({counts})", flush=True)

    if args.refresh_local:
        local = ROOT / "inventory.db"
        if local.exists():
            previous = BACKUP_DIR / f"local-before-refresh-{stamp}.db"
            previous.touch(mode=0o600, exist_ok=False)
            copy_database(local, previous)
            print(f"Previous local database: {previous}", flush=True)
        else:
            local.touch(mode=0o600, exist_ok=False)
        local.chmod(0o600)
        copy_database(snapshot, local)
        if verify(local) != counts:
            raise RuntimeError("Local database row counts differ from the production snapshot.")
        print(f"Refreshed local database: {local}")


if __name__ == "__main__":
    main()
