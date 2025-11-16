import sqlite3, os
DB_PATH = os.path.expanduser("~/.aod_memory.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    return conn

def init():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, content TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    conn.close()