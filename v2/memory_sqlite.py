# v2/memory_sqlite.py
# Offline memory with SQLite + Ollama embeddings (API-based)
# Features:
# - semantic+keyword recall with threshold
# - dedup on remember
# - JSONL auto-backup
# - SOFT DELETE (Trash) with 30-day retention & restore
# - auto-purge expired trash on startup

from __future__ import annotations
import json, sqlite3, math, time, re
from typing import List, Tuple
import requests

OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"
BACKUP_PATH = "aod_memory_backup.jsonl"
TRASH_RETENTION_DAYS = 30  # auto-expire after 30 days

# ---------------- Embeddings ----------------
def _embed_ollama(text: str, embed_model: str) -> List[float]:
    try:
        r = requests.post(
            OLLAMA_EMBED_URL,
            json={"model": embed_model, "prompt": text},
            timeout=30
        )
        r.raise_for_status()
        data = r.json()
        emb = data.get("embedding") or (data.get("data") or [{}])[0].get("embedding")
        if isinstance(emb, list) and emb and isinstance(emb[0], (int, float)):
            return emb
    except Exception:
        pass
    return []

# ---------------- DB Setup ----------------
def get_db(db_path: str = "aod_memory.sqlite") -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    with con:
        con.execute(
            """CREATE TABLE IF NOT EXISTS notes(
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   text TEXT NOT NULL,
                   embedding TEXT
               )"""
        )
        con.execute(
            """CREATE TABLE IF NOT EXISTS trash(
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   note_id INTEGER,
                   text TEXT NOT NULL,
                   embedding TEXT,
                   deleted_at INTEGER NOT NULL
               )"""
        )
        con.execute("CREATE INDEX IF NOT EXISTS idx_notes_text ON notes(text)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_trash_deleted_at ON trash(deleted_at)")
    # auto purge old trash
    purge_trash(con, TRASH_RETENTION_DAYS)
    return con

# ---------------- Save / Dedup / Backup ----------------
def remember(con: sqlite3.Connection, text: str, embed_model: str = "nomic-embed-text") -> str:
    exists = con.execute(
        "SELECT id FROM notes WHERE LOWER(text)=LOWER(?)", (text,)
    ).fetchone()
    if exists:
        return "⚠️ already remembered."

    emb = _embed_ollama(text, embed_model)
    with con:
        cur = con.execute(
            "INSERT INTO notes(text, embedding) VALUES (?, ?)",
            (text, json.dumps(emb) if emb else None),
        )
        note_id = cur.lastrowid

    # auto-backup JSONL (append)
    try:
        with open(BACKUP_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "ts": int(time.time()),
                "id": note_id,
                "text": text,
                "has_embedding": bool(emb)
            }, ensure_ascii=False) + "\n")
    except Exception:
        pass

    return "✅ saved to memory"

# ---------------- Similarity ----------------
def _cosine(a: List[float], b: List[float]) -> float:
    if not a or not b: return -1.0
    s = sum(x*y for x,y in zip(a,b))
    na = math.sqrt(sum(x*x for x in a)) or 1e-9
    nb = math.sqrt(sum(y*y for y in b)) or 1e-9
    return s/(na*nb)

# ---------------- Smart Recall ----------------
def recall(
    con: sqlite3.Connection,
    query: str,
    embed_model: str = "nomic-embed-text",
    topk: int = 5
) -> List[Tuple[float, int, str]]:
    qv = _embed_ollama(query, embed_model)
    rows = con.execute("SELECT id, text, embedding FROM notes").fetchall()
    results: List[Tuple[float,int,str]] = []

    q_words = [w.lower() for w in re.findall(r"\w+", query)]

    for id_, text, emb_json in rows:
        score = 0.0
        # keyword boost
        for qw in q_words:
            if qw in (text or "").lower():
                score += 0.35
        # semantic
        if qv and emb_json:
            try:
                vec = json.loads(emb_json) if emb_json else []
                score += max(0.0, _cosine(qv, vec))
            except Exception:
                pass
        if score > 0:
            results.append((score, id_, text))

    results.sort(reverse=True, key=lambda x: x[0])
    filtered = [r for r in results if r[0] >= 0.75]  # confidence threshold
    return filtered[:topk] if filtered else results[:1]

# ---------------- Management (Notes) ----------------
def list_notes(con, limit=20):
    return con.execute("SELECT id, text FROM notes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

def count_notes(con):
    return con.execute("SELECT COUNT(*) FROM notes").fetchone()[0]

# SOFT DELETE a single note → move to trash with timestamp
def delete_note(con, note_id: int):
    row = con.execute("SELECT id, text, embedding FROM notes WHERE id=?", (note_id,)).fetchone()
    if not row:
        return "❌ not found."
    _, text, emb = row
    now = int(time.time())
    with con:
        con.execute("INSERT INTO trash(note_id, text, embedding, deleted_at) VALUES (?,?,?,?)",
                    (note_id, text, emb, now))
        con.execute("DELETE FROM notes WHERE id=?", (note_id,))
    return "🗑️ moved to trash."

# SOFT WIPE all notes → move all to trash
def wipe_notes(con):
    rows = con.execute("SELECT id, text, embedding FROM notes").fetchall()
    if not rows:
        return "🧹 nothing to wipe."
    now = int(time.time())
    with con:
        con.executemany(
            "INSERT INTO trash(note_id, text, embedding, deleted_at) VALUES (?,?,?,?)",
            [(i, t, e, now) for (i, t, e) in rows]
        )
        con.execute("DELETE FROM notes")
    return "🧹 wiped all memory (moved to trash)."

# ---------------- Trash Management ----------------
def list_trash(con, limit=50):
    """
    Returns: [(trash_id, note_id, text, days_left)]
    """
    now = int(time.time())
    rows = con.execute("SELECT id, note_id, text, deleted_at FROM trash ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for tid, nid, txt, deleted_at in rows:
        age_days = (now - (deleted_at or now)) / 86400.0
        days_left = max(0, TRASH_RETENTION_DAYS - int(age_days))
        out.append((tid, nid, txt, days_left))
    return out

def restore_note(con, trash_id: int):
    row = con.execute("SELECT id, note_id, text, embedding FROM trash WHERE id=?", (trash_id,)).fetchone()
    if not row:
        return "❌ not in trash."
    tid, nid, text, emb = row
    with con:
        cur = con.execute("INSERT INTO notes(text, embedding) VALUES (?,?)", (text, emb))
        con.execute("DELETE FROM trash WHERE id=?", (tid,))
    return "♻️ restored."

def empty_trash(con):
    with con:
        con.execute("DELETE FROM trash")
    return "🧺 emptied trash."

def purge_trash(con, retention_days: int = TRASH_RETENTION_DAYS):
    cutoff = int(time.time()) - retention_days * 86400
    with con:
        con.execute("DELETE FROM trash WHERE deleted_at < ?", (cutoff,))
    return "🧹 purged expired trash."
    
# ---------------- Export ----------------
def export_json(con, path="aod_memory_export.json"):
    rows = con.execute("SELECT id, text, embedding FROM notes ORDER BY id").fetchall()
    with open(path, "w", encoding="utf-8") as f:
        json.dump([{"id": i, "text": t, "embedding": e} for i, t, e in rows], f, indent=2, ensure_ascii=False)
    return f"💾 exported → {path}"
