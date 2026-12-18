import asyncio
from mcp_servers.code_sandbox_lsp_mcp.server import list_files, run_pytest
from shared.llm import get_chat_model

print("1. list_files:", list_files(), flush=True)
print("2. run_pytest:", run_pytest("-q"), flush=True)

async def test_llm():
    llm = get_chat_model(temperature=0.0)
    resp = await llm.ainvoke("Reply with just OK")
    print("3. llm:", repr(resp.content), flush=True)

asyncio.run(test_llm())