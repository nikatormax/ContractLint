"""Opt-in, local snapshots with optional AES-256-GCM passphrase encryption."""
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
import sqlite3

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_ENC_PREFIX = "GCM1:"
_KDF_ITERATIONS = 600_000


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, _KDF_ITERATIONS, dklen=32)


def _encrypt(plaintext: str, passphrase: str) -> str:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(passphrase, salt)
    cipher = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    return _ENC_PREFIX + (salt + nonce + cipher).hex()


def _decrypt(payload: str, passphrase: str) -> str:
    if not payload.startswith(_ENC_PREFIX):
        return payload
    if not passphrase:
        raise ValueError("Требуется пароль для расшифровки истории.")
    try:
        blob = bytes.fromhex(payload[len(_ENC_PREFIX):])
        if len(blob) < 44:
            raise ValueError("Повреждённые данные истории.")
        salt, nonce, cipher = blob[:16], blob[16:28], blob[28:]
        key = _derive_key(passphrase, salt)
        return AESGCM(key).decrypt(nonce, cipher, None).decode("utf-8")
    except (InvalidTag, ValueError) as exc:
        raise ValueError("Неверный пароль или повреждённые данные истории.") from exc


class History:
    def __init__(self, path, passphrase: str = ""):
        self.path = path
        self.passphrase = passphrase

    def _ensure_table(self, db):
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY, created TEXT, name TEXT, body TEXT,
            profile TEXT, side TEXT, findings TEXT)""")

    def save(self, name, text, profile, side, rows, encrypt: bool | None = None):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp = datetime.now().isoformat(timespec="seconds")
        findings_json = json.dumps(rows, ensure_ascii=False)
        use_enc = bool(self.passphrase) if encrypt is None else encrypt
        if use_enc:
            if not self.passphrase:
                raise ValueError("Задайте пароль для шифрования истории.")
            name = _encrypt(name, self.passphrase)
            text = _encrypt(text, self.passphrase)
            findings_json = _encrypt(findings_json, self.passphrase)
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            return db.execute("INSERT INTO reviews VALUES(NULL,?,?,?,?,?,?)",
                              (stamp, name, text, profile, side, findings_json)).lastrowid

    def is_encrypted(self, key) -> bool:
        if not self.path.exists():
            return False
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            item = db.execute("SELECT name, body FROM reviews WHERE id=?", (key,)).fetchone()
            if item is None:
                return False
            return any(str(part).startswith(_ENC_PREFIX) for part in item)

    def entries(self):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            rows = db.execute("SELECT id, created, name, body FROM reviews ORDER BY id DESC").fetchall()
        result = []
        for key, created, name, body in rows:
            locked = str(name).startswith(_ENC_PREFIX) or str(body).startswith(_ENC_PREFIX)
            if str(name).startswith(_ENC_PREFIX):
                if self.passphrase:
                    try:
                        name = "🔒 " + _decrypt(name, self.passphrase)
                    except ValueError:
                        name = "🔒 [Зашифровано]"
                else:
                    name = "🔒 [Зашифровано]"
            elif locked:
                name = "🔒 " + name
            result.append((key, created, name))
        return result

    def read(self, key, passphrase: str | None = None):
        if not self.path.exists():
            raise LookupError("Запись недоступна")
        pwd = self.passphrase if passphrase is None else passphrase
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            item = db.execute("SELECT name, body, profile, side, findings FROM reviews WHERE id=?", (key,)).fetchone()
            if item is None:
                raise LookupError("Запись недоступна")
            name, body, profile, side, findings = item
            name = _decrypt(name, pwd)
            body = _decrypt(body, pwd)
            findings = _decrypt(findings, pwd)
            return (name, body, profile, side, json.loads(findings))

    def remove(self, key):
        if not self.path.exists():
            return
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM reviews WHERE id=?", (key,))
