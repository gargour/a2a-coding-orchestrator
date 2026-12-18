import asyncio
from agents.dev_agent.graph import run_dev_workflow


async def main() -> None:
    res = await run_dev_workflow(
        "Inspect demo-repo files and run pytest with args='-q' to verify existing tests pass.",
        "tr-01",
        "sess-01",
        "user-01",
        "th-01",
        "task-01",
    )
    print("STATE:", res["state"])
    print("TEST_PASSED:", res["test_passed"])
    print("STEPS:", res["step_count"])
    print("SUMMARY:", res["summary"])


asyncio.run(main())