"""Demo controls: the story clock and the events that people and other systems would cause.

The agent has no access to them.
"""

from datetime import datetime, timedelta, timezone

from app.mocks import seed
from app.mocks.api import Outages
from app.mocks.database import MockDatabase
from app.records import Records

CENTRAL = timezone(timedelta(hours=-6))
START = datetime(2027, 1, 11, 9, 0, tzinfo=CENTRAL)  # Monday
AWAY_PERSON, AWAY_HOURS = "P-102", 16  # Owen, two days

STEPS = {
    "late_request": "A new request arrives: Audit data extract, 10 hours",
    "time_off": "Owen books two days off",
    "contractor": "A contract cloud engineer joins",
}


class ScenarioError(Exception):
    """The step does not make sense now."""


class Clock:
    """Story time. It only moves forward until the demo is reset."""

    def __init__(self) -> None:
        self._now = START

    def now(self) -> datetime:
        return self._now

    def advance(self, minutes: int) -> None:
        self._now += timedelta(minutes=minutes)

    def reset(self) -> None:
        self._now = START


class Scenario:
    def __init__(self, database: MockDatabase, clock: Clock, outages: Outages, records: Records) -> None:
        self._database = database
        self._clock = clock
        self._outages = outages
        self._records = records
        self._done: list[str] = []

    def completed(self) -> list[str]:
        return list(self._done)

    def run(self, step: str) -> None:
        if step not in STEPS:
            raise ScenarioError(f"Unknown step {step!r}")
        if step in self._done:
            raise ScenarioError("This step has already happened. Reset to run it again.")
        if step == "contractor" and self._database.has_person(seed.CONTRACTOR[0]):
            raise ScenarioError("Nina Park has already joined through an approved request.")
        self._clock.advance(30)
        if step == "late_request":
            self._database.add_task(seed.LATE_REQUEST)
            self._log("New request received", "Audit data extract needs 10 hours of SQL.", "Project system", "T-304")
        elif step == "time_off":
            self._database.add_away(AWAY_PERSON, AWAY_HOURS)
            self._log("Time off booked", "Owen Clarke is away for 16 hours this week.", "Calendar")
        else:
            self._database.add_person(seed.CONTRACTOR)
            self._log(
                "Contractor added",
                "Nina Park, Cloud level 3, joins Cloud support for 40 hours.",
                "People system",
                "P-113",
            )
        self._done.append(step)

    def _log(self, title: str, detail: str, actor: str, reference: str | None = None) -> None:
        self._records.log(scope="all", actor=actor, kind="scenario", title=title, detail=detail, reference=reference)

    def reset(self) -> None:
        self._database.reset()
        self._clock.reset()
        self._outages.clear()
        self._records.clear()
        self._done.clear()
