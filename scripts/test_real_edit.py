import asyncio
from agents.dev_agent.graph import run_dev_workflow


async def main() -> None:
    res = await run_dev_workflow(
        "Read app/main.py and tests/test_main.py, add a GET /ping endpoint returning {\"status\": \"pong\"} in app/main.py, add a unit test test_ping in tests/test_main.py, check syntax on modified files, and run pytest with args='-q'.",
        "tr-02",
        "sess-01",
        "user-01",
        "th-01",
        "task-02",
    )
    print("STATE:", res["state"])
    print("TEST_PASSED:", res["test_passed"])
    print("STEPS:", res["step_count"])
    print("SUMMARY:", res["summary"])


asyncio.run(main())