from types import SimpleNamespace

import httpx2
import pytest
from google.auth.exceptions import RefreshError
from google.genai import types

from app.agent import llm


class FakeClient:
    """Fails a few times, then answers."""

    def __init__(self, *problems: Exception) -> None:
        self.problems, self.calls = list(problems), 0
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content_stream=self._stream))

    async def _stream(self, **_):
        self.calls += 1
        if self.problems:
            raise self.problems.pop(0)
        content = types.Content(role="model", parts=[types.Part(text="Hello")])
        reply = types.GenerateContentResponse(candidates=[types.Candidate(content=content, finish_reason="STOP")])

        async def chunks():
            yield reply

        return chunks()


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def skip(_):
        return None

    monkeypatch.setattr(llm.asyncio, "sleep", skip)


@pytest.mark.parametrize("problem", [httpx2.ReadTimeout("slow"), httpx2.ConnectError("no network"), RefreshError("gcloud")])
async def test_a_connection_problem_is_tried_again(problem):
    client = FakeClient(problem)
    items = [item async for item in llm.GeminiModel(client, "m").stream("", [], [])]
    assert (client.calls, items[-1].text) == (2, "Hello")


async def test_a_long_problem_gives_a_clear_message():
    client = FakeClient(*[httpx2.ReadTimeout("slow") for _ in range(9)])
    with pytest.raises(llm.ModelError, match="not available right now"):
        [item async for item in llm.GeminiModel(client, "m").stream("", [], [])]
    assert client.calls == llm.MAX_ATTEMPTS
