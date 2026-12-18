from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class TaskState(str, Enum):
    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input-required"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentSkill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)


class AgentCard(BaseModel):
    name: str
    description: str
    url: str
    version: str = "0.1.0"
    authentication_schemes: list[str] = Field(default_factory=lambda: ["none"])
    skills: list[AgentSkill] = Field(default_factory=list)


class A2ATaskRequest(BaseModel):
    task_id: str
    trace_id: str
    session_id: str
    user_id: str
    thread_id: str
    instruction: str
    context: dict[str, Any] = Field(default_factory=dict)


class A2ATaskResponse(BaseModel):
    task_id: str
    trace_id: str
    agent_name: str
    state: TaskState
    summary: str
    artifacts: dict[str, Any] = Field(default_factory=dict)