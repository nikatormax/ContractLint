"""Opt-in, local snapshots with optional passphrase encryption."""
from contextlib import closing
from datetime import datetime
import hashlib
import hmac
import json
import os
import sqlite3

_ENC_PREFIX = "ENC1:"


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 100_000, dklen=32)


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    blocks = []
    counter = 0
    produced = 0
    while produced < length:
        block = hashlib.sha256(key + nonce + counter.to_bytes(8, "big")).digest()
        blocks.append(block)
        produced += len(block)
        counter += 1
    return b"".join(blocks)[:length]


def _encrypt(plaintext: str, passphrase: str) -> str:
    salt = os.urandom(16)
    nonce = os.urandom(16)
    key = _derive_key(passphrase, salt)
    raw = plaintext.encode("utf-8")
    stream = _keystream(key, nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, stream))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return _ENC_PREFIX + (salt + nonce + tag + cipher).hex()


def _decrypt(payload: str, passphrase: str) -> str:
    if not payload.startswith(_ENC_PREFIX):
        return payload
    if not passphrase:
        raise ValueError("Требуется пароль для расшифровки истории.")
    blob = bytes.fromhex(payload[len(_ENC_PREFIX):])
    salt, nonce, tag, cipher = blob[:16], blob[16:32], blob[32:64], blob[64:]
    key = _derive_key(passphrase, salt)
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("Неверный пароль или повреждённые данные истории.")
    stream = _keystream(key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream)).decode("utf-8")


class History:
    def __init__(self, path, passphrase: str = ""):
        self.path = path
        self.passphrase = passphrase

    def _ensure_table(self, db):
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY, created TEXT, name TEXT, body TEXT,
            profile TEXT, side TEXT, findings TEXT)""")

    def save(self, name, text, profile, side, rows):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp = datetime.now().isoformat(timespec="seconds")
        findings_json = json.dumps(rows, ensure_ascii=False)
        if self.passphrase:
            text = _encrypt(text, self.passphrase)
            findings_json = _encrypt(findings_json, self.passphrase)
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            return db.execute("INSERT INTO reviews VALUES(NULL,?,?,?,?,?,?)",
                              (stamp, name, text, profile, side, findings_json)).lastrowid

    def entries(self):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            return db.execute("SELECT id, created, name FROM reviews ORDER BY id DESC").fetchall()

    def read(self, key):
        if not self.path.exists():
            raise LookupError("Запись недоступна")
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            item = db.execute("SELECT name, body, profile, side, findings FROM reviews WHERE id=?", (key,)).fetchone()
            if item is None:
                raise LookupError("Запись недоступна")
            name, body, profile, side, findings = item
            body = _decrypt(body, self.passphrase)
            findings = _decrypt(findings, self.passphrase)
            return (name, body, profile, side, json.loads(findings))

    def remove(self, key):
        if not self.path.exists():
            return
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM reviews WHERE id=?", (key,))
