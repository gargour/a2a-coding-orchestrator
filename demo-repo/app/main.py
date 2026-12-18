from fastapi import FastAPI

app = FastAPI(title="Demo Tasks API", version="0.1.0")

TASKS: list[dict] = [
    {"id": 1, "title": "Set up project skeleton", "done": True},
]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ping")
def ping() -> dict[str, str]:
    """Simple health check endpoint returning pong status."""
    return {"status": "pong"}


@app.get("/tasks")
def list_tasks() -> list[dict]:
    return TASKS


@app.post("/tasks", status_code=201)
def create_task(title: str) -> dict:
    task = {"id": len(TASKS) + 1, "title": title, "done": False}
    TASKS.append(task)
    return task
