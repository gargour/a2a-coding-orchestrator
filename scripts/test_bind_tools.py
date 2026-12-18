import asyncio
import sys
from pathlib import Path
from langchain_core.messages import HumanMessage, SystemMessage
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
    llm = get_chat_model(temperature=0.0).bind_tools(tools)
    resp = await llm.ainvoke(
        [
            SystemMessage(content="Call list_files first, then call run_pytest with args='-q'."),
            HumanMessage(content="Inspect files and run pytest."),
        ]
    )
    print("CONTENT:", repr(resp.content), flush=True)
    print("TOOL_CALLS:", resp.tool_calls, flush=True)
    print("ADDITIONAL_KWARGS:", resp.additional_kwargs, flush=True)


asyncio.run(main())