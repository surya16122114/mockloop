"""Users and sessions: SQLite + scrypt, no external dependencies.

Dev-grade by design: opaque bearer tokens, no expiry, no rate limiting.
Good for a local single-host deployment; revisit before exposing publicly.
"""

import hashlib
import hmac
import secrets
import sqlite3
import time
import uuid
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "profile" / "mockloop.db"


def _db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _db() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, "
            "name TEXT NOT NULL, pw_hash BLOB NOT NULL, salt BLOB NOT NULL, "
            "created_at REAL NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS tokens ("
            "token TEXT PRIMARY KEY, user_id TEXT NOT NULL, "
            "created_at REAL NOT NULL)"
        )


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def _issue_token(db: sqlite3.Connection, user_id: str) -> str:
    token = secrets.token_hex(32)
    db.execute(
        "INSERT INTO tokens (token, user_id, created_at) VALUES (?, ?, ?)",
        (token, user_id, time.time()),
    )
    return token


def signup(email: str, name: str, password: str) -> dict:
    email = email.strip().lower()
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    if "@" not in email:
        raise ValueError("enter a valid email")
    if not name.strip():
        raise ValueError("enter your name")
    salt = secrets.token_bytes(16)
    user_id = uuid.uuid4().hex[:12]
    with _db() as db:
        try:
            db.execute(
                "INSERT INTO users (id, email, name, pw_hash, salt, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, email, name.strip(), _hash(password, salt), salt, time.time()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("that email already has an account — sign in instead")
        token = _issue_token(db, user_id)
    return {"token": token, "user_id": user_id, "name": name.strip()}


def login(email: str, password: str) -> dict:
    email = email.strip().lower()
    with _db() as db:
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row is None or not hmac.compare_digest(
            row["pw_hash"], _hash(password, row["salt"])
        ):
            raise ValueError("wrong email or password")
        token = _issue_token(db, row["id"])
    return {"token": token, "user_id": row["id"], "name": row["name"]}


def get_user(user_id: str) -> dict | None:
    with _db() as db:
        row = db.execute(
            "SELECT id, email, name FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    return dict(row) if row else None


def user_for_token(token: str) -> dict | None:
    with _db() as db:
        row = db.execute(
            "SELECT u.id, u.email, u.name FROM tokens t "
            "JOIN users u ON u.id = t.user_id WHERE t.token = ?",
            (token,),
        ).fetchone()
    return dict(row) if row else None
