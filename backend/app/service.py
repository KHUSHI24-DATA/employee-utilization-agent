"""Planning service: gathers fresh facts through the connectors and applies the rules.

The agent can only propose. Work moves in `approve`, which only a person's click reaches, and which checks
every rule again on fresh facts.
"""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.connectors.base import CalendarConnector, ConnectorError, PeopleConnector, ProjectConnector
from app.domain import rules
from app.domain.models import Check, Decision, Facts, Handoff, HelpRequest, Person, Proposal, Task, TimeAway
from app.mocks import seed
from app.records import Records

AGENT = "Planning agent"
MANAGER = "Resource manager"
MAX_NOTE = 700
LINK = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)


class ActionResult(BaseModel):
    decision: Decision
    proposal: Proposal | None = None


def clean_text(text: str) -> str:
    """Tidy text the AI wrote before it is stored: no links, no mentions, not too long."""
    text = "\n".join(" ".join(line.split()) for line in LINK.sub("", text or "").replace("@", "").splitlines())
    text = text.strip()
    if len(text) > MAX_NOTE:
        cut = text.rfind(". ", 0, MAX_NOTE)
        text = text[: cut + 1] if cut > 0 else text[:MAX_NOTE]
    return text


def seed_facts() -> Facts:
    """The week before anyone changed it, for the before and after comparison."""
    people = [
        Person(person_id=p[0], name=p[1], title=p[2], team=p[3], office=p[4], main_skill=p[5], skills=p[6], week_hours=p[7])
        for p in seed.PEOPLE
    ]
    keys = ("task_id", "name", "skill", "level", "hours", "owner_id", "urgent", "fixed")
    tasks = [Task(**dict(zip(keys, row, strict=True))) for row in seed.TASKS]
    return Facts(people=people, away=[TimeAway(person_id=p, hours=h) for p, h in seed.AWAY], tasks=tasks)


def metrics(facts: Facts) -> dict[str, Any]:
    states = [rules.state_of(facts, p) for p in facts.people]
    available = sum(facts.available(p) for p in facts.people)
    return {
        "people": len(facts.people),
        "percent_used": round(sum(facts.planned(p) for p in facts.people) / available * 100) if available else 0,
        "overloaded": states.count("overloaded"),
        "has_room": states.count("has_room"),
        "highest_percent": max(rules.percent(facts, p) for p in facts.people),
        "free_hours_to_limit": int(sum(rules.room(facts, p) for p in facts.people)),
        "requests_waiting": sum(t.owner_id is None for t in facts.tasks),
    }


def person_row(facts: Facts, person: Person, tasks: bool = True) -> dict[str, Any]:
    planned, available = facts.planned(person), facts.available(person)
    row: dict[str, Any] = {
        "person_id": person.person_id,
        "name": person.name,
        "title": person.title,
        "team": person.team,
        "office": person.office,
        "skills": person.skills,
        "planned_hours": planned,
        "available_hours": available,
        "away_hours": person.week_hours - available,
        "percent": rules.percent(facts, person),
        "state": rules.state_of(facts, person),
        "hours_over": rules.over_by(facts, person),
        "hours_free_to_limit": round(rules.room(facts, person), 1),
    }
    if tasks:
        row["tasks"] = [task_row(t) for t in facts.tasks_of(person.person_id)]
    return row


def task_row(task: Task) -> dict[str, Any]:
    return task.model_dump(exclude={"owner_id"} if task.url else {"owner_id", "url"})


def skill_table(facts: Facts) -> list[dict[str, Any]]:
    skills = list(dict.fromkeys([p.main_skill for p in facts.people] + [t.skill for t in facts.tasks]))
    rows = []
    for skill in skills:
        needed = sum(t.hours for t in facts.tasks if t.skill == skill)
        available = sum(facts.available(p) for p in facts.people if p.main_skill == skill)
        if available:  # a skill nobody has as their main one is covered by people counted elsewhere
            rows.append({"skill": skill, "needed_hours": needed, "available_hours": available})
    return rows


class PlanningService:
    def __init__(
        self,
        people: PeopleConnector,
        calendar: CalendarConnector,
        projects: ProjectConnector,
        records: Records,
        now: Callable[[], datetime],
    ) -> None:
        self._people = people
        self._calendar = calendar
        self._projects = projects
        self.records = records
        self.now = now
        self._writes = asyncio.Lock()
        self.before = metrics(seed_facts())
        self.tasks_from = "practice data"

    # Reading

    async def facts(self) -> Facts:
        """Read all three systems now. If one does not answer, there are no facts to plan with."""
        people, away, tasks = await asyncio.gather(self._people.list_people(), self._calendar.list_away(), self._projects.list_tasks())
        return Facts(people=people, away=away, tasks=tasks)

    def pending(self) -> list[Proposal]:
        return self.records.proposals("pending")

    async def ahead(self) -> Facts:
        """Fresh facts with everything that waits for approval already placed, so nothing is suggested twice."""
        return rules.with_pending(await self.facts(), self.pending())

    @staticmethod
    def find_person(facts: Facts, name: str) -> Person:
        wanted = (name or "").strip().lower()
        for test in (
            lambda p: wanted in (p.person_id.lower(), p.name.lower()),
            lambda p: wanted == p.name.lower().split()[0],
        ):
            found = [p for p in facts.people if test(p)]
            if len(found) == 1:
                return found[0]
        raise ValueError(f"No single person matches {name!r}. Use the full name.")

    @staticmethod
    def find_task(facts: Facts, name: str) -> Task:
        wanted = (name or "").strip().lower()
        found = [t for t in facts.tasks if wanted == t.task_id.lower()] or [t for t in facts.tasks if wanted == t.name.lower()]
        if not found:
            raise ValueError(f"No task is called {name!r}. Use the exact task name.")
        return next((t for t in found if not t.moved), found[0])

    async def snapshot(self, view: str, scope: str) -> dict[str, Any]:
        """What one view may see. The server decides this, not the screen."""
        result: dict[str, Any] = {"now": self.now().isoformat(), "problem": None, "help": [], "proposals": []}
        try:
            facts = await self.facts()
        except ConnectorError as error:
            result["problem"] = f"{error}. The workload cannot be confirmed right now."
            return result
        rows = [person_row(facts, p) for p in facts.people]
        if view == "member":
            result["people"] = [r for r in rows if r["person_id"] == scope]
            result["handovers"] = self.handovers(scope)
            result["help"] = [h.model_dump(mode="json") for h in self.records.help() if h.scope == scope]
            return result
        if view == "lead":
            result["people"] = [r for r in rows if r["team"] == scope]
            result["teams"] = self._teams(facts, scope)
            result["help"] = [h.model_dump(mode="json") for h in self.help_for(facts, scope)]
            members = {r["person_id"] for r in result["people"]}
            result["proposals"] = [
                p.model_dump(mode="json") for p in self.records.proposals()
                if {p.from_id, p.to_id} & members or (p.handoff and {x.person_id for x in p.handoff.legs} & members)
            ]  # fmt: skip
            return result
        ahead = rules.with_pending(facts, self.pending())
        urgent = next((t for t in facts.tasks if t.urgent and t.owner_id), None)
        plan = rules.plan_handoff(facts, urgent) if urgent else None
        done = next((p.handoff for p in self.records.proposals("approved") if p.handoff), None)
        plan = next((p.handoff for p in self.pending() if p.handoff), plan)
        result |= {
            "people": rows,
            "teams": self._teams(facts, None),
            "requests": [task_row(t) for t in facts.tasks if t.owner_id is None],
            "skills": skill_table(facts),
            "gaps": [g.model_dump() for g in rules.recommend(ahead).gaps],
            "tasks_from": self.tasks_from,
            "before": self.before,
            "current": metrics(facts),
            "handoff": (done or plan).model_dump() if (done or plan) else None,
            "handoff_approved": done is not None,
            "proposals": [p.model_dump(mode="json") for p in self.records.proposals()],
            "help": [h.model_dump(mode="json") for h in self.records.help()],
        }
        return result

    @staticmethod
    def _teams(facts: Facts, only: str | None) -> list[dict[str, Any]]:
        rows = []
        for team in dict.fromkeys(p.team for p in facts.people):
            if only and team != only:
                continue
            members = [p for p in facts.people if p.team == team]
            available = sum(facts.available(p) for p in members)
            planned = sum(facts.planned(p) for p in members)
            rows.append({"team": team, "people": len(members), "planned_hours": planned, "available_hours": available,
                         "percent": round(planned / available * 100) if available else 0})  # fmt: skip
        return rows

    def handovers(self, person_id: str) -> list[dict[str, Any]]:
        """Approved handoffs this person is part of, with the note written for them."""
        found = []
        for proposal in self.records.proposals("approved"):
            legs = proposal.handoff.legs if proposal.handoff else []
            for index, leg in enumerate(legs):
                if leg.person_id == person_id:
                    found.append({"key": proposal.key, "task": proposal.task, "hours": leg.hours, "when": leg.when,
                                  "handover": leg.handover, "note": proposal.note,
                                  "receives_from": legs[index - 1].name if index else None,
                                  "hands_over_to": legs[index + 1].name if index + 1 < len(legs) else None})  # fmt: skip
        return found

    async def name_of(self, person_id: str) -> str:
        """The person's name, or the ID while the people system is down."""
        try:
            return next((p.name for p in await self._people.list_people() if p.person_id == person_id), person_id)
        except ConnectorError:
            return person_id

    # Proposing. Nothing below this line moves work until `approve`.

    def _log_decision(self, scope: str, title: str, decision: Decision, reference: str | None = None) -> None:
        self.records.log(
            scope=scope,
            actor="Rules engine",
            kind="decision",
            title=title,
            detail=decision.reason,
            outcome="proposed" if decision.allowed else decision.outcome,
            rule=decision.rule,
            reference=reference,
        )

    @staticmethod
    def _effect(facts: Facts, person: Person, hours: float) -> str:
        after = round((facts.planned(person) + hours) / facts.available(person) * 100) if facts.available(person) else 0
        return f"{person.name} goes from {rules.percent(facts, person)}% to {after}%."

    async def propose_change(self, scope: str, task_name: str, person_name: str, hours: float, reason: str = "") -> ActionResult:
        async with self._writes:
            facts = await self.facts()
            task, person = self.find_task(facts, task_name), self.find_person(facts, person_name)
            owner, pending = facts.person(task.owner_id), self.pending()
            decision = rules.decide_move(facts, task, person, hours, pending, None if scope == "all" else scope)
            title = f"Change proposed: {rules.number(hours)} hours of {task.name} to {person.name}"
            proposal = None
            if decision.allowed:
                # Count what already waits for approval, so the figures match the plan.
                ahead = rules.with_pending(facts, pending)
                match = next((m for m in rules.find_matches(ahead, task, hours, owner) if m.person_id == person.person_id), None)
                detail = self._effect(ahead, person, hours)
                if owner:
                    detail = f"{self._effect(ahead, owner, -hours)} {detail}"
                    if not rules.shared_hours(owner.office, person.office):
                        detail += " They share no office hours, so a written handover is needed."
                proposal = self.records.add_proposal(
                    kind="move" if owner else "staff",
                    task_id=task.task_id,
                    task=task.name,
                    skill=task.skill,
                    hours=hours,
                    from_id=owner.person_id if owner else None,
                    from_name=owner.name if owner else None,
                    to_id=person.person_id,
                    to_name=person.name,
                    score=match.score if match else None,
                    title=(f"Move {rules.number(hours)} h of {task.name} from {owner.name} to {person.name}" if owner
                           else f"Give {task.name} ({rules.number(hours)} h) to {person.name}"),
                    detail=detail,
                    note=clean_text(reason),
                    url=task.url,
                )  # fmt: skip
            self._log_decision(scope, title, decision, proposal.key if proposal else None)
            return ActionResult(decision=decision, proposal=proposal)

    async def handoff_plan(self, task_name: str) -> tuple[Handoff | None, Task]:
        facts = await self.facts()
        task = self.find_task(facts, task_name)
        return rules.plan_handoff(rules.with_pending(facts, self.pending()), task), task

    async def propose_handoff(self, scope: str, task_name: str, note: str) -> ActionResult:
        async with self._writes:
            facts, pending = await self.facts(), self.pending()
            task = self.find_task(facts, task_name)
            handoff = rules.plan_handoff(rules.with_pending(facts, pending), task)
            title = f"Handoff proposed: {task.name}"
            if handoff is None:
                reason = f"Nobody in another office has the skill and the time for {task.name}."
                check = Check(rule="GAP-09", passed=False, detail=reason)
                decision = Decision(allowed=False, outcome="blocked", rule="GAP-09", reason=reason, checks=[check])
                self._log_decision(scope, title, decision)
                return ActionResult(decision=decision)
            decision = rules.decide_handoff(facts, handoff, pending)
            proposal = None
            if decision.allowed:
                # The AI writes the note. Code adds the schedule, so it never depends on the AI's wording.
                schedule = "\n".join(
                    f"{leg.name}, {leg.office}: {rules.number(leg.hours)} h, {leg.when}. {leg.handover}" for leg in handoff.legs
                )
                proposal = self.records.add_proposal(
                    kind="handoff",
                    task_id=task.task_id,
                    task=task.name,
                    skill=task.skill,
                    hours=task.hours,
                    from_id=handoff.owner_id,
                    from_name=handoff.owner,
                    title=f"Hand off {task.name} across {len({leg.office for leg in handoff.legs})} offices",
                    detail=f"Finishes in {rules.number(handoff.handoff_elapsed_hours)} hours instead of "
                    f"{rules.number(handoff.one_person_elapsed_hours)}.",
                    url=task.url,
                    note=f"{clean_text(note)}\n\nVerified schedule\n{schedule}".strip(),
                    handoff=handoff,
                )
            self._log_decision(scope, title, decision, proposal.key if proposal else None)
            return ActionResult(decision=decision, proposal=proposal)

    async def propose_gap_fix(self, scope: str, option: str, skill: str, task_name: str, reason: str) -> ActionResult:
        """Two ways to close a gap that no move can: temporary help, or a later start for a new request."""
        async with self._writes:
            facts, pending = await self.facts(), self.pending()
            task = None
            if option == "later_start":
                task = self.find_task(facts, task_name)
                decision = rules.decide_later_start(facts, task, pending)
                title = f"Start {task.name} next week"
                detail = f"{rules.number(task.hours)} hours of {task.skill} work leave this week's plan."
                skill, hours = task.skill, task.hours
            else:
                if skill not in seed.CONTRACTORS:
                    raise ValueError(f"Choose one of these skills: {', '.join(seed.CONTRACTORS)}")
                decision = rules.decide_temporary_help(facts, skill, pending)
                gap = next((g for g in rules.recommend(rules.with_pending(facts, pending)).gaps if g.skill == skill), None)
                hours = gap.short_hours if gap else 0
                title = f"Bring in temporary {skill} help for {rules.number(hours)} hours"
                detail = "Finance approves the budget first. In this simulation the person joins at once, with no work yet."
            proposal = None
            if decision.allowed:
                proposal = self.records.add_proposal(
                    kind=option, task_id=task.task_id if task else "", task=task.name if task else "Temporary help",
                    skill=skill, hours=hours, title=title, detail=detail, note=clean_text(reason),
                    url=task.url if task else None,
                )  # fmt: skip
            self._log_decision(scope, title, decision, proposal.key if proposal else None)
            return ActionResult(decision=decision, proposal=proposal)

    # A person decides

    def help_for(self, facts: Facts, scope: str) -> list[HelpRequest]:
        """The manager sees every request. A lead sees their own and those of their team members."""
        if scope == "all":
            return self.records.help()
        allowed = {scope, *(p.person_id for p in facts.people if p.team == scope)}
        return [h for h in self.records.help() if h.scope in allowed]

    async def solve_help(self, scope: str, key: str) -> HelpRequest:
        """Called only by the Mark as solved button."""
        request = next((h for h in self.help_for(await self.facts(), scope) if h.key == key), None)
        if request is None or request.scope == scope:
            raise ValueError("Only the person who received this request can close it.")
        request = self.records.solve_help(key)
        actor = MANAGER if scope == "all" else f"{scope} lead"
        self.records.log(scope=scope, actor=actor, kind="request", title=f"Help request solved: {request.title}",
                         detail=f"Raised by {request.raised_by}.", outcome="solved", reference=key)  # fmt: skip
        return request

    async def approve(self, key: str) -> ActionResult:
        """Called only by the Approve button. The rules run again, because the week may have changed since."""
        async with self._writes:
            proposal = self.records.proposal(key)
            if proposal is None or proposal.status != "pending":
                raise ValueError("This change is no longer waiting for approval.")
            facts = await self.facts()
            if proposal.kind == "temporary_help":
                decision = rules.decide_temporary_help(facts, proposal.skill)
                return await self._finish(proposal, decision, lambda: self._people.add_contractor(proposal.skill))
            task = facts.task(proposal.task_id)
            if task is None:
                raise ValueError("This task no longer exists.")
            comment = f"Approved by the resource manager ({key}). {proposal.title}.\n{proposal.detail}\n{proposal.note}".strip()
            if proposal.kind == "later_start":
                decision = rules.decide_later_start(facts, task)
                return await self._finish(proposal, decision, lambda: self._projects.start_next_week(task, comment))
            if proposal.handoff:
                # Approvals happen one at a time, so what else is waiting does not count yet.
                decision = rules.decide_handoff(facts, proposal.handoff)
                parts = [(leg.person_id, leg.hours) for leg in proposal.handoff.legs]
            else:
                person = facts.person(proposal.to_id)
                if person is None:
                    raise ValueError("This person is no longer on the team.")
                decision = rules.decide_move(facts, task, person, proposal.hours)
                parts = [(person.person_id, proposal.hours)]
                if task.owner_id and task.hours > proposal.hours:
                    parts.append((task.owner_id, task.hours - proposal.hours))
                elif task.hours != proposal.hours:
                    decision = decision.model_copy(update={"allowed": False, "outcome": "blocked", "rule": "HRS-06",
                                                           "reason": "The task has changed since this was proposed."})  # fmt: skip
            if task.owner_id != proposal.from_id:
                reason = "The task has a different owner since this was proposed."
                decision = decision.model_copy(update={"allowed": False, "outcome": "blocked", "rule": "HRS-06", "reason": reason})
            return await self._finish(proposal, decision, lambda: self._projects.split(task, parts, comment))

    async def _finish(self, proposal: Proposal, decision: Decision, change: Callable[[], Awaitable[Any]]) -> ActionResult:
        """Make the change if the rules still allow it, and record what happened either way."""
        key = proposal.key
        if not decision.allowed:
            proposal = self.records.set_status(key, "blocked")
            self._log_decision("all", f"Approval stopped: {proposal.title}", decision, key)
            return ActionResult(decision=decision, proposal=proposal)
        await change()
        proposal = self.records.set_status(key, "approved")
        self.records.log(scope="all", actor=MANAGER, kind="change", title=f"Approved: {proposal.title}",
                         detail=proposal.detail, outcome="changed", rule="APR-08", reference=key)  # fmt: skip
        return ActionResult(decision=decision, proposal=proposal)

    async def dismiss(self, key: str) -> Proposal:
        async with self._writes:
            proposal = self.records.proposal(key)
            if proposal is None or proposal.status != "pending":
                raise ValueError("This change is no longer waiting for approval.")
            proposal = self.records.set_status(key, "dismissed")
            self.records.log(scope="all", actor=MANAGER, kind="change", title=f"Dismissed: {proposal.title}",
                             detail="Nothing was moved.", outcome="no_action", reference=key)  # fmt: skip
            return proposal

    async def request_help(self, view: str, scope: str, topic: str, message: str) -> HelpRequest:
        """Send a question to a person. This changes no plan."""
        if view == "lead":
            raised_by, to = f"{scope} lead", MANAGER.lower()
        else:
            person = self.find_person(await self.facts(), scope)
            raised_by, to = person.name, f"{person.team} lead"
        title = clean_text(topic)[:90] or "Help with workload"
        request = self.records.add_help(
            one_open=view == "member", scope=scope, raised_by=raised_by, title=title, message=clean_text(message)
        )
        self.records.log(scope=scope, actor=raised_by, kind="request", title=f"Help requested: {title}",
                         detail=f"Sent to the {to}. No work was moved.", outcome="submitted", reference=request.key)  # fmt: skip
        return request
