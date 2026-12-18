import asyncio
from orchestrator.graph import run_orchestrator_task


async def main() -> None:
    res = await run_orchestrator_task(
        'Run pytest on demo-repo with args="-q".',
        "tr-201",
        "s-01",
        "u-01",
        "th-01",
        "t-201",
    )
    print("STATE:", res["state"])
    print("ARTIFACTS:", res["artifacts"])
    print("SUMMARY:", res["summary"])


asyncio.run(main())