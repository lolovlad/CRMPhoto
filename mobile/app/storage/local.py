import json
import sqlite3
from pathlib import Path

from app.core.config import default_api_base


def _path() -> Path:
    root = Path(__file__).resolve().parents[2] / "data"
    root.mkdir(parents=True, exist_ok=True)
    return root / "crm.sqlite3"


class LocalStore:
    def __init__(self) -> None:
        self.connection = sqlite3.connect(_path(), check_same_thread=False)
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS session (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                access_token TEXT,
                refresh_token TEXT,
                api_base TEXT,
                profile TEXT
            )
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS cache (
                key TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                saved_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS favorite (
                photo_id TEXT PRIMARY KEY,
                saved_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.connection.commit()

    def session(self) -> dict:
        row = self.connection.execute(
            "SELECT access_token, refresh_token, api_base, profile FROM session WHERE id = 1"
        ).fetchone()
        if row is None:
            return {"access_token": None, "refresh_token": None, "api_base": default_api_base(), "profile": {}}
        return {
            "access_token": row[0],
            "refresh_token": row[1],
            "api_base": row[2] or default_api_base(),
            "profile": json.loads(row[3]) if row[3] else {},
        }

    def save_session(self, *, access_token, refresh_token, api_base, profile) -> None:
        self.connection.execute("DELETE FROM session")
        self.connection.execute(
            "INSERT INTO session (id, access_token, refresh_token, api_base, profile) VALUES (1, ?, ?, ?, ?)",
            (access_token, refresh_token, api_base, json.dumps(profile, default=str)),
        )
        self.connection.commit()

    def clear_session(self) -> None:
        current = self.session()
        self.save_session(access_token=None, refresh_token=None, api_base=current["api_base"], profile={})

    def put_cache(self, key: str, payload) -> None:
        self.connection.execute(
            "INSERT INTO cache (key, payload) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET payload = excluded.payload, saved_at = CURRENT_TIMESTAMP",
            (key, json.dumps(payload, default=str)),
        )
        self.connection.commit()

    def favorite_ids(self) -> set[str]:
        rows = self.connection.execute("SELECT photo_id FROM favorite").fetchall()
        return {str(row[0]) for row in rows}

    def toggle_favorite(self, photo_id) -> bool:
        photo_id = str(photo_id)
        existing = self.connection.execute("SELECT 1 FROM favorite WHERE photo_id = ?", (photo_id,)).fetchone()
        if existing:
            self.connection.execute("DELETE FROM favorite WHERE photo_id = ?", (photo_id,))
            self.connection.commit()
            return False
        self.connection.execute("INSERT INTO favorite (photo_id) VALUES (?)", (photo_id,))
        self.connection.commit()
        return True

    def get_cache(self, key: str):
        row = self.connection.execute("SELECT payload FROM cache WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None
