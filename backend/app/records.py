"""The app's own records: the activity log, the changes waiting for approval and the requests for help."""

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from app.domain.models import HelpRequest, Proposal


class LogEvent(BaseModel):
    id: int
    at: datetime
    scope: str
    actor: str
    kind: str  # check, decision, change, request or scenario
    title: str
    detail: str
    outcome: str
    rule: str | None = None
    reference: str | None = None


class Records:
    def __init__(self, path: Path, now: Callable[[], datetime]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._now = now
        self._lock = threading.RLock()
        with self._connect() as db:
            db.executescript(
                """CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, at TEXT, scope TEXT, actor TEXT, kind TEXT,
                    title TEXT, detail TEXT, outcome TEXT, rule TEXT, reference TEXT);
                CREATE TABLE IF NOT EXISTS proposals (number INTEGER PRIMARY KEY, body TEXT);
                CREATE TABLE IF NOT EXISTS help (number INTEGER PRIMARY KEY, body TEXT);"""
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            connection = sqlite3.connect(self._path)
            connection.row_factory = sqlite3.Row
            try:
                with connection:
                    yield connection
            finally:
                connection.close()

    def log(
        self,
        *,
        scope: str,
        actor: str,
        kind: str,
        title: str,
        detail: str,
        outcome: str = "ok",
        rule: str | None = None,
        reference: str | None = None,
    ) -> None:
        row = (self._now().isoformat(), scope, actor, kind, title, detail, outcome, rule, reference)
        with self._connect() as db:
            db.execute(
                "INSERT INTO events (at, scope, actor, kind, title, detail, outcome, rule, reference) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                row,
            )

    def events(self, scope: str | None = None) -> list[LogEvent]:
        """All events, or only those of one team."""
        query, args = ("SELECT * FROM events ORDER BY id", ())
        if scope:
            query, args = "SELECT * FROM events WHERE scope = ? ORDER BY id", (scope,)
        with self._connect() as db:
            return [LogEvent(**dict(row)) for row in db.execute(query, args)]

    def _next(self, db: sqlite3.Connection, table: str, first: int) -> int:
        last = db.execute(f"SELECT MAX(number) AS n FROM {table}").fetchone()["n"]
        return (last or first - 1) + 1

    def add_proposal(self, **fields) -> Proposal:
        with self._connect() as db:
            number = self._next(db, "proposals", 501)
            proposal = Proposal(key=f"CHG-{number}", status="pending", created_at=self._now(), **fields)
            db.execute("INSERT INTO proposals VALUES (?, ?)", (number, proposal.model_dump_json()))
        return proposal

    def proposals(self, status: str | None = None) -> list[Proposal]:
        with self._connect() as db:
            rows = db.execute("SELECT body FROM proposals ORDER BY number").fetchall()
        found = [Proposal.model_validate_json(row["body"]) for row in rows]
        return [p for p in found if status in (None, p.status)]

    def proposal(self, key: str) -> Proposal | None:
        return next((p for p in self.proposals() if p.key == key), None)

    def set_status(self, key: str, status: str) -> Proposal:
        proposal = self.proposal(key)
        assert proposal is not None
        proposal.status = status
        with self._connect() as db:
            db.execute("UPDATE proposals SET body = ? WHERE number = ?", (proposal.model_dump_json(), int(key[4:])))
        return proposal

    def add_help(self, one_open: bool = False, **fields) -> HelpRequest:
        """Asking again for the same thing returns the request that is already open."""
        same = next(
            (h for h in self.help() if h.status == "open" and h.scope == fields["scope"] and (one_open or h.title == fields["title"])), None
        )
        if same:
            return same
        with self._connect() as db:
            number = self._next(db, "help", 61)
            request = HelpRequest(key=f"HELP-{number}", created_at=self._now(), **fields)
            db.execute("INSERT INTO help VALUES (?, ?)", (number, request.model_dump_json()))
        return request

    def help(self) -> list[HelpRequest]:
        with self._connect() as db:
            rows = db.execute("SELECT body FROM help ORDER BY number").fetchall()
        return [HelpRequest.model_validate_json(row["body"]) for row in rows]

    def solve_help(self, key: str) -> HelpRequest:
        request = next((h for h in self.help() if h.key == key and h.status == "open"), None)
        if request is None:
            raise ValueError("This request is no longer open.")
        request.status = "solved"
        with self._connect() as db:
            db.execute("UPDATE help SET body = ? WHERE number = ?", (request.model_dump_json(), int(key[5:])))
        return request

    def clear(self) -> None:
        with self._connect() as db:
            for table in ("events", "proposals", "help"):
                db.execute(f"DELETE FROM {table}")
