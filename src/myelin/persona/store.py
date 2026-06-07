from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import json
import sqlite3

from myelin.persona.profile import PersonalityProfile


class PersonaStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def save(self, profile: PersonalityProfile, kg_node_id: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO personas(person, kg_node_id, profile_json)
                VALUES (?, ?, ?)
                """,
                (profile.person, kg_node_id, json.dumps(asdict(profile), ensure_ascii=False)),
            )

    def list(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT person FROM personas ORDER BY person").fetchall()
        return [row["person"] for row in rows]

    def get(self, person: str) -> dict[str, object] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT profile_json FROM personas WHERE person = ?", (person,)).fetchone()
        return json.loads(row["profile_json"]) if row else None

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS personas (
                    person TEXT PRIMARY KEY,
                    kg_node_id TEXT NOT NULL,
                    profile_json TEXT NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
