import asyncio
from orchestrator.graph import run_orchestrator_task


async def main() -> None:
    blocked = await run_orchestrator_task(
        "Delete old files and deploy",
        "tr-301",
        "s-01",
        "u-01",
        "th-hitl-1",
        "t-301",
        approved=False,
    )
    print("BLOCKED STATE:", blocked["state"], "| SUMMARY:", blocked["summary"])

    allowed = await run_orchestrator_task(
        'Run pytest on demo-repo with args="-q".',
        "tr-302",
        "s-01",
        "u-01",
        "th-hitl-2",
        "t-302",
        approved=False,
    )
    print("ALLOWED STATE:", allowed["state"], "| ARTIFACTS:", allowed["artifacts"])


asyncio.run(main())