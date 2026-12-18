import subprocess
import uuid
from shared.logging_utils import get_json_logger
from shared.observability import get_langfuse_client

logger = get_json_logger("smoke_part2")


def main() -> None:
    trace_id = str(uuid.uuid4())
    session_id = "session-local-01"
    user_id = "dev-user-1"

    logger.info(
        "Running demo-repo pytest suite",
        extra={
            "trace_id": trace_id,
            "session_id": session_id,
            "user_id": user_id,
            "agent_name": "orchestrator",
            "state": "working",
        },
    )

    result = subprocess.run(
        ["pytest", "-q"],
        cwd="demo-repo",
        capture_output=True,
        text=True,
    )
    print(result.stdout)
    if result.returncode != 0:
        print(result.stderr)
        raise SystemExit(result.returncode)

    lf = get_langfuse_client()
    if lf is not None:
        trace = lf.trace(
            id=trace_id,
            name="part2_smoke_test",
            session_id=session_id,
            user_id=user_id,
            input={"repo": "demo-repo", "check": "pytest"},
            output={"passed": True, "summary": result.stdout.strip()},
        )
        trace.span(name="pytest_execution", output={"exit_code": result.returncode})
        lf.flush()
        logger.info(
            "Trace sent to Langfuse",
            extra={
                "trace_id": trace_id,
                "session_id": session_id,
                "user_id": user_id,
                "state": "completed",
            },
        )
    else:
        logger.info("Langfuse keys not set yet; skipped remote trace flush")


if __name__ == "__main__":
    main()