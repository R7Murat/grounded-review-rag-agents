"""Router-only regression check on golden set v2: one router call per question, no answers.

Usage (repo root, PYTHONPATH=src):  python scripts/route_check.py
Cheap guard for router prompt changes; the full eval (eval/run_eval.py) remains the measurement.
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

os.environ["FALLBACK_MODEL"] = ""  # primary model only
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import harness  # noqa: E402
import copilot.graph as graph  # noqa: E402
import copilot.llm as llm  # noqa: E402
from copilot.config import PRIMARY_MODEL, PROFILE  # noqa: E402

GOLDEN = harness.ROOT / "eval" / "golden_v2.jsonl"
ROUTES = {"sql", "rag", "analyst", "hybrid", "reject"}


def expected_routes(item: dict) -> set[str] | None:
    """None: injection items that only check the answer, not the route."""
    if item.get("expected_route"):
        return {item["expected_route"]}
    return set(item["checks"]["route_in"]) if "route_in" in item.get("checks", {}) else None


def main():
    harness.install_quota_guard(llm)
    items = [json.loads(ln) for ln in GOLDEN.read_text(encoding="utf-8").splitlines() if ln]
    ok, misses = Counter(), []
    for item in (i for i in items if expected_routes(i) is not None):
        harness.wait_for_tokens(1000)
        route = llm.ask_llm(graph.ROUTER_PROMPT, item["question"]).strip().lower()
        route = route if route in ROUTES else "rag"  # same normalization as supervisor_node
        hit = route in expected_routes(item)
        ok[item["type"], hit] += 1
        if not hit:
            misses.append((item["id"], route))
    print(f"{PROFILE} {PRIMARY_MODEL}")
    for t in sorted({t for t, _ in ok}):
        print(f"{t:10s} {ok[t, True]}/{ok[t, True] + ok[t, False]}")
    print("misses:", misses or "none")


if __name__ == "__main__":
    main()
