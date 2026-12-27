"""Dictation history and stats (SQLite)."""
import sqlite3
import threading
import time

from .config import HISTORY_PATH

TYPING_WPM = 40


class Store:
    def __init__(self):
        self._lock = threading.Lock()
        self.db = sqlite3.connect(HISTORY_PATH, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS history(
            id INTEGER PRIMARY KEY, ts REAL, app TEXT, category TEXT, raw TEXT, text TEXT,
            words INTEGER, seconds REAL, ai INTEGER, kind TEXT)""")
        self.db.commit()

    def add(self, app, category, raw, text, words, seconds, ai, kind="dictation"):
        with self._lock:
            self.db.execute("INSERT INTO history(ts,app,category,raw,text,words,seconds,ai,kind) VALUES(?,?,?,?,?,?,?,?,?)",
                            (time.time(), app, category, raw, text, words, seconds, int(ai), kind))
            self.db.commit()

    def recent(self, limit=200, query=""):
        with self._lock:
            if query:
                cur = self.db.execute("SELECT id,ts,app,text,raw,kind FROM history WHERE text LIKE ? ORDER BY ts DESC LIMIT ?",
                                      (f"%{query}%", limit))
            else:
                cur = self.db.execute("SELECT id,ts,app,text,raw,kind FROM history ORDER BY ts DESC LIMIT ?", (limit,))
            return cur.fetchall()

    def last_text(self):
        with self._lock:
            row = self.db.execute("SELECT text FROM history ORDER BY ts DESC LIMIT 1").fetchone()
        return row[0] if row else None

    def delete(self, row_id):
        with self._lock:
            self.db.execute("DELETE FROM history WHERE id=?", (row_id,))
            self.db.commit()

    def clear(self):
        with self._lock:
            self.db.execute("DELETE FROM history")
            self.db.commit()

    def stats(self):
        week = time.time() - 7 * 86400
        with self._lock:
            words, secs, n = self.db.execute(
                "SELECT COALESCE(SUM(words),0), COALESCE(SUM(seconds),0), COUNT(*) FROM history").fetchone()
            wk = self.db.execute("SELECT COALESCE(SUM(words),0) FROM history WHERE ts>?", (week,)).fetchone()[0]
        wpm = round(words / secs * 60) if secs > 5 else 0
        saved_min = max(0.0, words / TYPING_WPM - secs / 60)
        return {"words": int(words), "week": int(wk), "wpm": wpm, "saved_min": saved_min, "count": n}
