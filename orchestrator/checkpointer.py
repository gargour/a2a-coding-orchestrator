import os
from typing import Any
from langgraph.checkpoint.memory import MemorySaver
from shared.config import get_settings
from shared.logging_utils import get_json_logger

logger = get_json_logger("orchestrator.checkpointer")

_MEMORY_SAVER: MemorySaver | None = None
_POSTGRES_CM: Any | None = None
_POSTGRES_SAVER: Any | None = None
_POSTGRES_SETUP_DONE: bool = False


def get_checkpointer() -> Any:
    """Return a LangGraph checkpointer (MemorySaver by default, optional Postgres)."""
    global _MEMORY_SAVER, _POSTGRES_CM, _POSTGRES_SAVER, _POSTGRES_SETUP_DONE
    settings = get_settings()
    use_postgres = os.getenv("USE_POSTGRES_CHECKPOINTER", "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    if use_postgres and settings.database_url:
        if _POSTGRES_SAVER is not None:
            return _POSTGRES_SAVER
        try:
            from langgraph.checkpoint.postgres import PostgresSaver  # type: ignore

            logger.info(
                "initializing PostgresSaver checkpointer",
                extra={"agent_name": "orchestrator", "state": "working"},
            )
            cm = PostgresSaver.from_conn_string(settings.database_url)
            saver = cm.__enter__()
            if not _POSTGRES_SETUP_DONE and hasattr(saver, "setup"):
                saver.setup()
                _POSTGRES_SETUP_DONE = True
            _POSTGRES_CM = cm
            _POSTGRES_SAVER = saver
            return _POSTGRES_SAVER
        except Exception as exc:
            logger.warning(
                f"PostgresSaver unavailable ({exc}), falling back to MemorySaver",
                extra={"agent_name": "orchestrator", "state": "working"},
            )

    if _MEMORY_SAVER is None:
        _MEMORY_SAVER = MemorySaver()
    return _MEMORY_SAVER