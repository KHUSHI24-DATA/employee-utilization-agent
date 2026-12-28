"""The Jira connection, against a small copy of Jira that keeps tickets in memory."""

import json
import re
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.connectors.base import ConnectorError
from app.container import build_container
from app.domain import rules
from app.mocks import seed
from app.service import metrics


class FakeJira:
    def __init__(self) -> None:
        self.issues: dict[str, dict] = {}
        self.comments: dict[str, list[str]] = {}
        self.fail = None  # (method, pattern): answer 500
        self.stale: dict[str, dict] | None = None  # what the bulk read shows, if it lags behind
        self.clock = datetime(2026, 12, 28, tzinfo=UTC)

    def _stamp(self) -> str:
        self.clock += timedelta(seconds=1)
        return self.clock.strftime("%Y-%m-%dT%H:%M:%S.000+0000")

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, body = request.url.path.removeprefix("/rest/api/3"), json.loads(request.content or b"{}")
        if self.fail and request.method == self.fail[0] and re.search(self.fail[1], path):
            return httpx.Response(500)
        if path == "/issue" and request.method == "POST":
            assert all(" " not in label for label in body["fields"]["labels"])
            key = f"UT-{len(self.issues) + 1}"
            self.issues[key] = {"key": key, "fields": {**body["fields"], "updated": self._stamp()}}
            return httpx.Response(201, json={"key": key})
        if path == "/issue/bulkfetch":
            source = self.stale or self.issues
            return httpx.Response(200, json={"issues": [source[k] for k in body["issueIdsOrKeys"] if k in source]})
        if path == "/search/jql":
            return httpx.Response(
                200, json={"issues": [i for i in self.issues.values() if "utilization-archived" not in i["fields"]["labels"]]}
            )
        key = path.split("/")[2]
        if path.endswith("/comment"):
            self.comments.setdefault(key, []).append(json.dumps(body))
            return httpx.Response(201, json={"id": "1"})
        if request.method == "PUT":
            fields = self.issues[key]["fields"]
            added = [change["add"] for change in body.get("update", {}).get("labels", [])]
            fields = {**fields, **body.get("fields", {}), "updated": self._stamp()}
            self.issues[key] = {"key": key, "fields": {**fields, "labels": [*fields["labels"], *added]}}
            return httpx.Response(204)
        return httpx.Response(200, json=self.issues[key])


@pytest.fixture
async def jira(settings):
    fake = FakeJira()
    settings = settings.model_copy(update={"projects_backend": "jira", "utilization_jira_project": "UT"})
    client = httpx.AsyncClient(transport=httpx.MockTransport(fake), base_url="https://example.atlassian.net")
    container = build_container(settings, client)
    for row in seed.TASKS:
        await container.jira.add(row)
    fake.container = container
    yield fake
    await container.close()


async def test_jira_gives_the_same_week_and_the_same_plan(jira, container):
    facts, practice = await jira.container.service.facts(), await container.service.facts()
    assert metrics(facts) == metrics(practice)
    names = [[(m.task, m.hours, m.to_name) for m in rules.recommend(f).moves] for f in (facts, practice)]
    assert names[0] == names[1]
    assert facts.task("T-201").url == "https://example.atlassian.net/browse/UT-1"


async def test_whole_plan_changes_the_tickets_and_reset_puts_them_back(jira):
    service = jira.container.service
    before = {k: set(v["fields"]["labels"]) for k, v in jira.issues.items()}
    help_ = await service.propose_gap_fix("all", "temporary_help", "Cloud", "", "")
    await service.approve(help_.proposal.key)
    await service.propose_handoff("all", "Month end load fix", "Hi Rahul")
    for move in rules.recommend(await service.ahead()).moves:
        await service.propose_change("all", move.task, move.to_name, move.hours)
    for proposal in service.pending():
        assert (await service.approve(proposal.key)).proposal.status == "approved"
    facts = await service.facts()
    assert (metrics(facts)["overloaded"], metrics(facts)["requests_waiting"]) == (0, 0)
    assert sum(t.hours for t in facts.tasks) == sum(row[4] for row in seed.TASKS)
    assert jira.issues["UT-21"]["fields"]["summary"] == "Cloud security review (24 h, Nina Park)"
    assert "Approved by the resource manager" in jira.comments["UT-21"][0]
    await jira.container.reset()
    assert {k: set(jira.issues[k]["fields"]["labels"]) for k in before} == before
    assert metrics(await service.facts()) == service.before
    assert all("utilization-archived" in v["fields"]["labels"] for k, v in jira.issues.items() if k not in before)


@pytest.mark.parametrize("fail", [("POST", "^/issue$"), ("PUT", "^/issue/")])
async def test_a_failure_in_the_middle_never_loses_or_doubles_hours(jira, fail):
    service = jira.container.service
    key = (await service.propose_handoff("all", "Month end load fix", "Hi")).proposal.key
    before = metrics(await service.facts())
    jira.fail = fail
    with pytest.raises(ConnectorError):
        await service.approve(key)
    jira.fail = None
    assert metrics(await service.facts()) == before and service.records.proposal(key).status == "pending"
    assert (await service.approve(key)).proposal.status == "approved"
    assert sum(t.hours for t in (await service.facts()).tasks) == sum(row[4] for row in seed.TASKS)


async def test_a_failed_comment_does_not_undo_the_change(jira):
    service = jira.container.service
    key = (await service.propose_change("all", "New KPI dashboard", "Meera Joshi", 12)).proposal.key
    jira.fail = ("POST", "comment")
    assert (await service.approve(key)).proposal.status == "approved"


async def test_a_slow_bulk_read_never_hides_our_own_change(jira):
    service = jira.container.service
    old = {k: json.loads(json.dumps(v)) for k, v in jira.issues.items()}
    key = (await service.propose_change("all", "New KPI dashboard", "Meera Joshi", 12)).proposal.key
    jira.stale = old
    await service.approve(key)
    assert metrics(await service.facts())["requests_waiting"] == 2


async def test_a_change_made_in_jira_is_respected(jira):
    service = jira.container.service
    key = (await service.propose_change("all", "New KPI dashboard", "Meera Joshi", 12)).proposal.key
    fields = jira.issues["UT-19"]["fields"]
    jira.issues["UT-19"] = {"key": "UT-19", "fields": {**fields, "updated": jira._stamp(), "labels": [
        "owner-Tom-Hughes" if label == "owner-none" else label for label in fields["labels"]]}}  # fmt: skip
    assert (await service.facts()).task("T-301").owner_id == "P-105"
    result = await service.approve(key)
    assert (result.proposal.status, result.decision.rule) == ("blocked", "HRS-06")
    assert sum(t.hours for t in (await service.facts()).tasks) == sum(row[4] for row in seed.TASKS)


async def test_outage_late_request_and_next_week(jira):
    container = jira.container
    await container.run_step("late_request")
    assert (await container.service.facts()).task("T-304").hours == 10
    key = (await container.service.propose_gap_fix("all", "later_start", "", "Cloud security review", "")).proposal.key
    await container.service.approve(key)
    assert (await container.service.facts()).task("T-303") is None
    container.outages.set("projects", True)
    with pytest.raises(ConnectorError):
        await container.service.facts()


def test_jira_needs_all_its_details(settings):
    with pytest.raises(ValueError, match="UTILIZATION_JIRA_PROJECT"):
        type(settings)(_env_file=None, projects_backend="jira", jira_base_url="https://example.atlassian.net")


async def test_setup_can_continue_after_a_stop(jira):
    connector = jira.container.jira
    assert await connector.missing(seed.TASKS) == []
    connector._keys_file.unlink()  # the saved list is lost
    del jira.issues["UT-21"]
    connector._latest.clear()
    assert [row[0] for row in await connector.missing(seed.TASKS)] == ["T-303"]
