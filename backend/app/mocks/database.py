"""SQLite storage for the practice systems. Each system has its own file and knows nothing of the others."""

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.mocks import seed

SCHEMAS = {
    "people": """
        CREATE TABLE people (person_id TEXT PRIMARY KEY, name TEXT, title TEXT, team TEXT, office TEXT,
            main_skill TEXT, skills TEXT, week_hours REAL);""",
    "calendar": """
        CREATE TABLE away (person_id TEXT PRIMARY KEY, hours REAL);""",
    "projects": """
        CREATE TABLE tasks (task_id TEXT PRIMARY KEY, name TEXT, skill TEXT, level INTEGER, hours REAL,
            owner_id TEXT, urgent INTEGER, fixed INTEGER, moved INTEGER DEFAULT 0, next_week INTEGER DEFAULT 0);""",
}
TASK_COLUMNS = "task_id, name, skill, level, hours, owner_id, urgent, fixed"


class MockDatabase:
    """One SQLite file per system, reset by reloading the starting data."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._lock = threading.RLock()
        directory.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self, system: str) -> Iterator[sqlite3.Connection]:
        if system not in SCHEMAS:
            raise ValueError(f"Unknown system {system!r}")
        with self._lock:
            connection = sqlite3.connect(self._directory / f"mock_{system}.sqlite")
            connection.row_factory = sqlite3.Row
            try:
                with connection:
                    yield connection
            finally:
                connection.close()

    def reset(self) -> None:
        with self._lock:
            for system, schema in SCHEMAS.items():
                with self.connect(system) as db:
                    for table in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
                        db.execute(f'DROP TABLE "{table["name"]}"')
                    db.executescript(schema)
            for person in seed.PEOPLE:
                self.add_person(person)
            for task in seed.TASKS:
                self.add_task(task)
            with self.connect("calendar") as db:
                db.executemany("INSERT INTO away VALUES (?, ?)", seed.AWAY)

    def add_person(self, row: tuple) -> None:
        with self.connect("people") as db:
            db.execute("INSERT INTO people VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*row[:6], json.dumps(row[6]), row[7]))

    def add_task(self, row: tuple) -> None:
        with self.connect("projects") as db:
            db.execute(f"INSERT INTO tasks ({TASK_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)

    def has_person(self, person_id: str) -> bool:
        with self.connect("people") as db:
            return db.execute("SELECT 1 FROM people WHERE person_id = ?", (person_id,)).fetchone() is not None

    def add_away(self, person_id: str, hours: float) -> None:
        with self.connect("calendar") as db:
            db.execute("INSERT INTO away VALUES (?, ?)", (person_id, hours))
