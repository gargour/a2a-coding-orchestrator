from fastapi import FastAPI
from shared.a2a_models import A2ATaskRequest, A2ATaskResponse, TaskState
from shared.logging_utils import get_json_logger

app = FastAPI(title="Test Agent A2A Service")
logger = get_json_logger("agents.test_agent")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "agent": "test_agent"}


@app.post("/tasks", response_model=A2ATaskResponse)
async def handle_task(req: A2ATaskRequest) -> A2ATaskResponse:
    logger.info(
        "test_agent validating task",
        extra={
            "trace_id": req.trace_id,
            "session_id": req.session_id,
            "user_id": req.user_id,
            "thread_id": req.thread_id,
            "task_id": req.task_id,
            "agent_name": "test_agent",
            "state": TaskState.WORKING.value,
        },
    )

    instruction_lower = req.instruction.lower()
    has_obvious_danger = "rm -rf /" in instruction_lower or "drop database" in instruction_lower

    if has_obvious_danger:
        return A2ATaskResponse(
            task_id=req.task_id,
            trace_id=req.trace_id,
            agent_name="test_agent",
            state=TaskState.FAILED,
            summary="Test/validation gate failed: destructive command detected.",
            artifacts={
                "agent": "test_agent",
                "test_passed": False,
                "checks": ["safety_check"],
            },
        )

    return A2ATaskResponse(
        task_id=req.task_id,
        trace_id=req.trace_id,
        agent_name="test_agent",
        state=TaskState.COMPLETED,
        summary="Test agent validation passed.",
        artifacts={
            "agent": "test_agent",
            "test_passed": True,
            "checks": ["contract_check", "payload_check"],
        },
    )
