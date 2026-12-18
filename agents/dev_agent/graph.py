import json
import sys
from pathlib import Path
from typing import Any, TypedDict
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import END, START, StateGraph
from shared.a2a_models import TaskState
from shared.llm import get_chat_model
from shared.logging_utils import get_json_logger

logger = get_json_logger("dev_agent.graph")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
MCP_SERVER_PATH = PROJECT_ROOT / "mcp_servers" / "code_sandbox_lsp_mcp" / "server.py"


class DevAgentState(TypedDict):
    instruction: str
    trace_id: str
    session_id: str
    user_id: str
    thread_id: str
    task_id: str
    step_count: int
    max_steps: int
    summary: str
    state: TaskState
    test_passed: bool
    pytest_ran: bool
    did_any_tool_call: bool
    files_written: list[str]
    syntax_checked: list[str]


SYSTEM_PROMPT = """You are a senior Python backend engineer operating in demo-repo via MCP tools:
- list_files(subdir)
- read_file(rel_path)
- write_file(rel_path, content)
- check_python_syntax(rel_path)
- run_pytest(args)

Workflow rules:
1. Inspect existing files with read_file before modifying code or tests.
2. Apply requested code and unit test changes with write_file using clean, modular, typed Python.
3. Run check_python_syntax on every modified Python file.
4. Run run_pytest with args="-q" before giving your final answer."""


def _parse_tool_payload(raw_output: Any) -> Any:
    if isinstance(raw_output, dict):
        return raw_output
    if isinstance(raw_output, list):
        texts = [
            item.get("text", "")
            for item in raw_output
            if isinstance(item, dict) and item.get("type") == "text"
        ]
        joined = "\n".join(t for t in texts if t).strip()
        if not joined:
            return raw_output
        try:
            return json.loads(joined)
        except json.JSONDecodeError:
            return joined
    if isinstance(raw_output, str):
        stripped = raw_output.strip()
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return stripped
    return raw_output


def _requires_file_edit(instruction: str) -> bool:
    lowered = instruction.lower()
    keywords = ("add ", "create ", "update ", "modify ", "implement ", "write ", "fix ", "endpoint", "test_")
    return any(k in lowered for k in keywords)


async def run_dev_workflow(
    instruction: str,
    trace_id: str,
    session_id: str,
    user_id: str,
    thread_id: str,
    task_id: str,
    max_steps: int = 8,
) -> dict:
    client = MultiServerMCPClient(
        {
            "sandbox_lsp": {
                "command": sys.executable,
                "args": [str(MCP_SERVER_PATH)],
                "transport": "stdio",
            }
        }
    )
    tools = await client.get_tools()
    tool_map = {t.name: t for t in tools}
    base_llm = get_chat_model(temperature=0.0)
    llm_with_tools = base_llm.bind_tools(tools)
    llm_forced_tool = base_llm.bind_tools(tools, tool_choice="required")

    needs_edit = _requires_file_edit(instruction)
    messages: list[Any] = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=instruction),
    ]

    async def _invoke_tool(tool_name: str, tool_args: dict[str, Any]) -> tuple[str, bool]:
        selected_tool = tool_map.get(tool_name)
        if selected_tool is None:
            return f"Unknown tool: {tool_name}", False
        raw_out = await selected_tool.ainvoke(tool_args)
        parsed = _parse_tool_payload(raw_out)
        out_str = json.dumps(parsed, ensure_ascii=False) if isinstance(parsed, (dict, list)) else str(parsed)
        passed = bool(parsed.get("passed", False)) if (tool_name == "run_pytest" and isinstance(parsed, dict)) else False
        return out_str, passed

    async def agent_step(state: DevAgentState) -> dict:
        logger.info(
            "dev_agent reasoning step",
            extra={
                "trace_id": state["trace_id"],
                "session_id": state["session_id"],
                "user_id": state["user_id"],
                "thread_id": state["thread_id"],
                "task_id": state["task_id"],
                "agent_name": "dev_agent",
                "state": TaskState.WORKING.value,
            },
        )
        try:
            missing_edit = needs_edit and len(state["files_written"]) == 0
            force_tool = (not state["did_any_tool_call"]) or (missing_edit and state["step_count"] < state["max_steps"] - 1)
            active_llm = llm_forced_tool if force_tool else llm_with_tools

            step_messages = list(messages)
            if missing_edit and state["step_count"] > 0:
                step_messages.append(
                    HumanMessage(
                        content="You have not written the required code/test changes yet. Call read_file and write_file now."
                    )
                )

            response = await active_llm.ainvoke(step_messages)
            tool_calls = getattr(response, "tool_calls", None) or []

            if not tool_calls and state["step_count"] < 2:
                retry_msgs = [
                    *step_messages,
                    HumanMessage(content="Invoke read_file or write_file now using a tool call."),
                ]
                response = await llm_forced_tool.ainvoke(retry_msgs)
                tool_calls = getattr(response, "tool_calls", None) or []

            messages.append(response)

            test_passed = state["test_passed"]
            pytest_ran = state["pytest_ran"]
            did_any_tool_call = state["did_any_tool_call"] or bool(tool_calls)
            files_written = list(state["files_written"])
            syntax_checked = list(state["syntax_checked"])
            summary = state["summary"]
            content_str = response.content if isinstance(response.content, str) else str(response.content or "")
            if content_str.strip():
                summary = content_str.strip()

            for call in tool_calls:
                tool_name = call["name"]
                tool_args = call.get("args", {})
                out_str, passed = await _invoke_tool(tool_name, tool_args)
                if tool_name == "write_file" and "rel_path" in tool_args:
                    files_written.append(str(tool_args["rel_path"]))
                elif tool_name == "check_python_syntax" and "rel_path" in tool_args:
                    syntax_checked.append(str(tool_args["rel_path"]))
                elif tool_name == "run_pytest":
                    pytest_ran = True
                    test_passed = passed
                messages.append(ToolMessage(content=out_str, tool_call_id=call["id"]))

            return {
                "step_count": state["step_count"] + 1,
                "summary": summary,
                "test_passed": test_passed,
                "pytest_ran": pytest_ran,
                "did_any_tool_call": did_any_tool_call,
                "files_written": files_written,
                "syntax_checked": syntax_checked,
            }
        except Exception as exc:
            err_msg = f"agent_step error: {exc!r}"
            logger.error(
                err_msg,
                extra={
                    "trace_id": state["trace_id"],
                    "session_id": state["session_id"],
                    "user_id": state["user_id"],
                    "thread_id": state["thread_id"],
                    "task_id": state["task_id"],
                    "agent_name": "dev_agent",
                    "state": TaskState.FAILED.value,
                },
            )
            return {
                "step_count": state["step_count"] + 1,
                "summary": err_msg,
                "test_passed": False,
                "pytest_ran": state["pytest_ran"],
                "did_any_tool_call": state["did_any_tool_call"],
                "files_written": state["files_written"],
                "syntax_checked": state["syntax_checked"],
            }

    def route_after_step(state: DevAgentState) -> str:
        if state["summary"].startswith("agent_step error:"):
            return "finalize"
        if state["step_count"] >= state["max_steps"]:
            return "finalize"
        if not state["did_any_tool_call"]:
            return "continue"
        if needs_edit and len(state["files_written"]) == 0:
            return "continue"
        last_msg = messages[-1]
        if bool(getattr(last_msg, "tool_calls", None)):
            return "continue"
        return "finalize"

    async def finalize_step(state: DevAgentState) -> dict:
        test_passed = state["test_passed"]
        pytest_ran = state["pytest_ran"]

        if not pytest_ran and not state["summary"].startswith("agent_step error:") and "run_pytest" in tool_map:
            out_str, passed = await _invoke_tool("run_pytest", {"args": "-q"})
            pytest_ran = True
            test_passed = passed

        final_state = TaskState.COMPLETED if test_passed else TaskState.FAILED
        final_summary = state["summary"] or ("Pytest passed." if test_passed else "Pytest did not pass.")
        logger.info(
            "dev_agent finished task",
            extra={
                "trace_id": state["trace_id"],
                "session_id": state["session_id"],
                "user_id": state["user_id"],
                "thread_id": state["thread_id"],
                "task_id": state["task_id"],
                "agent_name": "dev_agent",
                "state": final_state.value,
            },
        )
        return {
            "state": final_state,
            "summary": final_summary,
            "test_passed": test_passed,
            "pytest_ran": pytest_ran,
        }

    graph_builder = StateGraph(DevAgentState)
    graph_builder.add_node("agent_step", agent_step)
    graph_builder.add_node("finalize", finalize_step)
    graph_builder.add_edge(START, "agent_step")
    graph_builder.add_conditional_edges("agent_step", route_after_step, {"continue": "agent_step", "finalize": "finalize"})
    graph_builder.add_edge("finalize", END)

    compiled = graph_builder.compile()
    initial_state: DevAgentState = {
        "instruction": instruction,
        "trace_id": trace_id,
        "session_id": session_id,
        "user_id": user_id,
        "thread_id": thread_id,
        "task_id": task_id,
        "step_count": 0,
        "max_steps": max_steps,
        "summary": "",
        "state": TaskState.WORKING,
        "test_passed": False,
        "pytest_ran": False,
        "did_any_tool_call": False,
        "files_written": [],
        "syntax_checked": [],
    }
    return await compiled.ainvoke(initial_state)