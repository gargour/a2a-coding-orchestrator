import asyncio
import sys
from pathlib import Path
from langchain_mcp_adapters.client import MultiServerMCPClient
from agents.dev_agent.graph import run_dev_workflow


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
    print("MCP TOOLS:", [t.name for t in tools])

    try:
        pytest_tool = [t for t in tools if t.name == "run_pytest"][0]
        pt_res = await pytest_tool.ainvoke({"args": "-q"})
        print("DIRECT PYTEST TYPE:", type(pt_res), "VAL:", pt_res)
    except Exception as exc:
        print("DIRECT PYTEST ERR:", repr(exc))

    try:
        res = await run_dev_workflow(
            "Call list_files and then call run_pytest with args='-q'.",
            "tr-02",
            "sess-01",
            "user-01",
            "th-01",
            "task-02",
        )
        print("STEPS:", res.get("step_count"), "TEST_PASSED:", res.get("test_passed"), "STATE:", res.get("state"))
        print("SUMMARY:", repr(res.get("summary")))
    except Exception as exc:
        print("WORKFLOW ERR:", repr(exc))


if __name__ == "__main__":
    asyncio.run(main())