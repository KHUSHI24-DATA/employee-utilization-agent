"""Facts exchanged between the connectors, the planning rules and the agent."""

from datetime import datetime

from pydantic import BaseModel, Field


class Person(BaseModel):
    person_id: str
    name: str
    title: str
    team: str
    office: str
    main_skill: str
    skills: dict[str, int]  # level 1 to 3
    week_hours: float


class TimeAway(BaseModel):
    """Hours away this week. The reason is never read, because planning does not need it."""

    person_id: str
    hours: float


class Task(BaseModel):
    task_id: str
    name: str
    skill: str
    level: int  # the lowest skill level that can do it
    hours: float
    owner_id: str | None = None  # None is a new request nobody has yet
    urgent: bool = False
    fixed: bool = False  # tied to one person, such as on call cover
    moved: bool = False  # placed by an approved change
    url: str | None = None  # the Jira ticket, when tasks come from Jira


class Facts(BaseModel):
    """One fresh read of all three systems."""

    people: list[Person]
    away: list[TimeAway]
    tasks: list[Task]

    def person(self, person_id: str | None) -> Person | None:
        return next((p for p in self.people if p.person_id == person_id), None)

    def task(self, task_id: str) -> Task | None:
        return next((t for t in self.tasks if t.task_id == task_id), None)

    def tasks_of(self, person_id: str) -> list[Task]:
        return [t for t in self.tasks if t.owner_id == person_id]

    def available(self, person: Person) -> float:
        return max(0.0, person.week_hours - sum(a.hours for a in self.away if a.person_id == person.person_id))

    def planned(self, person: Person) -> float:
        return sum(t.hours for t in self.tasks_of(person.person_id))


class Check(BaseModel):
    """One rule, and whether the proposed change passes it."""

    rule: str
    passed: bool
    detail: str


class Decision(BaseModel):
    """The rules engine's answer to one proposed change."""

    allowed: bool
    outcome: str  # allowed or blocked
    rule: str
    reason: str
    checks: list[Check] = Field(default_factory=list)


class Match(BaseModel):
    person_id: str
    name: str
    team: str
    office: str
    can_take_hours: float
    skill_level: int
    shared_hours: float
    percent_before: int
    percent_after: int
    score: int


class Move(BaseModel):
    """One suggested change. It moves nothing until a person approves it."""

    kind: str  # "move" from an overloaded person, or "staff" for a new request
    task_id: str
    task: str
    skill: str
    hours: float
    from_id: str | None = None
    from_name: str | None = None
    from_percent_before: int | None = None
    from_percent_after: int | None = None
    to_id: str
    to_name: str
    to_percent_before: int
    to_percent_after: int
    skill_level: int
    shared_hours: float
    score: int


class Gap(BaseModel):
    """Work that nobody has room or skill for."""

    skill: str
    short_hours: float
    over_full_week_hours: float
    waiting_request_hours: float
    detail: str


class Leg(BaseModel):
    """One person's part of a handoff. Hours count from midnight UTC on Monday."""

    person_id: str
    name: str
    office: str
    hours: float
    starts: float
    ends: float
    when: str
    handover: str


class Handoff(BaseModel):
    task_id: str
    task: str
    skill: str
    owner_id: str
    owner: str
    total_hours: float
    one_person_elapsed_hours: float
    handoff_elapsed_hours: float
    legs: list[Leg]


class Plan(BaseModel):
    handoffs: list[Handoff]
    moves: list[Move]
    gaps: list[Gap]


class Proposal(BaseModel):
    key: str
    kind: str  # move, staff, handoff, temporary_help or later_start
    status: str  # pending, approved, dismissed or blocked
    task_id: str
    task: str
    skill: str
    hours: float
    from_id: str | None = None
    from_name: str | None = None
    to_id: str | None = None
    to_name: str | None = None
    score: int | None = None
    title: str
    detail: str
    note: str
    url: str | None = None
    handoff: Handoff | None = None
    created_at: datetime


class HelpRequest(BaseModel):
    key: str
    status: str = "open"  # open or solved
    scope: str
    raised_by: str
    title: str
    message: str
    created_at: datetime
