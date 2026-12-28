"""Fixed planning rules. Pure functions: facts in, decision out. No AI and no I/O."""

from collections.abc import Iterable

from app.domain.models import (
    Check,
    Decision,
    Facts,
    Gap,
    Handoff,
    Leg,
    Match,
    Move,
    Person,
    Plan,
    Proposal,
    Task,
)

PLANNING_LIMIT = 0.90  # nobody is planned above this share of their available hours
UNDERUSED = 0.50
SMALLEST_MOVE = 4  # hours. Smaller pieces cost more to hand over than they save
FULL_DAY = 8
# Office hours in UTC. Winter time.
OFFICES = {"Chicago": (15.0, 23.0), "London": (9.0, 17.0), "Bengaluru": (3.5, 11.5)}
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# What each rule means, for the Guides and rules page. The checks themselves are in the functions below and in the service.
RULES = (
    ("CAP-01", "Planning limit", "Nobody is planned above 90% of their available hours."),
    ("SKL-02", "Right skill", "The person must have the skill level that the task needs."),
    ("OWN-04", "Own team only", "A team lead can move work only inside their own team."),
    ("APR-08", "A person decides", "Nothing moves until the resource manager approves it."),
    ("URG-07", "Urgent work", "Urgent work that has an owner needs a handoff plan, not a simple move."),
    ("FIX-03", "Work that stays", "Work tied to one person, such as on call cover, does not move. Only new requests can start later."),
    ("DUP-05", "One change at a time", "A task can have only one change waiting for approval."),
    ("HRS-06", "Hours must match", "A change cannot move more hours than the task has, or use old hours."),
    ("GAP-09", "Real gaps only", "Temporary help is allowed only when nobody on the teams has the skill and the time."),
    ("DATA-02", "Every system must answer", "If a system does not respond, nothing is proposed or approved."),
    ("PRV-01", "Private by view", "A lead sees one team. A team member sees only their own week."),
)


def number(value: float) -> str:
    return f"{value:g}"


def percent(facts: Facts, person: Person) -> int:
    available = facts.available(person)
    planned = facts.planned(person)
    if available <= 0:
        return 100 if planned else 0
    return round(planned / available * 100)


def room(facts: Facts, person: Person) -> float:
    """Hours that can still be planned before the limit."""
    return max(0.0, facts.available(person) * PLANNING_LIMIT - facts.planned(person))


def over_by(facts: Facts, person: Person) -> float:
    return max(0.0, facts.planned(person) - facts.available(person))


def state_of(facts: Facts, person: Person) -> str:
    if over_by(facts, person) > 0:
        return "overloaded"
    if facts.available(person) > 0 and facts.planned(person) < facts.available(person) * UNDERUSED:
        return "has_room"
    return "balanced"


def shared_hours(a: str, b: str) -> float:
    (a1, a2), (b1, b2) = OFFICES[a], OFFICES[b]
    return max(0.0, min(a2, b2) - max(a1, b1))


def clock(hour: float) -> str:
    """Hours since Monday 00:00 UTC, as a day and time."""
    day, rest = divmod(hour, 24)
    return f"{DAYS[int(day) % 7]} {int(rest):02d}:{round(rest % 1 * 60):02d} UTC"


def _apply(facts: Facts, task_id: str, to_id: str, hours: float) -> None:
    """Change a private copy of the facts, so later suggestions see earlier ones."""
    task = facts.task(task_id)
    assert task is not None
    if hours >= task.hours:
        task.owner_id = to_id
    else:
        task.hours -= hours
        part = task.model_copy(update={"task_id": f"{task_id}+{to_id}", "owner_id": to_id, "hours": hours})
        facts.tasks.append(part)


def _apply_handoff(facts: Facts, handoff: Handoff) -> None:
    task = facts.task(handoff.task_id)
    if task is None:
        return
    task.urgent = False
    for leg in handoff.legs:
        if leg.person_id != handoff.owner_id:
            _apply(facts, handoff.task_id, leg.person_id, leg.hours)


def with_pending(facts: Facts, pending: Iterable[Proposal]) -> Facts:
    """The week as it would look if everything waiting for approval were approved."""
    ahead = facts.model_copy(deep=True)
    for proposal in pending:
        task = ahead.task(proposal.task_id)
        if task is None:
            continue
        if proposal.kind == "later_start":
            ahead.tasks.remove(task)
            continue
        if proposal.handoff:
            _apply_handoff(ahead, proposal.handoff)
        elif proposal.to_id:
            _apply(ahead, proposal.task_id, proposal.to_id, min(proposal.hours, task.hours))
    return ahead


def find_matches(facts: Facts, task: Task, need: float, giver: Person | None) -> list[Match]:
    """Rank the people who could take some of this work. Out of 100: 40 for how much of it they can take,
    30 for skill, 15 for working hours shared with the giver and 15 for free time left afterwards."""
    matches = []
    wanted = min(need, task.hours)
    if wanted <= 0:
        return []
    for person in facts.people:
        level = person.skills.get(task.skill, 0)
        if (giver and person.person_id == giver.person_id) or level < task.level:
            continue
        free = room(facts, person)
        hours = min(wanted, float(int(free)))
        if hours < min(SMALLEST_MOVE, wanted):
            continue
        shared = shared_hours(giver.office, person.office) if giver else float(FULL_DAY)
        before, available = facts.planned(person), facts.available(person)
        limit = available * PLANNING_LIMIT
        score = 40 * hours / wanted + 10 * level + 15 * shared / FULL_DAY + 15 * max(0.0, free - hours) / limit
        matches.append(
            Match(
                person_id=person.person_id,
                name=person.name,
                team=person.team,
                office=person.office,
                can_take_hours=hours,
                skill_level=level,
                shared_hours=shared if giver else 0,
                percent_before=round(before / available * 100),
                percent_after=round((before + hours) / available * 100),
                score=round(score),
            )
        )
    return sorted(matches, key=lambda m: (-m.score, m.name))


def _move(facts: Facts, kind: str, task: Task, match: Match, giver: Person | None) -> Move:
    before = percent(facts, giver) if giver else None
    after = None
    if giver:
        after = round((facts.planned(giver) - match.can_take_hours) / facts.available(giver) * 100)
    return Move(
        kind=kind,
        task_id=task.task_id,
        task=task.name,
        skill=task.skill,
        hours=match.can_take_hours,
        from_id=giver.person_id if giver else None,
        from_name=giver.name if giver else None,
        from_percent_before=before,
        from_percent_after=after,
        to_id=match.person_id,
        to_name=match.name,
        to_percent_before=match.percent_before,
        to_percent_after=match.percent_after,
        skill_level=match.skill_level,
        shared_hours=match.shared_hours,
        score=match.score,
    )


def recommend(facts: Facts) -> Plan:
    """Share urgent work across offices, take work off overloaded people, then place new requests.
    What is left over is a gap."""
    ahead = facts.model_copy(deep=True)
    handoffs = []
    for task in [t for t in ahead.tasks if t.urgent and t.owner_id]:
        if handoff := plan_handoff(ahead, task):
            handoffs.append(handoff)
            _apply_handoff(ahead, handoff)
    moves: list[Move] = []
    for giver in sorted(ahead.people, key=lambda p: -percent(ahead, p)):
        while (need := over_by(ahead, giver)) > 0 and ahead.available(giver) > 0:
            options = [
                (match, task)
                for task in ahead.tasks_of(giver.person_id)
                if not (task.fixed or task.urgent or task.moved)
                for match in find_matches(ahead, task, need, giver)
            ]
            if not options:
                break
            match, task = max(options, key=lambda o: (o[0].score, -o[1].hours, o[0].name))
            moves.append(_move(ahead, "move", task, match, giver))
            _apply(ahead, task.task_id, match.person_id, match.can_take_hours)
    for task in [t for t in ahead.tasks if t.owner_id is None]:
        whole = [m for m in find_matches(ahead, task, task.hours, None) if m.can_take_hours == task.hours]
        if whole:
            moves.append(_move(ahead, "staff", task, whole[0], None))
            _apply(ahead, task.task_id, whole[0].person_id, task.hours)
    return Plan(handoffs=handoffs, moves=moves, gaps=_gaps(ahead))


def _gaps(ahead: Facts) -> list[Gap]:
    over: dict[str, float] = {}
    waiting: dict[str, float] = {}
    for person in ahead.people:
        urgent = any(t.urgent for t in ahead.tasks_of(person.person_id))
        # Urgent work is shared by a handoff, so it is not a missing skill.
        if (extra := over_by(ahead, person)) > 0 and not urgent:
            over[person.main_skill] = over.get(person.main_skill, 0) + extra
    for task in ahead.tasks:
        if task.owner_id is None:
            waiting[task.skill] = waiting.get(task.skill, 0) + task.hours
    gaps = []
    for skill in sorted({*over, *waiting}):
        a, b = over.get(skill, 0), waiting.get(skill, 0)
        parts = []
        if a:
            parts.append(f"{number(a)} hours over a full week")
        if b:
            parts.append(f"{number(b)} hours of new requests nobody can take")
        gaps.append(
            Gap(
                skill=skill,
                short_hours=a + b,
                over_full_week_hours=a,
                waiting_request_hours=b,
                detail=f"{skill} is short by {number(a + b)} hours: {' and '.join(parts)}.",
            )
        )
    return gaps


def decide_move(
    facts: Facts, task: Task, person: Person, hours: float, pending: Iterable[Proposal] = (), team: str | None = None
) -> Decision:
    """Check one proposed change. `team` is set when a team lead asks, who may only move work inside their team."""
    checks: list[Check] = []

    def check(rule: str, passed: bool, detail: str) -> None:
        checks.append(Check(rule=rule, passed=passed, detail=detail))

    owner = facts.person(task.owner_id)
    waiting = [p for p in pending if p.status == "pending"]
    if team is not None:
        inside = person.team == team and owner is not None and owner.team == team
        check("OWN-04", inside, "Both people are in your team." if inside else
              "A team lead can only move work inside their own team. Ask the resource manager for help.")  # fmt: skip
    if team is not None and not checks[0].passed:
        return _decision(checks)  # stop here: the other checks would show another team's skills and hours
    check("FIX-03", not task.fixed, f"{task.name} {'must stay with its owner' if task.fixed else 'can be moved'}.")
    check("URG-07", not (task.urgent and owner is not None),
          f"{task.name} is urgent, so it needs a handoff plan and not a simple move." if task.urgent and owner
          else "It does not need a handoff plan.")  # fmt: skip
    duplicate = next((p for p in waiting if p.task_id == task.task_id), None)
    check("DUP-05", duplicate is None,
          f"{duplicate.key} for {task.name} already waits for approval." if duplicate
          else "No other change for this task is waiting.")  # fmt: skip
    fits = 0 < hours <= task.hours and task.owner_id != person.person_id
    check("HRS-06", fits, f"{number(hours)} of {number(task.hours)} hours would move." if fits else
          f"{task.name} has {number(task.hours)} hours, and {person.name} "
          f"{'already owns it' if task.owner_id == person.person_id else 'cannot take ' + number(hours)}.")  # fmt: skip
    level = person.skills.get(task.skill, 0)
    check("SKL-02", level >= task.level,
          f"{person.name} has {task.skill} level {level}. The task needs level {task.level}.")  # fmt: skip
    # Count what is already waiting for this person, so two approvals together cannot overload them.
    incoming = sum(p.hours for p in waiting if p.to_id == person.person_id and not p.handoff)
    incoming += sum(
        leg.hours for p in waiting if p.handoff for leg in p.handoff.legs
        if leg.person_id == person.person_id and p.handoff.owner_id != person.person_id
    )  # fmt: skip
    available, limit = facts.available(person), facts.available(person) * PLANNING_LIMIT
    after = facts.planned(person) + incoming + hours
    share = round(after / available * 100) if available else 100
    check("CAP-01", available > 0 and after <= limit + 1e-9,
          f"{person.name} would be at {share}% of {number(available)} available hours. The limit is 90%.")  # fmt: skip
    return _decision(checks)


def _decision(checks: list[Check]) -> Decision:
    failed = next((c for c in checks if not c.passed), None)
    if failed:
        return Decision(allowed=False, outcome="blocked", rule=failed.rule, reason=failed.detail, checks=checks)
    return Decision(
        allowed=True,
        outcome="allowed",
        rule="APR-08",
        reason="Every rule passed. A person must approve it before anything moves.",
        checks=checks,
    )


def plan_handoff(facts: Facts, task: Task) -> Handoff | None:
    """Pass urgent work from office to office as each day starts. None if nobody else can help."""
    owner = facts.person(task.owner_id)
    if owner is None:
        return None
    opens = OFFICES[owner.office][0]
    parts: list[tuple[Person, float, float]] = []
    left, now = task.hours, opens
    first = min(FULL_DAY, left)
    parts.append((owner, now, first))
    left, now = left - first, now + first
    for office in sorted((o for o in OFFICES if o != owner.office), key=lambda o: OFFICES[o][0]):
        start, end = OFFICES[office][0] + 24, OFFICES[office][1] + 24
        able = [p for p in facts.people if p.office == office and p.skills.get(task.skill, 0) >= task.level]
        if left <= 0 or not able:
            continue
        person = max(able, key=lambda p: (room(facts, p), p.name))
        begins = max(now, start)
        hours = float(int(min(left, end - begins, room(facts, person))))
        if hours <= 0:
            continue
        parts.append((person, begins, hours))
        left, now = left - hours, begins + hours
    if len(parts) == 1:
        return None
    day = 1
    while left > 0:  # anything still open goes back to the owner on the next days
        begins = max(now, opens + 24 * day)
        hours = min(FULL_DAY, left, OFFICES[owner.office][1] + 24 * day - begins)
        day += 1
        if hours <= 0:
            continue
        parts.append((owner, begins, hours))
        left, now = left - hours, begins + hours
    legs = []
    for i, (person, begins, hours) in enumerate(parts):
        if i + 1 == len(parts):
            handover = "Finishes the task."
        elif parts[i + 1][1] > begins + hours:
            wait = number(parts[i + 1][1] - begins - hours)
            handover = f"Leaves a written note for {parts[i + 1][0].name}, who starts {wait} hours later."
        else:
            handover = f"Hands over live to {parts[i + 1][0].name}."
        when = f"{clock(begins)} to {clock(begins + hours)}"
        legs.append(
            Leg(person_id=person.person_id, name=person.name, office=person.office, hours=hours, starts=begins,
                ends=begins + hours, when=when, handover=handover)
        )  # fmt: skip
    full_days = -(-task.hours // FULL_DAY) - 1
    alone = full_days * 24 + task.hours - full_days * FULL_DAY
    return Handoff(
        task_id=task.task_id,
        task=task.name,
        skill=task.skill,
        owner_id=owner.person_id,
        owner=owner.name,
        total_hours=task.hours,
        one_person_elapsed_hours=alone,
        handoff_elapsed_hours=now - opens,
        legs=legs,
    )


def decide_handoff(facts: Facts, handoff: Handoff, pending: Iterable[Proposal] = ()) -> Decision:
    checks: list[Check] = []
    task = facts.task(handoff.task_id)
    checks.append(Check(rule="HRS-06", passed=task is not None and task.owner_id == handoff.owner_id
                        and task.hours == handoff.total_hours, detail="The task still has the same owner and hours."
                        if task and task.owner_id == handoff.owner_id and task.hours == handoff.total_hours
                        else "The task has changed since this plan was made."))  # fmt: skip
    waiting = [p for p in pending if p.status == "pending"]
    duplicate = next((p for p in waiting if p.task_id == handoff.task_id), None)
    checks.append(Check(rule="DUP-05", passed=duplicate is None,
                        detail=f"{duplicate.key} already waits for approval." if duplicate
                        else "No other change for this task is waiting."))  # fmt: skip
    for person_id in dict.fromkeys(leg.person_id for leg in handoff.legs if leg.person_id != handoff.owner_id):
        person = facts.person(person_id)
        if person is None:
            checks.append(Check(rule="CAP-01", passed=False, detail="A person in the plan is no longer available."))
            continue
        extra = sum(leg.hours for leg in handoff.legs if leg.person_id == person_id)
        extra += sum(p.hours for p in waiting if p.to_id == person_id and not p.handoff)
        available = facts.available(person)
        after = facts.planned(person) + extra
        share = round(after / available * 100) if available else 100
        checks.append(Check(rule="SKL-02", passed=person.skills.get(handoff.skill, 0) >= (task.level if task else 1),
                            detail=f"{person.name} has {handoff.skill} level {person.skills.get(handoff.skill, 0)}."))  # fmt: skip
        checks.append(Check(rule="CAP-01", passed=available > 0 and after <= available * PLANNING_LIMIT + 1e-9,
                            detail=f"{person.name} would be at {share}% of {number(available)} available hours. "
                            "The limit is 90%."))  # fmt: skip
    return _decision(checks)


def decide_temporary_help(facts: Facts, skill: str, pending: Iterable[Proposal] = ()) -> Decision:
    """Temporary help costs money, so it is allowed only for a gap that nobody on the teams can fill."""
    waiting = [p for p in pending if p.status == "pending"]
    gap = next((g for g in recommend(with_pending(facts, waiting)).gaps if g.skill == skill), None)
    duplicate = next((p for p in waiting if p.kind == "temporary_help" and p.skill == skill), None)
    return _decision(
        [
            Check(
                rule="DUP-05",
                passed=duplicate is None,
                detail=f"{duplicate.key} already waits for approval." if duplicate else "No other request for this help is waiting.",
            ),
            Check(
                rule="GAP-09",
                passed=gap is not None,
                detail=gap.detail if gap else f"The teams can cover all {skill} work, so temporary help is not needed.",
            ),
        ]
    )


def decide_later_start(facts: Facts, task: Task, pending: Iterable[Proposal] = ()) -> Decision:
    """Only a request nobody has started can move to next week."""
    duplicate = next((p for p in pending if p.status == "pending" and p.task_id == task.task_id), None)
    return _decision(
        [
            Check(
                rule="FIX-03",
                passed=task.owner_id is None,
                detail=f"{task.name} has no owner yet, so it can start later."
                if task.owner_id is None
                else f"{task.name} already has an owner. Only new requests can move to next week.",
            ),
            Check(
                rule="DUP-05",
                passed=duplicate is None,
                detail=f"{duplicate.key} already waits for approval." if duplicate else "No other change for this task is waiting.",
            ),
        ]
    )
