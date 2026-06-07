from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import math
import sqlite3


@dataclass(frozen=True)
class FileState:
    path: str
    mtime_ns: int
    size: int


class IncrementalIngestionTracker:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def has_changed(self, path: str | Path) -> bool:
        current = _state(path)
        with self._connect() as conn:
            row = conn.execute("SELECT mtime_ns, size FROM file_states WHERE path = ?", (current.path,)).fetchone()
        return row is None or int(row["mtime_ns"]) != current.mtime_ns or int(row["size"]) != current.size

    def mark_ingested(self, path: str | Path) -> None:
        current = _state(path)
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO file_states(path, mtime_ns, size) VALUES (?, ?, ?)",
                (current.path, current.mtime_ns, current.size),
            )

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS file_states (
                    path TEXT PRIMARY KEY,
                    mtime_ns INTEGER NOT NULL,
                    size INTEGER NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn


def memory_weight(
    created_at: datetime,
    access_count: int = 0,
    importance_boost: float = 1.0,
    now: datetime | None = None,
) -> float:
    now = now or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    age_days = max(0, (now - created_at).days)
    age_decay = math.exp(-age_days / 365)
    access_frequency = 1.0 + math.log1p(max(0, access_count)) / 5
    return max(0.0, age_decay * access_frequency * max(0.0, importance_boost))


def _state(path: str | Path) -> FileState:
    resolved = Path(path).resolve()
    stat = resolved.stat()
    return FileState(path=str(resolved), mtime_ns=stat.st_mtime_ns, size=stat.st_size)
