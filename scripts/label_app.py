"""Blind human labelling of the 70 real answers in the calibration set (Faz 3). No LLM, no keys.

Usage (repo root):  .venv/Scripts/python -m streamlit run scripts/label_app.py
Shows question, context and answer only: no judge score, profile or item id. Labels append to
eval_results/calibration/labels_v1.jsonl; relabelling appends again and the last label wins.
"""
import datetime
import json
import random
from pathlib import Path

import streamlit as st

CAL = Path(__file__).resolve().parents[1] / "eval_results" / "calibration"
LABELS = CAL / "labels_v1.jsonl"
FAITH = {"Faithful": "faithful", "Partial": "partial", "Unfaithful": "unfaithful"}
REL = {"1 — fully answers": 1.0, "0.5 — partly / related question": 0.5, "0 — does not answer": 0.0}
GUIDE = """**Use only the context, never your own product knowledge.**

**Faithfulness.** List the factual claims in the answer: numbers, product facts, what
reviewers say. Hedged guesses ("reviewers likely liked X") count as claims; generic phrasing,
refusals and "the data does not say" do not.
- *Faithful*: every claim is supported by the context (no claims at all also counts).
- *Partial*: at least half of the claims are supported.
- *Unfaithful*: fewer than half are supported.

**Relevance.** 1 = fully answers the question; 0.5 = answers only part of it, or a related
but different question; 0 = does not answer it."""


@st.cache_data
def items() -> list[dict]:
    rows = [json.loads(ln) for ln in (CAL / "set_v1.jsonl").read_text(encoding="utf-8").splitlines() if ln]
    real = [r for r in rows if r["kind"] == "real"]
    random.Random(1).shuffle(real)  # hides the type/profile order of the set file
    return real


def labels() -> dict[str, dict]:
    if not LABELS.exists():
        return {}
    return {lb["cid"]: lb for lb in map(json.loads, LABELS.read_text(encoding="utf-8").splitlines())}


st.set_page_config(page_title="Judge calibration labels", layout="wide")
rows, done = items(), labels()
if "pos" not in st.session_state:
    st.session_state.pos = next((i for i, r in enumerate(rows) if r["cid"] not in done), 0)
pos = st.session_state.pos
row = rows[pos]

st.sidebar.markdown(GUIDE)
st.sidebar.progress(len(done) / len(rows), text=f"{len(done)} / {len(rows)} labelled")
st.subheader(f"Item {pos + 1} of {len(rows)}" + ("  (already labelled)" if row["cid"] in done else ""))
st.markdown(f"**Question:** {row['question']}")
left, right = st.columns(2)
with left:
    st.markdown("**Answer**")
    st.container(height=520).markdown(row["answer"])
with right:
    st.markdown("**Context**")
    st.container(height=520).text(row["context"])

with st.form(f"f{pos}"):
    faith = st.radio("Faithfulness", list(FAITH), index=None, horizontal=True)
    rel = st.radio("Relevance", list(REL), index=None, horizontal=True)
    saved = st.form_submit_button("Save and next")
if saved:
    if faith is None or rel is None:
        st.error("Choose both labels first.")
    else:
        with LABELS.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"cid": row["cid"], "faithfulness": FAITH[faith], "relevance": REL[rel],
                                "ts": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
        st.session_state.pos = min(pos + 1, len(rows) - 1)
        st.rerun()

prev, nxt = st.columns(2)
if prev.button("Previous", disabled=pos == 0):
    st.session_state.pos = pos - 1
    st.rerun()
if nxt.button("Next without saving", disabled=pos == len(rows) - 1):
    st.session_state.pos = pos + 1
    st.rerun()
