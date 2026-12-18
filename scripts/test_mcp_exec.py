import asyncio
import sys
from pathlib import Path
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from shared.llm import get_chat_model


async def main() -> None:
    srv = str(Path("mcp_servers/code_sandbox_lsp_mcp/server.py").resolve())
    client = MultiServerMCPClient(
        {
            "sandbox_lsp": {
                "command": sys.executable,
                "args": [srv],
                "transport": "stdio",
            }
        }
    )
    tools = await client.get_tools()
    tool_map = {t.name: t for t in tools}
    llm = get_chat_model(temperature=0.0).bind_tools(tools)

    messages = [
        SystemMessage(content="You have tools: list_files, read_file, write_file, check_python_syntax, run_pytest. Always call run_pytest with args='-q' before giving your final answer."),
        HumanMessage(content="List files in demo-repo and run pytest."),
    ]

    for step in range(4):
        resp = await llm.ainvoke(messages)
        messages.append(resp)
        print(f"Step {step} content:", repr(resp.content), "tool_calls:", resp.tool_calls, flush=True)
        if not getattr(resp, "tool_calls", None):
            break
        for call in resp.tool_calls:
            fn = tool_map.get(call["name"])
            out = await fn.ainvoke(call.get("args", {})) if fn else f"Unknown {call['name']}"
            print(f"  -> {call['name']} result:", repr(out), flush=True)
            messages.append(ToolMessage(content=str(out), tool_call_id=call["id"]))


asyncio.run(main())