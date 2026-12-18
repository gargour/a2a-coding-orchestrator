import asyncio
import os
import sys
from typing import Any, TypedDict
import httpx
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from agents.dev_agent.graph import run_dev_workflow
from orchestrator.checkpointer import get_checkpointer
from orchestrator.hitl import evaluate_hitl_policy
from shared.a2a_models import A2ATaskRequest, A2ATaskResponse, TaskState
from shared.config import get_settings
from shared.logging_utils import get_json_logger
from shared.observability import get_langfuse_client

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

logger = get_json_logger("orchestrator.graph")
DEV_AGENT_URL = os.getenv("DEV_AGENT_URL", "http://localhost:8001")
TEST_AGENT_URL = os.getenv("TEST_AGENT_URL", "http://localhost:8002")
_ASYNC_PG_SETUP_DONE = False
_FALLBACK_MEMORY_SAVER = MemorySaver()


class OrchestratorState(TypedDict):
    task_id: str
    trace_id: str
    session_id: str
    user_id: str
    thread_id: str
    instruction: str
    approved: bool
    state: TaskState
    summary: str
    artifacts: dict[str, Any]


def _is_postgres_enabled() -> bool:
    return os.getenv("USE_POSTGRES_CHECKPOINTER", "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _emit_langfuse_trace(
    state: OrchestratorState,
    final_state: TaskState,
    summary: str,
    artifacts: dict[str, Any],
) -> None:
    client = get_langfuse_client()
    if client is None:
        return
    try:
        state_val = final_state.value if isinstance(final_state, TaskState) else str(final_state)
        if hasattr(client, "trace"):
            client.trace(
                id=state["trace_id"],
                name="orchestrator_task",
                user_id=state["user_id"],
                session_id=state["session_id"],
                input={
                    "task_id": state["task_id"],
                    "thread_id": state["thread_id"],
                    "instruction": state["instruction"],
                    "approved": state.get("approved", False),
                },
                output={
                    "state": state_val,
                    "summary": summary,
                    "artifacts": artifacts,
                },
                metadata={
                    "agent_name": "orchestrator",
                    "thread_id": state["thread_id"],
                    "task_id": state["task_id"],
                    "state": state_val,
                },
            )
        if hasattr(client, "flush"):
            client.flush()
    except Exception as exc:
        logger.warning(
            f"Langfuse trace skipped ({exc})",
            extra={
                "trace_id": state["trace_id"],
                "session_id": state["session_id"],
                "user_id": state["user_id"],
                "thread_id": state["thread_id"],
                "task_id": state["task_id"],
                "agent_name": "orchestrator",
                "state": final_state.value,
            },
        )


async def dispatch_to_dev_agent(state: OrchestratorState) -> dict:
    decision = evaluate_hitl_policy(state["instruction"])
    if decision.requires_approval and not state.get("approved", False):
        logger.info(
            "orchestrator awaiting human approval",
            extra={
                "trace_id": state["trace_id"],
                "session_id": state["session_id"],
                "user_id": state["user_id"],
                "thread_id": state["thread_id"],
                "task_id": state["task_id"],
                "agent_name": "orchestrator",
                "state": TaskState.INPUT_REQUIRED.value,
            },
        )
        artifacts = {
            "hitl_reason": decision.reason,
            "approved": False,
        }
        _emit_langfuse_trace(state, TaskState.INPUT_REQUIRED, decision.prompt, artifacts)
        return {
            "state": TaskState.INPUT_REQUIRED,
            "summary": decision.prompt,
            "artifacts": artifacts,
        }

    logger.info(
        "orchestrator dispatching task to dev_agent",
        extra={
            "trace_id": state["trace_id"],
            "session_id": state["session_id"],
            "user_id": state["user_id"],
            "thread_id": state["thread_id"],
            "task_id": state["task_id"],
            "agent_name": "orchestrator",
            "state": TaskState.WORKING.value,
        },
    )

    payload = A2ATaskRequest(
        task_id=state["task_id"],
        trace_id=state["trace_id"],
        session_id=state["session_id"],
        user_id=state["user_id"],
        thread_id=state["thread_id"],
        instruction=state["instruction"],
    ).model_dump()

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(f"{DEV_AGENT_URL}/tasks", json=payload)
            resp.raise_for_status()
            parsed = A2ATaskResponse.model_validate(resp.json())
            final_state = parsed.state
            summary = parsed.summary
            artifacts = {**parsed.artifacts, "transport": "http_a2a"}
    except Exception:
        result = await run_dev_workflow(
            instruction=state["instruction"],
            trace_id=state["trace_id"],
            session_id=state["session_id"],
            user_id=state["user_id"],
            thread_id=state["thread_id"],
            task_id=state["task_id"],
        )
        final_state = result.get("state", TaskState.FAILED)
        summary = result.get("summary", "")
        artifacts = {
            "test_passed": result.get("test_passed", False),
            "steps": result.get("step_count", 0),
            "transport": "in_process_fallback",
        }

    _emit_langfuse_trace(state, final_state, summary, artifacts)
    return {
        "state": final_state,
        "summary": summary,
        "artifacts": artifacts,
    }


async def dispatch_to_test_agent(state: OrchestratorState) -> dict:
    logger.info(
        "orchestrator dispatching task to test_agent",
        extra={
            "trace_id": state["trace_id"],
            "session_id": state["session_id"],
            "user_id": state["user_id"],
            "thread_id": state["thread_id"],
            "task_id": state["task_id"],
            "agent_name": "orchestrator",
            "state": TaskState.WORKING.value,
        },
    )

    payload = A2ATaskRequest(
        task_id=state["task_id"],
        trace_id=state["trace_id"],
        session_id=state["session_id"],
        user_id=state["user_id"],
        thread_id=state["thread_id"],
        instruction=state["instruction"],
    ).model_dump()

    prev_artifacts = dict(state.get("artifacts", {}))

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(f"{TEST_AGENT_URL}/tasks", json=payload)
            resp.raise_for_status()
            parsed = A2ATaskResponse.model_validate(resp.json())
            final_state = parsed.state
            summary = f"{state.get('summary', '')} | {parsed.summary}".strip(" |")
            artifacts = {
                **prev_artifacts,
                "test_agent": parsed.artifacts,
                "test_agent_transport": "http_a2a",
            }
    except Exception as exc:
        final_state = state.get("state", TaskState.COMPLETED)
        summary = f"{state.get('summary', '')} | test_agent unreachable ({exc})".strip(" |")
        artifacts = {
            **prev_artifacts,
            "test_agent_transport": "skipped_unreachable",
        }

    _emit_langfuse_trace(state, final_state, summary, artifacts)
    return {
        "state": final_state,
        "summary": summary,
        "artifacts": artifacts,
    }


def _route_after_dev_agent(state: OrchestratorState) -> str:
    current_state = state.get("state")
    state_val = current_state.value if isinstance(current_state, TaskState) else str(current_state)
    if state_val in {TaskState.INPUT_REQUIRED.value, TaskState.FAILED.value}:
        return END
    return "dispatch_test_agent"


def _build_builder() -> StateGraph:
    builder = StateGraph(OrchestratorState)
    builder.add_node("dispatch_dev_agent", dispatch_to_dev_agent)
    builder.add_node("dispatch_test_agent", dispatch_to_test_agent)
    builder.add_edge(START, "dispatch_dev_agent")
    builder.add_conditional_edges(
        "dispatch_dev_agent",
        _route_after_dev_agent,
        {
            "dispatch_test_agent": "dispatch_test_agent",
            END: END,
        },
    )
    builder.add_edge("dispatch_test_agent", END)
    return builder


def build_orchestrator_graph(use_checkpointer: bool = True):
    builder = _build_builder()
    if use_checkpointer:
        return builder.compile(checkpointer=get_checkpointer())
    return builder.compile()


async def get_thread_state(thread_id: str) -> dict[str, Any] | None:
    """Return the latest saved state values for a given thread_id, if present."""
    global _ASYNC_PG_SETUP_DONE
    settings = get_settings()
    config = {"configurable": {"thread_id": thread_id}}

    if _is_postgres_enabled() and settings.database_url:
        try:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver  # type: ignore

            async with AsyncPostgresSaver.from_conn_string(settings.database_url) as saver:
                if not _ASYNC_PG_SETUP_DONE and hasattr(saver, "setup"):
                    await saver.setup()
                    _ASYNC_PG_SETUP_DONE = True
                graph = _build_builder().compile(checkpointer=saver)
                snap = await graph.aget_state(config)
                return dict(snap.values) if snap and snap.values else None
        except Exception as exc:
            logger.warning(
                f"AsyncPostgresSaver state read failed ({exc}), checking fallback memory",
                extra={"thread_id": thread_id, "agent_name": "orchestrator", "state": "working"},
            )

    graph = _build_builder().compile(checkpointer=_FALLBACK_MEMORY_SAVER)
    snap = await graph.aget_state(config)
    return dict(snap.values) if snap and snap.values else None


async def run_orchestrator_task(
    instruction: str,
    trace_id: str,
    session_id: str,
    user_id: str,
    thread_id: str,
    task_id: str,
    approved: bool = False,
) -> dict[str, Any]:
    global _ASYNC_PG_SETUP_DONE
    settings = get_settings()
    initial: OrchestratorState = {
        "task_id": task_id,
        "trace_id": trace_id,
        "session_id": session_id,
        "user_id": user_id,
        "thread_id": thread_id,
        "instruction": instruction,
        "approved": approved,
        "state": TaskState.SUBMITTED,
        "summary": "",
        "artifacts": {},
    }
    config = {"configurable": {"thread_id": thread_id}}

    if _is_postgres_enabled() and settings.database_url:
        try:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver  # type: ignore

            async with AsyncPostgresSaver.from_conn_string(settings.database_url) as saver:
                if not _ASYNC_PG_SETUP_DONE and hasattr(saver, "setup"):
                    await saver.setup()
                    _ASYNC_PG_SETUP_DONE = True
                graph = _build_builder().compile(checkpointer=saver)
                return await graph.ainvoke(initial, config=config)
        except Exception as exc:
            logger.warning(
                f"AsyncPostgresSaver unavailable ({exc}), falling back to MemorySaver",
                extra={
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "user_id": user_id,
                    "thread_id": thread_id,
                    "task_id": task_id,
                    "agent_name": "orchestrator",
                    "state": TaskState.WORKING.value,
                },
            )

    graph = _build_builder().compile(checkpointer=_FALLBACK_MEMORY_SAVER)
    return await graph.ainvoke(initial, config=config)


async def resume_orchestrator_task(
    thread_id: str,
    approved: bool = True,
) -> dict[str, Any]:
    """Load a saved thread_id state and re-run it with the updated approval flag."""
    saved = await get_thread_state(thread_id)
    if not saved:
        raise ValueError(f"No saved state found for thread_id='{thread_id}'")
    return await run_orchestrator_task(
        instruction=saved["instruction"],
        trace_id=saved["trace_id"],
        session_id=saved["session_id"],
        user_id=saved["user_id"],
        thread_id=thread_id,
        task_id=saved["task_id"],
        approved=approved,
    )
