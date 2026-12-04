"""Streamlit UI: question -> multi-agent answer, with agent-path trace panel."""

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[2]))

import time
from pathlib import Path

import streamlit as st
from huggingface_hub import hf_hub_download, snapshot_download

# --- Fetch data on first startup (cloud deploys have no local data) ---
DATA_DIR = Path("data")
if not (DATA_DIR / "products.db").exists():
    hf_hub_download(repo_id="R7Murat/ecommerce-intel-data", filename="products.db",
                    repo_type="dataset", local_dir=DATA_DIR)
if not (DATA_DIR / "chroma").exists():
    snapshot_download(repo_id="R7Murat/ecommerce-intel-data", allow_patterns="chroma/**",
                      repo_type="dataset", local_dir=DATA_DIR)
# ----------------------------------------------------------------------

from copilot.graph import build_graph, run
from copilot.observability import setup_tracing

st.set_page_config(page_title="Grounded Review RAG Agents", page_icon="🛒", layout="wide")
st.title("🛒 Grounded Review RAG Agents")
st.caption("Multi-agent RAG over Amazon Appliances reviews (2003–2023). "
           "Routes: SQL · RAG · Analyst · Hybrid — critic-gated, source-cited.")


@st.cache_resource
def get_graph():
    setup_tracing()  # no-op unless LANGFUSE_* or OTEL_EXPORTER_OTLP_ENDPOINT is set
    return build_graph()


with st.sidebar:
    st.header("You can ask things like")
    examples = [
        "What are the 5 highest-rated stores with at least 10 products?",
        "What do users complain about regarding ice makers?",
        "How has review volume changed over the years?",
        "Which product declined the most in rating and why?",
    ]
    st.markdown("\n".join(f"- {ex}" for ex in examples))  # info only: free text is the input

q = st.text_input("Ask a question about appliance products and reviews:")

if st.button("Ask", type="primary") and q.strip():
    t0 = time.time()
    with st.spinner("Agents working..."):
        result = run(get_graph(), q.strip())
    latency = time.time() - t0

    col_a, col_t = st.columns([2, 1])
    with col_a:
        st.subheader("Answer")
        st.markdown(result["final_answer"])
    with col_t:
        st.subheader("Agent path")
        for step in result.get("trace", []):
            label = step.get("agent", "?")
            extra = step.get("route") or step.get("verdict") or step.get("action") or ""
            st.markdown(f"→ **{label}**" + (f" · `{extra}`" if extra else ""))
        st.metric("Latency", f"{latency:.1f}s")
        if result.get("critic_verdict"):
            st.caption(f"Critic: {result['critic_verdict']['verdict']}")