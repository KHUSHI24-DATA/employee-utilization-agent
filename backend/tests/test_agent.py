"""The agent loop, its limits for each view, and the web routes."""

import hashlib
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agent.numbers import check_numbers, numbers_in
from app.agent.runner import Agent
from app.agent.tools import tools_for
from app.config import PROJECT_ROOT
from app.domain import rules
from app.knowledge.chunker import load_chunks
from app.knowledge.index import KnowledgeIndex
from app.main import create_app
from tests.fake_llm import ScriptedModel, call


async def ask(container, model, view="manager", scope="all", question="Is anyone overloaded?"):
    index = KnowledgeIndex(load_chunks(container.settings.docs_dir), None, None)
    agent = Agent(model, container.service, index)
    return [event async for event in agent.start("session-1", view, scope, question)]


def finished(events):
    return [e for e in events if e["type"] == "tool_finished"]


async def test_answer_with_checked_numbers(container):
    model = ScriptedModel([call("get_workload", team="all")], "Elena is at 130%, 12 hours over. The total is 76%.")
    events = await ask(container, model)
    assert finished(events)[0]["summary"] == "3 people overloaded, 4 people under half used, 76% used in total"
    assert next(e for e in events if e["type"] == "numbers") == {"type": "numbers", "checked": 3, "unmatched": []}


async def test_invented_number_is_flagged(container):
    model = ScriptedModel([call("get_workload", team="all")], "Elena is at 137% and Owen has 14 hours free.")
    numbers = next(e for e in await ask(container, model) if e["type"] == "numbers")
    assert numbers["unmatched"] == ["137%"]


def test_number_check_ignores_citations_and_plain_counts():
    known = numbers_in({"hours": 36.0})
    assert check_numbers("36 hours for 5 people [Workload planning policy § 1.1]", known) == {"checked": 1, "unmatched": []}
    assert check_numbers("52 planned hours", known)["unmatched"] == ["52 hours"]
    assert check_numbers("a 40-hour week", known)["unmatched"] == ["40 hours"]


async def test_proposal_waits_for_a_person(container):
    model = ScriptedModel([call("propose_change", task="Ad hoc requests", to_person="Meera Joshi", hours=8, reason="Hi")], "Waiting.")
    outcome = finished(await ask(container, model))[0]
    assert outcome["status"] == "proposed" and len(container.service.pending()) == 1
    assert {p.name for p in (await container.service.facts()).people if p.name == "Meera Joshi"}


async def test_bad_arguments_become_results(container):
    model = ScriptedModel([call("propose_change", task="Nope", to_person="Meera Joshi", hours="many")], "Sorry.")
    assert finished(await ask(container, model))[0]["status"] == "error"


async def test_lead_cannot_see_or_take_another_team(container):
    steps = [
        call("get_workload", team="Analytics"),
        call("get_person", person="Grace Lin"),
        call("propose_change", task="Release testing", to_person="Owen Clarke", hours=4),
        call("recommend_plan"),
    ]
    events = finished(await ask(container, ScriptedModel(steps, "No."), "lead", "Quality"))
    by_status = sorted(e["summary"].split(":")[0] for e in events)
    assert by_status == ["OWN-04", "PRV-01", "PRV-01", "That tool is not available here"]
    assert not container.service.pending()
    blocked = next(e for e in events if e["summary"].startswith("OWN-04"))
    assert [c["rule"] for c in blocked["result"]["decision"]["checks"]] == ["OWN-04"]  # nothing about Owen's skills or hours


async def test_member_sees_only_their_own_week(container):
    steps = [call("get_person", person="Elena Marsh"), call("get_person", person="Grace Lin"),
             call("request_help", topic="Too much work", message="I am at 130%. www.bad.example @all")]  # fmt: skip
    events = finished(await ask(container, ScriptedModel(steps, "Sent."), "member", "P-101"))
    assert sorted(e["status"] for e in events) == ["blocked", "ok", "submitted"]
    message = container.records.help()[0].message
    assert "www" not in message and "@" not in message


def test_no_view_has_a_tool_that_approves():
    names = {tool.name for view in ("manager", "lead", "member") for tool in tools_for(view)}
    assert not [n for n in names if "approve" in n or "assign" in n]


async def test_outage_is_reported_and_nothing_is_proposed(container):
    container.outages.set("calendar", True)
    model = ScriptedModel([call("recommend_plan")], "I cannot confirm it.")
    event = finished(await ask(container, model))[0]
    assert event["status"] == "error" and event["summary"].startswith("DATA-02")


@pytest.mark.parametrize("view", ["manager", "lead", "member"])
async def test_guides_are_limited_by_view(container, view):
    model = ScriptedModel([call("search_guides", query="How is a match scored?")], "See it.")
    scope = {"manager": "all", "lead": "Quality", "member": "P-101"}[view]
    sections = finished(await ask(container, model, view, scope))[0]["result"]["sections"]
    assert any("Matching guide" in s["cite_as"] for s in sections) == (view == "manager")


@pytest.fixture
def client(settings):
    model = ScriptedModel([call("propose_change", task="Ad hoc requests", to_person="Meera Joshi", hours=8)], "It waits.")
    with TestClient(create_app(settings, model=model)) as client:
        yield client


def test_full_path_over_http(client):
    body = {"session_id": "12345678", "view": "manager", "scope": "all", "message": "Move it"}
    text = client.post("/api/chat", json=body).text
    events = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "done"
    assert client.post("/api/changes/CHG-501/approve", json={"view": "lead"}).status_code == 403
    assert client.post("/api/changes/CHG-501/approve", json={"view": "manager"}).json()["stopped"] is None
    assert client.post("/api/changes/CHG-501/approve", json={"view": "manager"}).status_code == 409
    assert client.get("/api/snapshot", params={"view": "manager", "scope": "all"}).json()["current"]["overloaded"] == 2
    assert client.get("/api/activity", params={"view": "manager", "scope": "all"}).json()[-1]["title"].startswith("Approved")
    assert client.post("/api/demo/reset").json()["steps"][0]["done"] is False
    assert client.get("/api/snapshot", params={"view": "manager", "scope": "all"}).json()["proposals"] == []


@pytest.mark.parametrize(("view", "scope"), [("lead", "all"), ("manager", "P-101"), ("member", "Quality")])
def test_scope_must_fit_the_view(client, view, scope):
    assert client.get("/api/snapshot", params={"view": view, "scope": scope}).status_code == 422
    body = {"session_id": "12345678", "view": view, "scope": scope, "message": "Hi"}
    assert client.post("/api/chat", json=body).status_code == 422
    assert client.get("/api/activity", params={"view": "member", "scope": "P-101"}).status_code == 403


async def test_help_request_reaches_the_right_person_and_is_closed_by_them(container):
    service = container.service
    from_lead = await service.request_help("lead", "Cloud support", "Cloud help", "We are 10 hours over.")
    from_member = await service.request_help("member", "P-107", "Too much work", "I am 10 hours over.")
    assert {h["key"] for h in (await service.snapshot("lead", "Cloud support"))["help"]} == {from_lead.key, from_member.key}
    assert not (await service.snapshot("lead", "Quality"))["help"]
    for scope, key in (("Cloud support", from_lead.key), ("Quality", from_member.key)):
        with pytest.raises(ValueError):
            await service.solve_help(scope, key)
    assert (await service.solve_help("all", from_lead.key)).status == "solved"
    assert (await service.solve_help("Cloud support", from_member.key)).status == "solved"
    event = finished(await ask(container, ScriptedModel([call("get_help_requests")], "None.")))[0]
    assert event["summary"] == "0 open requests"


def test_guides_page_shows_each_view_only_its_own_guides(client):
    titles = {
        v: {g["title"] for g in client.get("/api/guides", params={"view": v}).json()["guides"]} for v in ("manager", "lead", "member")
    }
    assert "Matching guide" in titles["manager"] - titles["lead"] - titles["member"]
    assert "Team lead guide" in titles["lead"] - titles["manager"] - titles["member"]
    assert client.get("/api/guides", params={"view": "member"}).json()["rules"] == []


def test_every_rule_in_the_code_is_explained_on_the_page():
    used = {c for f in Path(rules.__file__).parents[1].rglob("*.py") for c in re.findall(r"\b[A-Z]{3,4}-0\d\b", f.read_text())}
    assert used == {code for code, _, _ in rules.RULES}


def test_guide_files_are_current_and_limited_by_view(client):
    folder = PROJECT_ROOT / "knowledge"
    made = json.loads((folder / "files/made-from.json").read_text())
    # If this fails, run: uv run --group guides python -m scripts.build_guide_files
    assert made == {f.stem: hashlib.sha256(f.read_bytes()).hexdigest() for f in (folder / "docs").glob("*.md")}
    for guide_id in made:
        for kind, start in (("pdf", b"%PDF"), ("docx", b"PK")):
            view = "lead" if guide_id == "team-lead-guide" else "manager"
            assert client.get(f"/api/guides/{guide_id}/{kind}", params={"view": view}).content.startswith(start)
    assert client.get("/api/guides/matching-guide/pdf", params={"view": "member"}).status_code == 404
    assert client.get("/api/guides/..%2F..%2FREADME/pdf", params={"view": "manager"}).status_code == 404


async def test_the_assistant_knows_who_is_asking_and_which_part_is_theirs(container):
    service = container.service
    handoff = await service.propose_handoff("all", "Month end load fix", "Hi Rahul")
    await service.approve(handoff.proposal.key)
    model = ScriptedModel([call("get_handovers")], "Elena hands over to you.")
    found = finished(await ask(container, model, "member", "P-103"))[0]["result"]
    assert "You are talking to Rahul Nair." in model.systems[0]
    part = found["handovers"][0]
    assert (found["person_asking"], part["your_hours"], part["you_receive_it_from"], part["you_hand_it_over_to"]) == (
        "Rahul Nair", 8, "Elena Marsh", "Owen Clarke")  # fmt: skip
