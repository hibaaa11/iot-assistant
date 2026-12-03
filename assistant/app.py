import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import router  # noqa: E402

st.set_page_config(page_title="D8 - IoT operations assistant", page_icon="🏭", layout="centered")

st.title("IoT operations assistant")
st.caption("Ask about machine data (database) or about procedures (documents). Everything runs locally on this laptop.")

EXAMPLES = [
    "What was the maximum temperature of machine_3 on 2026-11-20?",
    "Which machine had the highest vibration over the whole period?",
    "What should I do if machine_3 overheats?",
    "Machine_3 overheated on 2026-11-20. What was the peak and what should we do?",
    "Delete all the data of machine_2.",
    "What is the recipe for tiramisu?",
]

if "history" not in st.session_state:
    st.session_state.history = []

with st.sidebar:
    st.header("Examples")
    for example in EXAMPLES:
        if st.button(example, use_container_width=True):
            st.session_state.pending = example
    st.divider()
    st.caption("Model: llama3.2:3b (Ollama)")
    st.caption("Data: 3 machines, 02 to 23 Nov 2026")
    st.caption("Database access: read-only")
    if st.button("Clear history"):
        st.session_state.history = []


def show(result):
    with st.chat_message("assistant"):
        st.write(result["answer"])
        cols = st.columns(3)
        cols[0].metric("Route", result["route"])
        cols[1].metric("Time", f"{result['seconds']} s")
        cols[2].metric("Sources", len(result["sources"]))
        if result["sources"]:
            st.caption("Sources: " + ", ".join(result["sources"]))
        if result["sql"]:
            with st.expander("SQL used"):
                st.code(result["sql"], language="sql")
        if result["error"]:
            st.warning("Guardrail: " + result["error"])


for item in st.session_state.history:
    with st.chat_message("user"):
        st.write(item["question"])
    show(item)

typed = st.chat_input("Ask a question...")
question = typed or st.session_state.pop("pending", None)

if question:
    with st.chat_message("user"):
        st.write(question)
    with st.spinner("Thinking..."):
        try:
            result = router.ask(question)
        except Exception as exc:
            result = {"question": question, "route": "error", "answer": "Something went wrong.",
                      "sql": None, "sources": [], "error": str(exc), "seconds": 0}
    st.session_state.history.append(result)
    show(result)