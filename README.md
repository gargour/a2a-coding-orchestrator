A2A Coding Orchestrator

Production-grade multi-agent coding orchestrator built with **LangGraph**, **FastAPI**, **Streamlit**, **PostgreSQL (`AsyncPostgresSaver`)**, and **Langfuse**.

It coordinates task delegation between an orchestrator graph and a `dev_agent` over an **A2A HTTP contract** (with automatic in-process fallback), enforces **Human-in-the-Loop (HITL)** approval for sensitive instructions, and persists thread state durably in PostgreSQL for inspection and resumption.

## Key Features

- **LangGraph Orchestration**: `StateGraph`-based orchestrator (`orchestrator/graph.py`) dispatching tasks to `dev_agent` with structured JSON logging (`trace_id`, `session_id`, `user_id`, `thread_id`, `task_id`).
- **A2A Transport & Resilience**: Sends standardized `A2ATaskRequest` payloads to `dev_agent` over HTTP (`http_a2a`), automatically falling back to `in_process_fallback` if the remote agent service is unavailable.
- **Human-in-the-Loop (HITL) Governance**: Detects sensitive instructions (e.g., `delete`, destructive operations) via `orchestrator/hitl.py`, pauses in `input-required`, and resumes only after explicit human approval.
- **Durable Persistence (`AsyncPostgresSaver`)**: Persists checkpoints to PostgreSQL when `USE_POSTGRES_CHECKPOINTER=true`, with automatic Windows compatibility (`WindowsSelectorEventLoopPolicy`) and seamless fallback to `MemorySaver`.
- **Thread Management API**:
  - `get_thread_state(thread_id)` to inspect the latest saved checkpoint.
  - `resume_orchestrator_task(thread_id, approved=True)` to resume a paused thread without re-entering the original instruction.
- **Observability**: Optional **Langfuse** tracing for orchestrator runs, inputs, outputs, and execution metadata.
- **Streamlit Control UI**: Interactive dashboard (`ui/app.py`) to run tasks, inspect active checkpointer mode, load saved checkpoints, and approve/resume `input-required` tasks.





## Setup & Configuration

python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

## Configure environment variables (.env)

## Run the Streamlit UI
$env:PYTHONPATH = (Get-Location).Path
$env:USE_POSTGRES_CHECKPOINTER = "true"
streamlit run ui\app.py

## Run Integration Tests
$env:PYTHONPATH = (Get-Location).Path
python -B -m pytest -p no:cacheprovider tests\test_orchestrator_flow.py -v


## Architecture

```text
Streamlit UI (ui/app.py)
        │
        ▼
Orchestrator Graph (orchestrator/graph.py)
  ├─ HITL Policy Gate (orchestrator/hitl.py)
  ├─ Checkpointer: AsyncPostgresSaver (or MemorySaver fallback)
  ├─ Observability: Langfuse Client (shared/observability.py)
  └─ Dispatch Node: HTTP A2A (/tasks) ──► dev_agent (or in-process fallback)

  a2a-coding-orchestrator/
├── agents/
│   └── dev_agent/          # dev_agent LangGraph workflow
├── orchestrator/
│   ├── checkpointer.py     # Checkpointer factory (Postgres / Memory)
│   ├── graph.py            # Orchestrator graph, get_thread_state, resume_orchestrator_task
│   └── hitl.py             # Human-in-the-Loop policy evaluation
├── shared/
│   ├── a2a_models.py       # A2ATaskRequest, A2ATaskResponse, TaskState
│   ├── config.py           # Environment configuration
│   ├── logging_utils.py    # Structured JSON logger
│   └── observability.py    # Langfuse client setup
├── tests/
│   └── test_orchestrator_flow.py
└── ui/
    └── app.py              # Streamlit interface
