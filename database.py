import sqlite3
import json
import os
from datetime import datetime
from typing import List, Dict, Optional

DB_PATH = os.getenv("DB_PATH", "news.db")


class Database:
    def __init__(self):
        self.db_path = DB_PATH
        self._init_db()

    def _init_db(self):
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS news (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    url         TEXT UNIQUE NOT NULL,
                    title       TEXT NOT NULL,
                    description TEXT,
                    source      TEXT,
                    lang        TEXT DEFAULT 'ru',
                    pub_date    TEXT,
                    tags        TEXT DEFAULT '',
                    embedding   TEXT,
                    fetched_at  TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Migrate: add columns if they don't exist yet (safe on existing DBs)
            for col, definition in [("lang", "TEXT DEFAULT 'ru'"),
                                     ("tags", "TEXT DEFAULT ''")]:
                try:
                    conn.execute(f"ALTER TABLE news ADD COLUMN {col} {definition}")
                except Exception:
                    pass  # column already exists
            conn.execute("CREATE INDEX IF NOT EXISTS idx_url      ON news(url)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_fetched  ON news(fetched_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tags     ON news(tags)")

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def upsert(self, items: List[Dict]) -> int:
        added = 0
        with self._conn() as conn:
            for item in items:
                try:
                    conn.execute("""
                        INSERT INTO news (url, title, description, source, lang,
                                         pub_date, tags, embedding, fetched_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(url) DO UPDATE SET
                            title=excluded.title,
                            description=excluded.description,
                            tags=excluded.tags,
                            fetched_at=excluded.fetched_at
                    """, (
                        item['url'],
                        item['title'],
                        item.get('description', ''),
                        item.get('source', ''),
                        item.get('lang', 'ru'),
                        item.get('pub_date', ''),
                        item.get('tags', ''),
                        None,   # embeddings not used
                        datetime.utcnow().isoformat(),
                    ))
                    added += 1
                except Exception:
                    pass
        return added

    def get_all(self) -> List[Dict]:
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT id, url, title, description, source, lang,
                       pub_date, tags, fetched_at
                FROM news
                ORDER BY fetched_at DESC
                LIMIT 3000
            """).fetchall()
        return [dict(r) for r in rows]

    def count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]