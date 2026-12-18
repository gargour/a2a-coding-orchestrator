import httpx
import pytest
from httpx import Request, Response
from orchestrator.graph import (
    get_thread_state,
    resume_orchestrator_task,
    run_orchestrator_task,
)
from shared.a2a_models import TaskState

_REAL_ASYNC_CLIENT = httpx.AsyncClient


@pytest.mark.anyio
async def test_hitl_blocks_sensitive_instruction():
    res = await run_orchestrator_task(
        instruction="Delete production database",
        trace_id="tr-test-hitl",
        session_id="s-test",
        user_id="u-test",
        thread_id="th-test-hitl",
        task_id="t-test-hitl",
        approved=False,
    )
    assert res["state"] == TaskState.INPUT_REQUIRED
    assert "delete" in res["summary"].lower()


@pytest.mark.anyio
async def test_http_a2a_dispatch_success(monkeypatch):
    class DummyAsyncClient:
        def __init__(self, *args, **kwargs):
            self._inner = _REAL_ASYNC_CLIENT(*args, **kwargs)

        async def __aenter__(self):
            await self._inner.__aenter__()
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return await self._inner.__aexit__(exc_type, exc, tb)

        async def post(self, url, json=None, **kwargs):
            if str(url).endswith("/tasks"):
                req = Request("POST", str(url), json=json)
                return Response(
                    status_code=200,
                    json={
                        "task_id": json["task_id"],
                        "trace_id": json["trace_id"],
                        "agent_name": "dev_agent",
                        "state": "completed",
                        "summary": "Mocked A2A pytest passed.",
                        "artifacts": {"test_passed": True, "steps": 1},
                    },
                    request=req,
                )
            return await self._inner.post(url, json=json, **kwargs)

    monkeypatch.setattr("orchestrator.graph.httpx.AsyncClient", DummyAsyncClient)

    res = await run_orchestrator_task(
        instruction='Run pytest on demo-repo with args="-q".',
        trace_id="tr-test-a2a",
        session_id="s-test",
        user_id="u-test",
        thread_id="th-test-a2a",
        task_id="t-test-a2a",
        approved=False,
    )
    assert res["state"] == TaskState.COMPLETED
    assert res["artifacts"]["transport"] == "http_a2a"
    assert res["artifacts"]["test_passed"] is True


@pytest.mark.anyio
async def test_hitl_approved_resumes_and_completes(monkeypatch):
    class DummyAsyncClient:
        def __init__(self, *args, **kwargs):
            self._inner = _REAL_ASYNC_CLIENT(*args, **kwargs)

        async def __aenter__(self):
            await self._inner.__aenter__()
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return await self._inner.__aexit__(exc_type, exc, tb)

        async def post(self, url, json=None, **kwargs):
            if str(url).endswith("/tasks"):
                req = Request("POST", str(url), json=json)
                return Response(
                    status_code=200,
                    json={
                        "task_id": json["task_id"],
                        "trace_id": json["trace_id"],
                        "agent_name": "dev_agent",
                        "state": "completed",
                        "summary": "Approved sensitive action executed.",
                        "artifacts": {"test_passed": True, "steps": 1},
                    },
                    request=req,
                )
            return await self._inner.post(url, json=json, **kwargs)

    monkeypatch.setattr("orchestrator.graph.httpx.AsyncClient", DummyAsyncClient)

    res = await run_orchestrator_task(
        instruction="Delete temporary build artifacts",
        trace_id="tr-test-hitl-approved",
        session_id="s-test",
        user_id="u-test",
        thread_id="th-test-hitl-approved",
        task_id="t-test-hitl-approved",
        approved=True,
    )
    assert res["state"] == TaskState.COMPLETED
    assert res["artifacts"]["transport"] == "http_a2a"
    assert res["artifacts"]["test_passed"] is True


@pytest.mark.anyio
async def test_thread_state_and_resume_postgres(monkeypatch):
    monkeypatch.setenv("USE_POSTGRES_CHECKPOINTER", "true")

    class DummyAsyncClient:
        def __init__(self, *args, **kwargs):
            self._inner = _REAL_ASYNC_CLIENT(*args, **kwargs)

        async def __aenter__(self):
            await self._inner.__aenter__()
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return await self._inner.__aexit__(exc_type, exc, tb)

        async def post(self, url, json=None, **kwargs):
            if str(url).endswith("/tasks"):
                req = Request("POST", str(url), json=json)
                return Response(
                    status_code=200,
                    json={
                        "task_id": json["task_id"],
                        "trace_id": json["trace_id"],
                        "agent_name": "dev_agent",
                        "state": "completed",
                        "summary": "Resumed from Postgres checkpoint.",
                        "artifacts": {"test_passed": True, "steps": 1},
                    },
                    request=req,
                )
            return await self._inner.post(url, json=json, **kwargs)

    monkeypatch.setattr("orchestrator.graph.httpx.AsyncClient", DummyAsyncClient)

    thread_id = "th-test-pg-resume"
    first = await run_orchestrator_task(
        instruction="Delete old cache files",
        trace_id="tr-test-pg-resume",
        session_id="s-test-pg",
        user_id="u-test",
        thread_id=thread_id,
        task_id="t-test-pg-resume",
        approved=False,
    )
    assert first["state"] == TaskState.INPUT_REQUIRED

    saved = await get_thread_state(thread_id)
    assert saved is not None
    assert saved["instruction"] == "Delete old cache files"
    assert saved["state"] == TaskState.INPUT_REQUIRED

    resumed = await resume_orchestrator_task(thread_id=thread_id, approved=True)
    assert resumed["state"] == TaskState.COMPLETED
    assert resumed["artifacts"]["transport"] == "http_a2a"