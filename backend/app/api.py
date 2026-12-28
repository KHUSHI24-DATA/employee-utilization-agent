"""HTTP routes for the screens. Chat answers are streamed as server-sent events."""

import json
from collections.abc import AsyncIterator
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator

from app.agent.prompts import View
from app.agent.runner import Agent, BusyError, Event
from app.connectors.base import ConnectorError
from app.container import Container
from app.domain.rules import RULES
from app.mocks.seed import TEAMS
from app.scenario import STEPS, ScenarioError

router = APIRouter(prefix="/api")


def check_scope(view: str, scope: str) -> None:
    allowed = {"manager": scope == "all", "lead": scope in TEAMS, "member": scope.startswith("P-") and len(scope) == 5}
    if not allowed[view]:
        raise ValueError("This view cannot use that team or person")


class ChatRequest(BaseModel):
    session_id: Annotated[str, Field(min_length=8, max_length=64)]
    view: View
    scope: Annotated[str, Field(max_length=40)]
    message: Annotated[str, Field(min_length=1, max_length=2000)]

    @model_validator(mode="after")
    def scope_fits_view(self) -> Self:
        check_scope(self.view, self.scope)
        return self


class DecisionRequest(BaseModel):
    view: View


class OutageRequest(BaseModel):
    system: Literal["people", "calendar", "projects"]
    down: bool


def get_container(request: Request) -> Container:
    return request.app.state.container


def get_agent(request: Request) -> Agent:
    return request.app.state.agent


ContainerDep = Annotated[Container, Depends(get_container)]
AgentDep = Annotated[Agent, Depends(get_agent)]


def demo_state(container: Container) -> dict:
    done = container.scenario.completed()
    return {
        "now": container.clock.now().isoformat(),
        "outages": container.outages.as_dict(),
        "steps": [{"id": step, "label": label, "done": step in done} for step, label in STEPS.items()],
        "model": container.settings.gemini_model,
    }


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/demo")
def get_demo(container: ContainerDep) -> dict:
    return demo_state(container)


@router.get("/directory")
async def directory(container: ContainerDep) -> dict:
    """Names for the menus only. Hours are never included here."""
    try:
        facts = await container.service.facts()
    except ConnectorError as error:
        raise HTTPException(503, str(error)) from error
    people = [p.model_dump(include={"person_id", "name", "title", "team", "office"}) for p in facts.people]
    return {"teams": list(TEAMS), "people": people}


@router.get("/snapshot")
async def snapshot(view: View, scope: str, container: ContainerDep) -> dict:
    try:
        check_scope(view, scope)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return await container.service.snapshot(view, scope)


def _guides_for(request: Request, view: str) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for chunk in request.app.state.guides:
        if chunk.role in ("all", view):
            details = chunk.model_dump(include={"title", "owner", "version", "effective"})
            guide_id = chunk.id.split(":")[0]
            guide = found.setdefault(guide_id, {"id": guide_id, **details, "audience": chunk.role, "sections": []})
            guide["sections"].append(chunk.model_dump(include={"section", "heading", "text"}))
    return found


@router.get("/guides")
def guides(view: View, request: Request) -> dict:
    """The guides this view may read, in full, and the rules for those who plan work."""
    rules = [] if view == "member" else [dict(zip(("code", "title", "meaning"), rule, strict=True)) for rule in RULES]
    return {"guides": list(_guides_for(request, view).values()), "rules": rules}


@router.get("/guides/{guide_id}/{kind}")
def guide_file(guide_id: str, kind: Literal["pdf", "docx"], view: View, request: Request, container: ContainerDep) -> FileResponse:
    """The PDF opens in the page and the Word file downloads. Only guides this view may read are served."""
    path = container.settings.guide_files_dir / f"{guide_id}.{kind}"
    if guide_id not in _guides_for(request, view) or not path.is_file():
        raise HTTPException(404, "This guide is not available here")
    return FileResponse(path, filename=path.name, content_disposition_type="inline" if kind == "pdf" else "attachment")


@router.get("/activity")
def activity(view: View, scope: str, container: ContainerDep) -> list[dict]:
    """The manager sees everything, a lead sees their team, and a team member sees none of it."""
    if view == "member":
        raise HTTPException(403, "This view has no activity log")
    return [e.model_dump(mode="json") for e in container.records.events(None if view == "manager" else scope)]


def _sse(event: Event) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/chat")
async def chat(body: ChatRequest, agent: AgentDep, container: ContainerDep) -> StreamingResponse:
    message = body.message.strip()
    if not message:
        raise HTTPException(422, "Type a question first")
    try:
        container.clock.advance(1)
        events = agent.start(body.session_id, body.view, body.scope, message)
    except BusyError as error:
        raise HTTPException(409, str(error)) from error

    async def stream() -> AsyncIterator[str]:
        async for event in events:
            yield _sse(event)

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)


@router.post("/changes/{key}/{answer}")
async def decide(key: str, answer: Literal["approve", "dismiss"], body: DecisionRequest, container: ContainerDep) -> dict:
    """A person's click. The agent has no tool that reaches this."""
    if body.view != "manager":
        raise HTTPException(403, "Only the resource manager can decide this")
    container.clock.advance(1)
    try:
        if answer == "dismiss":
            return {"proposal": (await container.service.dismiss(key)).model_dump(mode="json"), "stopped": None}
        result = await container.service.approve(key)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    except ConnectorError as error:
        raise HTTPException(503, f"{error}. Nothing was moved.") from error
    stopped = None if result.decision.allowed else f"{result.decision.reason} ({result.decision.rule})"
    return {"proposal": result.proposal.model_dump(mode="json"), "stopped": stopped}


@router.post("/help/{key}/solve")
async def solve_help(key: str, view: View, scope: str, container: ContainerDep) -> dict:
    """A person's click. The agent has no tool that reaches this."""
    if view == "member":
        raise HTTPException(403, "Only the person who received this request can close it")
    try:
        check_scope(view, scope)
        return (await container.service.solve_help(scope, key)).model_dump(mode="json")
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    except ConnectorError as error:
        raise HTTPException(503, str(error)) from error


async def _not_while_answering(agent: AgentDep) -> AsyncIterator[None]:
    """Refuse demo changes during an answer, and answers during a demo change."""
    try:
        with agent.paused():
            yield
    except BusyError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/demo/steps/{step}", dependencies=[Depends(_not_while_answering)])
async def run_step(step: str, container: ContainerDep) -> dict:
    try:
        await container.run_step(step)
    except ScenarioError as error:
        raise HTTPException(409, str(error)) from error
    except ConnectorError as error:
        raise HTTPException(503, str(error)) from error
    return demo_state(container)


@router.post("/demo/outages")
def set_outage(body: OutageRequest, container: ContainerDep) -> dict:
    container.outages.set(body.system, body.down)
    return demo_state(container)


@router.post("/demo/reset", dependencies=[Depends(_not_while_answering)])
async def reset(agent: AgentDep, container: ContainerDep) -> dict:
    agent.forget_all()
    try:
        await container.reset()
    except ConnectorError as error:
        raise HTTPException(503, f"The app was reset, but Jira was not: {error}") from error
    return demo_state(container)
