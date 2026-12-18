import asyncio
import os
import sys
import uuid
import streamlit as st
from orchestrator.graph import (
    get_thread_state,
    resume_orchestrator_task,
    run_orchestrator_task,
)
from shared.a2a_models import TaskState
from shared.observability import get_langfuse_client

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

st.set_page_config(page_title="Multi-Agent Coding Orchestrator", layout="wide")
st.title("Multi-Agent Coding Orchestrator")

if "thread_id" not in st.session_state:
    st.session_state.thread_id = f"th-{uuid.uuid4().hex[:8]}"
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "last_instruction" not in st.session_state:
    st.session_state.last_instruction = 'Run pytest on demo-repo with args="-q".'

langfuse_client = get_langfuse_client()
use_postgres = os.getenv("USE_POSTGRES_CHECKPOINTER", "false").strip().lower() in {
    "1",
    "true",
    "yes",
}
st.caption(
    f"Observability (Langfuse): {'enabled' if langfuse_client is not None else 'disabled (no keys)'} | "
    f"Checkpointer: {'PostgreSQL (AsyncPostgresSaver)' if use_postgres else 'In-memory (MemorySaver)'}"
)

col1, col2 = st.columns(2)
with col1:
    thread_id = st.text_input("Thread ID", value=st.session_state.thread_id)
    st.session_state.thread_id = thread_id
with col2:
    task_id = st.text_input("Task ID", value=f"t-{uuid.uuid4().hex[:6]}")

instruction = st.text_area(
    "Instruction",
    value=st.session_state.last_instruction,
    height=100,
)

btn_col1, btn_col2 = st.columns([1, 1])
with btn_col1:
    if st.button("Run Task", type="primary"):
        st.session_state.last_instruction = instruction
        trace_id = f"tr-{uuid.uuid4().hex[:8]}"
        with st.spinner("Executing orchestrator workflow..."):
            res = asyncio.run(
                run_orchestrator_task(
                    instruction=instruction,
                    trace_id=trace_id,
                    session_id="ui-session",
                    user_id="ui-user",
                    thread_id=thread_id,
                    task_id=task_id,
                    approved=False,
                )
            )
        st.session_state.last_result = res

with btn_col2:
    if st.button("Load Thread State"):
        with st.spinner(f"Loading checkpoint for {thread_id}..."):
            saved = asyncio.run(get_thread_state(thread_id))
        if saved:
            st.session_state.last_result = saved
            if saved.get("instruction"):
                st.session_state.last_instruction = saved["instruction"]
            st.success(f"Loaded saved state for thread `{thread_id}`.")
        else:
            st.info(f"No saved state found for thread `{thread_id}`.")

last_res = st.session_state.last_result
if last_res is not None:
    state_val = last_res.get("state")
    state_str = state_val.value if isinstance(state_val, TaskState) else str(state_val)

    st.subheader("Result")
    st.write(f"**State:** `{state_str}`")
    st.write(f"**Summary:** {last_res.get('summary', '')}")
    st.json(last_res.get("artifacts", {}))

    if state_str == TaskState.INPUT_REQUIRED.value:
        st.warning("Human approval required before running this instruction.")
        if st.button("Approve & Resume"):
            with st.spinner("Resuming approved task from checkpoint..."):
                res = asyncio.run(
                    resume_orchestrator_task(
                        thread_id=st.session_state.thread_id,
                        approved=True,
                    )
                )
            st.session_state.last_result = res
            st.rerun()