"""HTTP APIs for the practice people, calendar and project systems.

They are a separate app from the product API. Each can be taken offline to test how the agent copes.
"""

import json

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from app.mocks import seed
from app.mocks.database import MockDatabase

SYSTEMS = ("people", "calendar", "projects")


class Part(BaseModel):
    owner_id: str
    hours: float


class Split(BaseModel):
    """The new owners of a task. `expected` guards against changing a task that someone else just changed."""

    expected_owner: str | None
    expected_hours: float
    parts: list[Part]


class Contractor(BaseModel):
    skill: str


class Outages:
    """Which practice systems are currently switched off."""

    def __init__(self) -> None:
        self._down: set[str] = set()

    def set(self, system: str, down: bool) -> None:
        if system not in SYSTEMS:
            raise ValueError(f"Unknown system {system!r}")
        (self._down.add if down else self._down.discard)(system)

    def is_down(self, system: str) -> bool:
        return system in self._down

    def as_dict(self) -> dict[str, bool]:
        return {system: system in self._down for system in SYSTEMS}

    def clear(self) -> None:
        self._down.clear()


def create_mock_app(database: MockDatabase, outages: Outages) -> FastAPI:
    app = FastAPI(title="Practice business systems", docs_url=None, redoc_url=None, openapi_url=None)

    def online(system: str) -> list:
        def check() -> None:
            if outages.is_down(system):
                raise HTTPException(503, f"The {system} system is not responding")

        return [Depends(check)]

    @app.get("/people", dependencies=online("people"))
    def list_people() -> list[dict]:
        with database.connect("people") as db:
            rows = db.execute("SELECT * FROM people ORDER BY person_id").fetchall()
        return [{**dict(row), "skills": json.loads(row["skills"])} for row in rows]

    @app.post("/people/contractors", status_code=201, dependencies=online("people"))
    def add_contractor(body: Contractor) -> list[dict]:
        """The practice agency sends someone at once. A real one would take days."""
        person = seed.CONTRACTORS.get(body.skill)
        if person is None:
            raise HTTPException(422, "The agency has nobody with this skill")
        if database.has_person(person[0]):
            raise HTTPException(409, "This contractor has already joined")
        database.add_person(person)
        return [p for p in list_people() if p["person_id"] == person[0]]

    @app.get("/calendar/away", dependencies=online("calendar"))
    def list_away() -> list[dict]:
        with database.connect("calendar") as db:
            return [dict(row) for row in db.execute("SELECT * FROM away ORDER BY person_id")]

    @app.get("/projects/tasks", dependencies=online("projects"))
    def list_tasks() -> list[dict]:
        with database.connect("projects") as db:
            return [dict(row) for row in db.execute("SELECT * FROM tasks WHERE next_week = 0 ORDER BY task_id")]

    @app.post("/projects/tasks/{task_id}/split", dependencies=online("projects"))
    def split_task(task_id: str, body: Split) -> list[dict]:
        """Give a task to one or more people in one step, so it is never half moved."""
        with database.connect("projects") as db:
            row = db.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "Task not found")
            if row["owner_id"] != body.expected_owner or abs(row["hours"] - body.expected_hours) > 1e-6:
                raise HTTPException(409, "The task has changed")
            if not body.parts or abs(sum(p.hours for p in body.parts) - row["hours"]) > 1e-6:
                raise HTTPException(422, "The parts must add up to the task")
            totals: dict[str | None, float] = {}
            for part in body.parts:
                totals[part.owner_id] = totals.get(part.owner_id, 0) + part.hours
            keep = row["owner_id"] if row["owner_id"] in totals else next(iter(totals))
            # The original row stays with its owner, or goes to the first new owner. Others get a numbered part.
            db.execute(
                "UPDATE tasks SET owner_id = ?, hours = ?, moved = ?, urgent = 0 WHERE task_id = ?",
                (keep, totals.pop(keep), int(keep != row["owner_id"]), task_id),
            )
            taken = db.execute("SELECT COUNT(*) AS n FROM tasks WHERE task_id LIKE ?", (f"{task_id}.%",)).fetchone()["n"]
            for n, (owner, hours) in enumerate(totals.items(), taken + 1):
                db.execute(
                    "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, 0, ?, 1, 0)",
                    (f"{task_id}.{n}", row["name"], row["skill"], row["level"], hours, owner, row["fixed"]),
                )
            rows = db.execute("SELECT * FROM tasks WHERE task_id = ? OR task_id LIKE ? ORDER BY task_id",
                              (task_id, f"{task_id}.%")).fetchall()  # fmt: skip
        return [dict(r) for r in rows]

    @app.post("/projects/tasks/{task_id}/next-week", dependencies=online("projects"))
    def start_next_week(task_id: str) -> dict:
        with database.connect("projects") as db:
            changed = db.execute(
                "UPDATE tasks SET next_week = 1 WHERE task_id = ? AND owner_id IS NULL AND next_week = 0", (task_id,)
            ).rowcount
        if not changed:
            raise HTTPException(409, "The task has changed")
        return {"task_id": task_id, "next_week": True}

    return app
