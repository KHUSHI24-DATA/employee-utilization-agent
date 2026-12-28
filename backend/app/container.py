"""Builds the application's parts once and wires them together."""

import logging
from dataclasses import dataclass

import httpx

from app.config import Settings
from app.connectors.base import ConnectorError
from app.connectors.jira import JiraProjects
from app.connectors.mock import MockCalendar, MockPeople, MockProjects
from app.mocks import seed
from app.mocks.api import Outages, create_mock_app
from app.mocks.database import MockDatabase
from app.records import Records
from app.scenario import Clock, Scenario
from app.service import PlanningService

logger = logging.getLogger(__name__)


@dataclass
class Container:
    settings: Settings
    clock: Clock
    outages: Outages
    database: MockDatabase
    records: Records
    service: PlanningService
    scenario: Scenario
    client: httpx.AsyncClient
    jira: JiraProjects | None = None
    jira_client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        """Put the Jira tickets back to the starting plan, as the practice data already is."""
        if self.jira:
            try:
                await self.jira.reset(seed.TASKS)
            except ConnectorError as error:
                logger.warning("Jira was not reset: %s", error)

    async def run_step(self, step: str) -> None:
        if self.jira and step == "late_request" and step not in self.scenario.completed():
            await self.jira.add(seed.LATE_REQUEST)
        self.scenario.run(step)

    async def reset(self) -> None:
        self.scenario.reset()
        if self.jira:
            await self.jira.reset(seed.TASKS)

    async def close(self) -> None:
        await self.client.aclose()
        if self.jira_client:
            await self.jira_client.aclose()


def people_names() -> dict[str, str]:
    return {row[0]: row[1] for row in (*seed.PEOPLE, *seed.CONTRACTORS.values())}


def build_jira(settings: Settings, outages: Outages, client: httpx.AsyncClient | None = None) -> tuple[JiraProjects, httpx.AsyncClient]:
    client = client or JiraProjects.build_client(settings.jira_base_url, settings.jira_email, settings.jira_api_token.get_secret_value())
    jira = JiraProjects(client, settings.utilization_jira_project, settings.utilization_jira_issue_type,
                        settings.data_dir / "jira_tickets.json", people_names(), lambda: outages.is_down("projects"))  # fmt: skip
    return jira, client


def build_container(settings: Settings, jira_client: httpx.AsyncClient | None = None) -> Container:
    clock, outages = Clock(), Outages()
    database = MockDatabase(settings.data_dir)
    database.reset()
    records = Records(settings.data_dir / "records.sqlite", clock.now)
    records.clear()
    transport = httpx.ASGITransport(app=create_mock_app(database, outages))
    client = httpx.AsyncClient(transport=transport, base_url="http://practice-systems")
    jira = None
    if settings.projects_backend == "jira":
        jira, jira_client = build_jira(settings, outages, jira_client)
    service = PlanningService(MockPeople(client), MockCalendar(client), jira or MockProjects(client), records, clock.now)
    if jira:
        service.tasks_from = f"Jira project {settings.utilization_jira_project}"
    scenario = Scenario(database, clock, outages, records)
    return Container(settings, clock, outages, database, records, service, scenario, client, jira, jira_client)
