"""Connectors for the practice systems. They use HTTP, as the real products would."""

from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.connectors.base import ConnectorError, request_json
from app.domain.models import Person, Task, TimeAway


def _parse_list[Model: BaseModel](model: type[Model], data: Any, system: str) -> list[Model]:
    if not isinstance(data, list):
        raise ConnectorError(system, f"The {system} system sent an unexpected answer")
    try:
        return [model.model_validate(item) for item in data]
    except ValidationError as error:
        raise ConnectorError(system, f"The {system} system sent an incomplete record") from error


class MockPeople:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def list_people(self) -> list[Person]:
        return _parse_list(Person, await request_json(self._client, "people", "GET", "/people"), "people")

    async def add_contractor(self, skill: str) -> Person:
        data = await request_json(self._client, "people", "POST", "/people/contractors", json={"skill": skill})
        return _parse_list(Person, data, "people")[0]


class MockCalendar:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def list_away(self) -> list[TimeAway]:
        return _parse_list(TimeAway, await request_json(self._client, "calendar", "GET", "/calendar/away"), "calendar")


class MockProjects:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def list_tasks(self) -> list[Task]:
        return _parse_list(Task, await request_json(self._client, "projects", "GET", "/projects/tasks"), "projects")

    async def split(self, task: Task, parts: list[tuple[str, float]], comment: str = "") -> None:
        body = {
            "expected_owner": task.owner_id,
            "expected_hours": task.hours,
            "parts": [{"owner_id": owner, "hours": hours} for owner, hours in parts],
        }
        await request_json(self._client, "projects", "POST", f"/projects/tasks/{task.task_id}/split", json=body)

    async def start_next_week(self, task: Task, comment: str = "") -> None:
        await request_json(self._client, "projects", "POST", f"/projects/tasks/{task.task_id}/next-week")
