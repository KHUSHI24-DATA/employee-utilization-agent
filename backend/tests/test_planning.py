"""The rules and the service: what may be suggested, proposed and approved."""

import pytest

from app.connectors.base import ConnectorError
from app.domain import rules
from app.scenario import ScenarioError
from app.service import metrics


async def percents(service) -> dict[str, int]:
    facts = await service.facts()
    return {p.name: rules.percent(facts, p) for p in facts.people}


async def test_a_healthy_total_hides_overloaded_people(container):
    figures = metrics(await container.service.facts())
    assert figures["percent_used"] == 76
    assert (figures["overloaded"], figures["has_room"], figures["requests_waiting"]) == (3, 4, 3)


async def test_plan_never_breaks_a_limit_and_reports_the_gap(container):
    facts = await container.service.facts()
    plan = rules.recommend(facts)
    assert [h.task for h in plan.handoffs] == ["Month end load fix"]
    assert [(m.task, m.hours, m.to_name) for m in plan.moves] == [
        ("Ad hoc requests", 8, "Meera Joshi"),
        ("New KPI dashboard", 12, "Meera Joshi"),
        ("Test automation setup", 16, "Kavya Menon"),
    ]
    assert all(m.to_percent_after <= 90 for m in plan.moves)
    assert [(g.skill, g.short_hours) for g in plan.gaps] == [("Cloud", 34)]


async def test_handoff_stays_inside_office_hours_and_adds_up(container):
    handoff, _ = await container.service.handoff_plan("Month end load fix")
    assert (handoff.one_person_elapsed_hours, handoff.handoff_elapsed_hours) == (52, 24.5)
    assert sum(leg.hours for leg in handoff.legs) == handoff.total_hours == 20
    for leg in handoff.legs:
        opens, closes = rules.OFFICES[leg.office]
        assert opens <= leg.starts % 24 and leg.starts % 24 + leg.hours <= closes
    assert all(a.ends <= b.starts for a, b in zip(handoff.legs, handoff.legs[1:], strict=False))


@pytest.mark.parametrize(
    ("task", "person", "hours", "rule"),
    [
        ("Cloud cost review", "Sophie Bell", 10, "CAP-01"),
        ("Sales dashboard", "Owen Clarke", 8, "SKL-02"),
        ("Cloud security review", "Ananya Rao", 24, "SKL-02"),
        ("On call cover", "Sophie Bell", 2, "FIX-03"),
        ("Month end load fix", "Owen Clarke", 8, "URG-07"),
        ("Weekly report queries", "Elena Marsh", 4, "HRS-06"),
        ("Weekly report queries", "Owen Clarke", 99, "HRS-06"),
        ("Weekly report queries", "Owen Clarke", -4, "HRS-06"),
    ],
)
async def test_blocked_changes(container, task, person, hours, rule):
    result = await container.service.propose_change("all", task, person, hours)
    assert (result.decision.outcome, result.decision.rule) == ("blocked", rule)
    assert result.proposal is None and not container.service.pending()


async def test_nothing_moves_until_a_person_approves(container):
    service, before = container.service, await percents(container.service)
    result = await service.propose_change("all", "Ad hoc requests", "Meera Joshi", 8)
    assert result.proposal.status == "pending" and await percents(service) == before
    await service.approve(result.proposal.key)
    after = await percents(service)
    assert (after["Grace Lin"], after["Meera Joshi"]) == (100, 60)
    with pytest.raises(ValueError):
        await service.approve(result.proposal.key)


async def test_two_waiting_changes_cannot_overload_one_person(container):
    service = container.service
    assert (await service.propose_change("all", "Sales dashboard", "Meera Joshi", 12)).decision.allowed
    second = await service.propose_change("all", "New KPI dashboard", "Meera Joshi", 12)
    assert second.decision.rule == "CAP-01"
    again = await service.propose_change("all", "Sales dashboard", "Tom Hughes", 4)
    assert again.decision.rule == "DUP-05"


async def test_whole_plan_can_be_proposed_and_approved(container):
    service = container.service
    assert (await service.propose_handoff("all", "Month end load fix", "Hi Rahul, please continue.")).proposal
    for move in rules.recommend(await service.ahead()).moves:
        assert (await service.propose_change("all", move.task, move.to_name, move.hours)).proposal
    plan = rules.recommend(await service.ahead())
    assert not plan.moves and not plan.handoffs
    hours = sum(t.hours for t in (await service.facts()).tasks)
    for proposal in service.pending():
        assert (await service.approve(proposal.key)).decision.allowed
    facts = await service.facts()
    assert sum(t.hours for t in facts.tasks) == hours  # no hour is lost or invented
    figures = metrics(facts)
    assert (figures["overloaded"], figures["requests_waiting"]) == (1, 1)
    assert service.handovers("P-103")[0]["note"].startswith("Hi Rahul")


async def test_rules_run_again_at_approval(container):
    service = container.service
    key = (await service.propose_change("all", "Weekly report queries", "Owen Clarke", 12)).proposal.key
    container.scenario.run("time_off")
    before = await percents(service)
    result = await service.approve(key)
    assert (result.decision.rule, result.proposal.status) == ("CAP-01", "blocked")
    assert await percents(service) == before


@pytest.mark.parametrize("system", ["people", "calendar", "projects"])
async def test_no_plan_and_no_approval_without_every_system(container, system):
    service = container.service
    key = (await service.propose_change("all", "Ad hoc requests", "Meera Joshi", 8)).proposal.key
    container.outages.set(system, True)
    for call in (service.propose_change("all", "New KPI dashboard", "Meera Joshi", 12), service.approve(key)):
        with pytest.raises(ConnectorError):
            await call
    assert (await service.snapshot("manager", "all"))["problem"]
    container.outages.set(system, False)
    assert service.records.proposal(key).status == "pending"


async def test_story_events_change_the_plan(container):
    service = container.service
    container.scenario.run("contractor")
    plan = rules.recommend(await service.facts())
    assert not plan.gaps and ("Cloud security review", "Nina Park") in [(m.task, m.to_name) for m in plan.moves]
    container.scenario.reset()
    assert metrics(await service.facts()) == service.before


async def test_each_view_gets_only_its_own_people(container):
    service = container.service
    member = await service.snapshot("member", "P-101")
    assert [p["name"] for p in member["people"]] == ["Elena Marsh"] and "skills" not in member and "gaps" not in member
    lead = await service.snapshot("lead", "Quality")
    assert {p["team"] for p in lead["people"]} == {"Quality"} and "requests" not in lead


async def test_temporary_help_closes_a_real_gap_and_nothing_else(container):
    service = container.service
    assert (await service.propose_gap_fix("all", "temporary_help", "Testing", "", "")).decision.rule == "GAP-09"
    result = await service.propose_gap_fix("all", "temporary_help", "Cloud", "", "Nobody has room.")
    assert result.proposal.title == "Bring in temporary Cloud help for 34 hours" and len((await service.facts()).people) == 12
    assert (await service.propose_gap_fix("all", "temporary_help", "Cloud", "", "")).decision.rule == "DUP-05"
    await service.approve(result.proposal.key)
    plan = rules.recommend(await service.ahead())
    assert not plan.gaps and [m.hours for m in plan.moves if m.to_name == "Nina Park"] == [10, 24]
    with pytest.raises(ScenarioError):
        container.scenario.run("contractor")


async def test_a_new_request_can_start_next_week_but_started_work_cannot(container):
    service = container.service
    assert (await service.propose_gap_fix("all", "later_start", "", "Server migration", "")).decision.rule == "FIX-03"
    key = (await service.propose_gap_fix("all", "later_start", "", "Cloud security review", "")).proposal.key
    assert [g.short_hours for g in rules.recommend(await service.ahead()).gaps] == [10]
    await service.approve(key)
    assert metrics(await service.facts())["requests_waiting"] == 2
    assert [g.short_hours for g in rules.recommend(await service.facts()).gaps] == [10]


async def test_a_member_has_one_open_request(container):
    service = container.service
    elena = service.find_person(await service.facts(), "Elena Marsh").person_id
    first = await service.request_help("member", elena, "Too much work", "Please help")
    again = await service.request_help("member", elena, "Workload help needed", "Please help me")
    assert again.key == first.key and len(service.records.help()) == 1
