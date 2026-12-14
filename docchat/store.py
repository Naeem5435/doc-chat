"""Everything the app keeps, in one SQLite file: conversations, messages, documents, chunks and settings."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, model TEXT, use_docs INTEGER DEFAULT 1,
  doc_ids TEXT, pinned INTEGER DEFAULT 0, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
  thinking TEXT, images TEXT, sources TEXT, stats TEXT, model TEXT, created REAL,
  FOREIGN KEY (conv_id) REFERENCES conversations(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT, unit TEXT, sections INTEGER, chunks INTEGER,
  bytes INTEGER, embed_model TEXT, created REAL);
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL, page INTEGER, idx INTEGER, text TEXT NOT NULL,
  vector BLOB NOT NULL, FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conv_id);
CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
"""

JSON_FIELDS = ("images", "sources", "stats")


class Store:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()
        self.version = 0          # bumps whenever documents change, so search caches know to reload

    def _q(self, sql: str, args=()) -> list[sqlite3.Row]:
        with self.lock:
            cur = self.db.execute(sql, args)
            rows = cur.fetchall()
            self.db.commit()
            return rows

    # conversations ---------------------------------------------------------
    def create_conversation(self, title: str = "New chat", model: str | None = None) -> dict:
        cid, now = uuid.uuid4().hex[:12], time.time()
        self._q("INSERT INTO conversations (id, title, model, created, updated) VALUES (?,?,?,?,?)",
                (cid, title, model, now, now))
        return self.get_conversation(cid)

    def _conv(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        d["doc_ids"] = json.loads(d["doc_ids"]) if d["doc_ids"] else None
        d["use_docs"], d["pinned"] = bool(d["use_docs"]), bool(d["pinned"])
        return d

    def get_conversation(self, cid: str) -> dict | None:
        rows = self._q("SELECT * FROM conversations WHERE id = ?", (cid,))
        return self._conv(rows[0]) if rows else None

    def list_conversations(self, query: str = "") -> list[dict]:
        if query:
            like = f"%{query}%"
            rows = self._q("""SELECT DISTINCT c.* FROM conversations c LEFT JOIN messages m ON m.conv_id = c.id
                              WHERE c.title LIKE ? OR m.content LIKE ? ORDER BY c.pinned DESC, c.updated DESC""",
                           (like, like))
        else:
            rows = self._q("SELECT * FROM conversations ORDER BY pinned DESC, updated DESC")
        return [self._conv(r) for r in rows]

    def update_conversation(self, cid: str, **fields) -> dict | None:
        allowed = {"title", "model", "use_docs", "doc_ids", "pinned"}
        sets, args = [], []
        for k, v in fields.items():
            if k in allowed and (v is not None or k == "doc_ids"):  # doc_ids None means all documents
                sets.append(f"{k} = ?")
                args.append(json.dumps(v) if k == "doc_ids" else int(v) if isinstance(v, bool) else v)
        if sets:
            self._q(f"UPDATE conversations SET {', '.join(sets)}, updated = ? WHERE id = ?", (*args, time.time(), cid))
        return self.get_conversation(cid)

    def touch(self, cid: str) -> None:
        self._q("UPDATE conversations SET updated = ? WHERE id = ?", (time.time(), cid))

    def delete_conversation(self, cid: str) -> None:
        self._q("DELETE FROM conversations WHERE id = ?", (cid,))

    # messages --------------------------------------------------------------
    def _msg(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        for f in JSON_FIELDS:
            d[f] = json.loads(d[f]) if d[f] else None
        return d

    def add_message(self, cid: str, role: str, content: str, **extra) -> dict:
        vals = {f: json.dumps(extra[f]) if extra.get(f) is not None else None for f in JSON_FIELDS}
        with self.lock:
            cur = self.db.execute(
                "INSERT INTO messages (conv_id, role, content, thinking, images, sources, stats, model, created) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (cid, role, content, extra.get("thinking"), vals["images"], vals["sources"], vals["stats"],
                 extra.get("model"), time.time()))
            self.db.commit()
            mid = cur.lastrowid
        self.touch(cid)
        return self.get_message(mid)

    def get_message(self, mid: int) -> dict | None:
        rows = self._q("SELECT * FROM messages WHERE id = ?", (mid,))
        return self._msg(rows[0]) if rows else None

    def messages(self, cid: str) -> list[dict]:
        return [self._msg(r) for r in self._q("SELECT * FROM messages WHERE conv_id = ? ORDER BY id", (cid,))]

    def update_message(self, mid: int, content: str) -> None:
        self._q("UPDATE messages SET content = ? WHERE id = ?", (content, mid))

    def delete_messages_after(self, cid: str, mid: int, inclusive: bool = False) -> None:
        op = ">=" if inclusive else ">"
        self._q(f"DELETE FROM messages WHERE conv_id = ? AND id {op} ?", (cid, mid))

    # documents -------------------------------------------------------------
    def add_document(self, name: str, kind: str, unit: str, sections: int, chunks: list[dict],
                     vectors: np.ndarray, size: int, embed_model: str) -> dict:
        did, now = uuid.uuid4().hex[:12], time.time()
        with self.lock:
            self.db.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?)",
                            (did, name, kind, unit, sections, len(chunks), size, embed_model, now))
            self.db.executemany("INSERT INTO chunks (doc_id, page, idx, text, vector) VALUES (?,?,?,?,?)",
                                [(did, c["page"], c["idx"], c["text"], vectors[i].astype(np.float32).tobytes())
                                 for i, c in enumerate(chunks)])
            self.db.commit()
            self.version += 1
        return self.get_document(did)

    def get_document(self, did: str) -> dict | None:
        rows = self._q("SELECT * FROM documents WHERE id = ?", (did,))
        return dict(rows[0]) if rows else None

    def list_documents(self) -> list[dict]:
        return [dict(r) for r in self._q("SELECT * FROM documents ORDER BY created DESC")]

    def delete_document(self, did: str) -> None:
        self._q("DELETE FROM documents WHERE id = ?", (did,))
        self.version += 1

    def all_chunks(self) -> tuple[list[dict], np.ndarray]:
        rows = self._q("""SELECT c.id, c.doc_id, c.page, c.idx, c.text, c.vector, d.name, d.unit
                          FROM chunks c JOIN documents d ON d.id = c.doc_id ORDER BY c.id""")
        chunks = [{"id": r["id"], "doc_id": r["doc_id"], "doc": r["name"], "unit": r["unit"], "page": r["page"],
                   "idx": r["idx"], "text": r["text"]} for r in rows]
        vecs = np.stack([np.frombuffer(r["vector"], dtype=np.float32) for r in rows]) if rows else np.zeros((0, 1))
        return chunks, vecs

    # settings --------------------------------------------------------------
    def get_settings(self) -> dict:
        return {r["key"]: json.loads(r["value"]) for r in self._q("SELECT key, value FROM settings")}

    def set_settings(self, values: dict) -> dict:
        for k, v in values.items():
            self._q("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (k, json.dumps(v)))
        return self.get_settings()
