"""Koneksi SQLite dan helper transaksi."""
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

import config


def connect(path=None) -> sqlite3.Connection:
    """Buka koneksi baru. Foreign key selalu diaktifkan pada setiap koneksi."""
    db_path = Path(path) if path else config.get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), isolation_level=None, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection):
    """Transaksi atomik. Jika sudah berada dalam transaksi, memakai SAVEPOINT."""
    if conn.in_transaction:
        name = "sp_" + uuid.uuid4().hex[:8]
        conn.execute(f"SAVEPOINT {name}")
        try:
            yield conn
            conn.execute(f"RELEASE {name}")
        except BaseException:
            conn.execute(f"ROLLBACK TO {name}")
            conn.execute(f"RELEASE {name}")
            raise
    else:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
