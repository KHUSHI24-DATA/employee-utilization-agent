"""Keeps the tasks as tickets in a Jira Cloud test project.

Labels hold the plan (owner, hours, skill), because the sample people have no Jira accounts. The app touches only the
tickets it created itself, and it never deletes one.
"""

import asyncio
import json
import logging
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from app.connectors.base import ConnectorError, request_json
from app.domain.models import Task

logger = logging.getLogger(__name__)

SYSTEM = "projects"
DEMO, ARCHIVED, NEXT_WEEK = "utilization-demo", "utilization-archived", "next-week"
FLAGS = ("urgent", "fixed", "moved")
FIELDS = ["summary", "labels", "updated"]
MARK = "[Planning agent]"
PARALLEL_CALLS = 6


def to_document(text: str) -> dict:
    """Plain text in the document format that Jira requires."""
    lines = [line for line in text.splitlines() if line.strip()]
    return {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": line}]} for line in lines],
    }


def task_from_row(row: tuple) -> Task:
    """A task from the starting data."""
    keys = ("task_id", "name", "skill", "level", "hours", "owner_id", "urgent", "fixed")
    return Task(**dict(zip(keys, row, strict=True)))


class JiraProjects:
    def __init__(
        self,
        client: httpx.AsyncClient,
        project: str,
        issue_type: str,
        keys_file: Path,
        people: dict[str, str],
        is_down: Callable[[], bool] = lambda: False,
    ) -> None:
        self._client = client
        self._project = project
        self._issue_type = issue_type
        self._keys_file = keys_file  # which tickets this app created
        self._names = people
        self._ids = {name.replace(" ", "-"): person_id for person_id, name in people.items()}
        self._is_down = is_down
        self._latest: dict[str, dict] = {}  # our own newest writes, because a bulk read can lag behind them

    @staticmethod
    def build_client(base_url: str, email: str, token: str) -> httpx.AsyncClient:
        headers = {"Accept": "application/json"}
        return httpx.AsyncClient(base_url=base_url.rstrip("/"), auth=(email, token), timeout=15, headers=headers)

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        if self._is_down():
            raise ConnectorError(SYSTEM, "The projects system is not responding")
        return await request_json(self._client, SYSTEM, method, f"/rest/api/3{path}", **kwargs)

    # Which tickets belong to the demo

    def _keys(self) -> list[str]:
        try:
            saved = json.loads(self._keys_file.read_text())
        except (OSError, ValueError):
            saved = {}
        keys = saved.get("tickets", []) if saved.get("project") == self._project else []
        if not keys:
            raise ConnectorError(SYSTEM, "No demo tickets in Jira yet. Run scripts.setup_jira first")
        return keys

    def _save_keys(self, keys: Iterable[str]) -> None:
        self._keys_file.parent.mkdir(parents=True, exist_ok=True)
        self._keys_file.write_text(json.dumps({"project": self._project, "tickets": list(dict.fromkeys(keys))}))

    @property
    def is_set_up(self) -> bool:
        try:
            return bool(self._keys())
        except ConnectorError:
            return False

    # Tasks as tickets

    def _labels(self, task: Task, extra: Iterable[str] = ()) -> list[str]:
        owner = self._names[task.owner_id].replace(" ", "-") if task.owner_id else "none"
        flags = [flag for flag in FLAGS if getattr(task, flag)]
        return [DEMO, f"task-{task.task_id}", f"owner-{owner}", f"hours-{task.hours:g}", f"skill-{task.skill}",
                f"level-{task.level}", *flags, *extra]  # fmt: skip

    def _summary(self, task: Task) -> str:
        owner = self._names[task.owner_id] if task.owner_id else "no owner yet"
        return f"{task.name} ({task.hours:g} h, {owner})"

    def _task(self, issue: dict) -> Task:
        try:
            labels = issue["fields"]["labels"]
            values = {}
            for label in labels:
                kind, _, value = label.partition("-")
                if kind in ("task", "owner", "hours", "skill", "level"):
                    values[kind] = value
            owner = None if values["owner"] == "none" else self._ids[values["owner"]]
            return Task(
                task_id=values["task"],
                name=issue["fields"]["summary"].rsplit(" (", 1)[0],
                skill=values["skill"],
                level=values["level"],
                hours=values["hours"],
                owner_id=owner,
                url=f"{str(self._client.base_url).rstrip('/')}/browse/{issue['key']}",
                **{flag: flag in labels for flag in FLAGS},
            )
        except (KeyError, TypeError, AttributeError, ValueError) as error:
            key = issue.get("key", "A ticket") if isinstance(issue, dict) else "A ticket"
            raise ConnectorError(SYSTEM, f"{key} in Jira has a missing or changed label") from error

    async def _read(self, key: str) -> dict:
        issue = await self._call("GET", f"/issue/{key}", params={"fields": ",".join(FIELDS)})
        self._latest[key] = issue
        return issue

    async def _issues(self) -> list[dict]:
        keys, found = self._keys(), {}
        for start in range(0, len(keys), 100):
            body = {"issueIdsOrKeys": keys[start : start + 100], "fields": FIELDS}
            data = await self._call("POST", "/issue/bulkfetch", json=body)
            try:
                found |= {issue["key"]: issue for issue in data["issues"]}
            except (KeyError, TypeError) as error:
                raise ConnectorError(SYSTEM, "Jira sent an unexpected answer") from error
        for key in keys:
            ours = self._latest.get(key)
            if key not in found and ours is None:
                raise ConnectorError(SYSTEM, f"{key} could not be read in Jira")
            if ours and (key not in found or _updated(ours) > _updated(found[key])):
                found[key] = ours
        return [found[key] for key in keys]

    async def list_tasks(self) -> list[Task]:
        issues = await self._issues()
        # A part counts only when its original ticket names it. That single update is what makes a split happen.
        finished = {label for issue in issues for label in _all_labels(issue) if label.startswith("split-")}
        tasks = []
        for issue in issues:
            labels = set(_all_labels(issue))
            part = next((label for label in labels if label.startswith("part-of-")), None)
            if labels & {ARCHIVED, NEXT_WEEK} or (part and part.replace("part-of-", "split-") not in finished):
                continue
            tasks.append(self._task(issue))
        return sorted(tasks, key=lambda t: t.task_id)

    # Changes

    async def _find(self, task: Task) -> dict:
        """The ticket as it is now. Stop if someone changed the owner or the hours since the plan was made."""
        for issue in await self._issues():
            if f"task-{task.task_id}" in _all_labels(issue) and ARCHIVED not in _all_labels(issue):
                fresh = await self._read(issue["key"])
                now = self._task(fresh)
                if (now.owner_id, now.hours) == (task.owner_id, task.hours) and NEXT_WEEK not in _all_labels(fresh):
                    return fresh
                break
        raise ConnectorError(SYSTEM, "This task has changed in Jira since it was proposed, so nothing was done")

    async def _create(self, task: Task, extra: Iterable[str] = ()) -> str:
        fields = {
            "project": {"key": self._project},
            "issuetype": {"name": self._issue_type},
            "summary": self._summary(task),
            "description": to_document(
                f"Sample task for the employee utilization demo.\nSkill: {task.skill}, level {task.level} or higher.\n"
                "The labels hold the plan. Please do not edit them during a demo."
            ),
            "labels": self._labels(task, extra),
        }
        issue = await self._call("POST", "/issue", json={"fields": fields})
        key = issue.get("key") if isinstance(issue, dict) else None
        if not key:
            raise ConnectorError(SYSTEM, "Jira did not confirm the new ticket")
        self._save_keys([*(self._keys() if self.is_set_up else []), key])
        await self._read(key)
        return key

    async def _update(self, key: str, task: Task, extra: Iterable[str] = ()) -> None:
        fields = {"summary": self._summary(task), "labels": self._labels(task, extra)}
        await self._call("PUT", f"/issue/{key}", json={"fields": fields})
        await self._read(key)

    async def _comment(self, key: str, text: str) -> None:
        """The change is already made, so a comment that fails must not look like a failed change."""
        if not text:
            return
        try:
            await self._call("POST", f"/issue/{key}/comment", json={"body": to_document(f"{MARK} {text}")})
        except ConnectorError:
            logger.warning("The comment on %s was not added", key, exc_info=True)

    async def split(self, task: Task, parts: list[tuple[str, float]], comment: str = "") -> None:
        """Give a task to one or more people. New tickets come first and wait. One update of the original then makes
        the whole change valid, so a failure on the way never loses or doubles hours."""
        issue = await self._find(task)
        totals: dict[str, float] = {}
        for owner, hours in parts:
            totals[owner] = totals.get(owner, 0) + hours
        keep = task.owner_id if task.owner_id in totals else next(iter(totals))
        token = uuid4().hex[:8]
        others = [(owner, hours) for owner, hours in totals.items() if owner != keep]
        new_keys = []
        for number, (owner, hours) in enumerate(others, 1):
            part = task.model_copy(update={"task_id": f"{task.task_id}.{token[:4]}{number}", "owner_id": owner, "hours": hours,
                                           "moved": True, "urgent": False})  # fmt: skip
            new_keys.append(await self._create(part, [f"part-of-{token}"]))
        kept = task.model_copy(update={"owner_id": keep, "hours": totals[keep], "moved": keep != task.owner_id, "urgent": False})
        earlier = [label for label in _all_labels(issue) if label.startswith(("split-", "part-of-"))]
        await self._update(issue["key"], kept, [*earlier, *([f"split-{token}"] if others else [])])
        links = f"\nNew tickets: {', '.join(new_keys)}" if new_keys else ""
        await self._comment(issue["key"], f"{comment}{links}" if comment else "")

    async def start_next_week(self, task: Task, comment: str = "") -> None:
        issue = await self._find(task)
        await self._update(issue["key"], task, [NEXT_WEEK])
        await self._comment(issue["key"], comment)

    # Demo setup and reset

    async def missing(self, rows: Iterable[tuple]) -> list[tuple]:
        """The starting tasks that have no ticket yet. Finds tickets from an earlier setup, even if the saved list is gone."""
        if not self.is_set_up:
            jql = f'project = "{self._project}" AND labels = "{DEMO}" AND labels != "{ARCHIVED}" ORDER BY created ASC'
            data = await self._call("GET", "/search/jql", params={"jql": jql, "fields": "labels", "maxResults": 100})
            try:
                self._save_keys(issue["key"] for issue in data["issues"])
            except (KeyError, TypeError) as error:
                raise ConnectorError(SYSTEM, "Jira sent an unexpected answer") from error
        if not self.is_set_up:
            return list(rows)
        have = {label for issue in await self._issues() for label in _all_labels(issue)}
        return [row for row in rows if f"task-{row[0]}" not in have]

    async def add(self, row: tuple) -> str:
        return await self._create(task_from_row(row))

    async def reset(self, rows: Iterable[tuple]) -> None:
        """Put the original tickets back to the starting plan and archive the rest. Nothing is deleted."""
        start = {f"task-{row[0]}": task_from_row(row) for row in rows}
        gate, keep = asyncio.Semaphore(PARALLEL_CALLS), []

        async def restore(issue: dict) -> None:
            labels = _all_labels(issue)
            task = next((start[label] for label in labels if label in start), None)
            async with gate:
                if task is None:
                    await self._call("PUT", f"/issue/{issue['key']}", json={"update": {"labels": [{"add": ARCHIVED}]}})
                    return
                keep.append(issue["key"])
                if set(labels) != set(self._labels(task)) or issue["fields"]["summary"] != self._summary(task):
                    await self._update(issue["key"], task)

        issues = await self._issues()
        await asyncio.gather(*(restore(issue) for issue in issues))
        self._save_keys(issue["key"] for issue in issues if issue["key"] in keep)
        self._latest = {key: issue for key, issue in self._latest.items() if key in keep}


def _all_labels(issue: Any) -> list[str]:
    try:
        return list(issue["fields"]["labels"])
    except (KeyError, TypeError) as error:
        raise ConnectorError(SYSTEM, "Jira sent an incomplete ticket") from error


def _updated(issue: dict) -> datetime:
    try:
        return datetime.fromisoformat(issue["fields"]["updated"])
    except (KeyError, TypeError, ValueError) as error:
        raise ConnectorError(SYSTEM, "Jira sent an incomplete ticket") from error
