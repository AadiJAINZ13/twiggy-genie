"""Local account and revocable session storage, separate from the read-only menu."""
import hashlib
import os
from pathlib import Path
import secrets
import sqlite3
import time
from contextlib import contextmanager

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

DATABASE = Path(os.getenv("TWIGGY_USER_DB", str(Path(__file__).resolve().parents[1] / "data" / "twiggy_users.sqlite3")))
TTL = 3600
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY = hasher.hash(secrets.token_urlsafe(32))


@contextmanager
def connection():
    db = sqlite3.connect(DATABASE, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        db.close()


def initialize():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL, profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(
            digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
            expires INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS session_user ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
        """)


def register(username, password, profile):
    user_id = secrets.token_hex(16)
    encoded = hasher.hash(password)
    with connection() as db:
        created = db.execute("""INSERT INTO users VALUES (?,?,?,?)
                             ON CONFLICT(username) DO NOTHING""",
                             (user_id, username, encoded, profile))
        if created.rowcount != 1:
            raise HTTPException(409, "Username unavailable")
    return user_id


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login(username, password):
    with connection() as db:
        row = db.execute("SELECT id,password_hash FROM users WHERE username=?", (username,)).fetchone()
    try:
        hasher.verify(row["password_hash"] if row else DUMMY, password)
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid credentials") from None
    if not row:
        raise HTTPException(401, "Invalid credentials")
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with connection() as db:
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token),row["id"],now+TTL))
    return token


def current(token):
    with connection() as db:
        row = db.execute("""SELECT users.id,username,profile FROM sessions
            JOIN users ON users.id=sessions.user_id WHERE digest=? AND expires>?""",
            (digest(token), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401, "Invalid or expired session", headers={"WWW-Authenticate":"Bearer"})
    return dict(row)


def replace_profile(user_id, profile):
    with connection() as db:
        db.execute("UPDATE users SET profile=? WHERE id=?", (profile,user_id))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='checkout_quotes'").fetchone():
            db.execute("DELETE FROM checkout_quotes WHERE owner=?", (user_id,))


def logout(token):
    with connection() as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (digest(token),))
