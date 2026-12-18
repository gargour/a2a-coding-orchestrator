from fastapi import FastAPI
from agents.dev_agent.graph import run_dev_workflow
from shared.a2a_models import A2ATaskRequest, A2ATaskResponse, AgentCard, AgentSkill, TaskState

app = FastAPI(title="Dev Agent A2A Service", version="0.1.0")


@app.get("/.well-known/agent.json", response_model=AgentCard)
def agent_card() -> AgentCard:
    return AgentCard(
        name="dev_agent",
        description="Implements code changes, runs syntax checks, and executes pytest in demo-repo via MCP.",
        url="http://localhost:8001",
        version="0.1.0",
        skills=[
            AgentSkill(
                id="code-and-test",
                name="Code and Test",
                description="Edits Python files in demo-repo and runs pytest validation.",
                tags=["python", "fastapi", "pytest", "mcp"],
            )
        ],
    )


@app.post("/tasks", response_model=A2ATaskResponse)
async def handle_task(req: A2ATaskRequest) -> A2ATaskResponse:
    result = await run_dev_workflow(
        instruction=req.instruction,
        trace_id=req.trace_id,
        session_id=req.session_id,
        user_id=req.user_id,
        thread_id=req.thread_id,
        task_id=req.task_id,
    )
    final_state = result.get("state", TaskState.FAILED)
    return A2ATaskResponse(
        task_id=req.task_id,
        trace_id=req.trace_id,
        agent_name="dev_agent",
        state=final_state,
        summary=result.get("summary", ""),
        artifacts={"test_passed": result.get("test_passed", False), "steps": result.get("step_count", 0)},
    )