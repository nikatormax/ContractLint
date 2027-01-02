"""Opt-in, local snapshots. Reading the empty history creates no database."""
from contextlib import closing
from datetime import datetime
import json
import sqlite3


class History:
    def __init__(self, path):
        self.path = path

    def _ensure_table(self, db):
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY, created TEXT, name TEXT, body TEXT,
            profile TEXT, side TEXT, findings TEXT)""")

    def save(self, name, text, profile, side, rows):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp = datetime.now().isoformat(timespec="seconds")
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            return db.execute("INSERT INTO reviews VALUES(NULL,?,?,?,?,?,?)",
                              (stamp, name, text, profile, side, json.dumps(rows, ensure_ascii=False))).lastrowid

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
            return (*item[:4], json.loads(item[4]))

    def remove(self, key):
        if not self.path.exists():
            return
        with closing(sqlite3.connect(self.path)) as db, db:
            self._ensure_table(db)
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM reviews WHERE id=?", (key,))
