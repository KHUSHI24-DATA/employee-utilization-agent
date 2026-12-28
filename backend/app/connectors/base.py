"""Connector contracts and the shared HTTP client. Swap a connector to swap the system behind it."""

from typing import Any, Protocol

import httpx

from app.domain.models import Person, Task, TimeAway


class ConnectorError(Exception):
    """A system did not give a usable answer. Never read this as 'nothing found'."""

    def __init__(self, system: str, message: str) -> None:
        super().__init__(message)
        self.system = system


class PeopleConnector(Protocol):
    async def list_people(self) -> list[Person]: ...
    async def add_contractor(self, skill: str) -> Person: ...


class CalendarConnector(Protocol):
    async def list_away(self) -> list[TimeAway]: ...


class ProjectConnector(Protocol):
    async def list_tasks(self) -> list[Task]: ...
    async def split(self, task: Task, parts: list[tuple[str, float]], comment: str = "") -> None: ...
    async def start_next_week(self, task: Task, comment: str = "") -> None: ...


async def request_json(client: httpx.AsyncClient, system: str, method: str, path: str, **kwargs: Any) -> Any:
    """Send a request and turn every failure into a ConnectorError."""
    try:
        response = await client.request(method, path, **kwargs)
    except httpx.TimeoutException as error:
        raise ConnectorError(system, f"The {system} system timed out") from error
    except httpx.HTTPError as error:
        raise ConnectorError(system, f"The {system} system could not be reached") from error
    if response.status_code == 409:
        raise ConnectorError(system, "This has changed since it was proposed, so nothing was done")
    if response.status_code == 503:
        raise ConnectorError(system, f"The {system} system is not responding")
    if response.is_error:
        raise ConnectorError(system, f"The {system} system returned an error ({response.status_code})")
    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError as error:
        raise ConnectorError(system, f"The {system} system sent an unreadable answer") from error
