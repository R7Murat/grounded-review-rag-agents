"""Judge calibration (Faz 3): agreement of Gemini, Qwen and the human labels on set_v1.

Usage (repo root):  python eval/calibrate.py   -> eval_results/judge_calibration_v1.json
Three-level scales, fixed before labelling. Faithfulness: judge score 1.0 = faithful (2),
>= 0.5 = partial (1), < 0.5 = unfaithful (0). Relevance: 0 / 0.5 / 1 -> 0 / 1 / 2.
Both three-level metrics use the 70 real answers only: a corrupted answer with one invented
claim among many supported ones is "partial" on this scale, so it has no fixed level.
"faithful_binary" (fully faithful or not) uses all 100: every corrupted answer is not.
Kappa is linear-weighted (plain Cohen's kappa when binary); 95% CI by resampling items
(B=10000, seed 0, percentile).
"""
import datetime
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAL = ROOT / "eval_results" / "calibration"
RAW = ROOT / "eval_results" / "raw"
QWEN = "qwen3.8-27b"
B, SEED = 10_000, 0
HUMAN_FAITH = {"faithful": 2, "partial": 1, "unfaithful": 0}


def faith_level(score: float) -> int:
    return 2 if score == 1.0 else 1 if score >= 0.5 else 0


def rel_level(score: float) -> int:
    return int(score * 2)


def weighted_kappa(a: list[int], b: list[int], k: int = 3) -> float | None:
    """Linear-weighted Cohen's kappa; None when expected agreement is 1 (no variation)."""
    n = len(a)
    w = [[1 - abs(i - j) / (k - 1) for j in range(k)] for i in range(k)]
    po = sum(w[x][y] for x, y in zip(a, b)) / n
    pa = [a.count(i) / n for i in range(k)]
    pb = [b.count(j) / n for j in range(k)]
    pe = sum(pa[i] * pb[j] * w[i][j] for i in range(k) for j in range(k))
    return None if pe == 1 else (po - pe) / (1 - pe)


def agreement(a: list[int], b: list[int], k: int = 3) -> dict:
    rng = random.Random(SEED)
    idx = range(len(a))
    boots = []
    for _ in range(B):
        s = rng.choices(idx, k=len(a))
        if (kp := weighted_kappa([a[i] for i in s], [b[i] for i in s], k)) is not None:
            boots.append(kp)
    boots.sort()
    kappa = weighted_kappa(a, b, k)
    return {"n": len(a), "exact_agreement": round(sum(x == y for x, y in zip(a, b)) / len(a), 3),
            "weighted_kappa": round(kappa, 3) if kappa is not None else None,
            "ci95": [round(boots[int(0.025 * len(boots))], 3),
                     round(boots[int(0.975 * len(boots)) - 1], 3)] if boots else None,
            "confusion": [[sum(x == i and y == j for x, y in zip(a, b)) for j in range(k)]
                          for i in range(k)]}


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln]


def judge_scores(rows: list[dict], second: bool) -> dict[str, dict]:
    """cid -> judge row; real answers reuse the Faz 2 run-1 scores, corrupted ones corrupt_v1."""
    out = {}
    for r in rows:
        if r["kind"] == "real":
            path = (RAW / "second_judge" / f"{r['source']}.{QWEN}.jsonl" if second
                    else RAW / f"{r['source']}.judge.jsonl")
            key = r["id"]
        else:
            path = (CAL / "second_judge" / f"corrupt_v1.{QWEN}.jsonl" if second
                    else CAL / "corrupt_v1.judge.jsonl")
            key = r["cid"]
        found = {j["id"]: j for j in _jsonl(path)} if path.exists() else {}
        if key in found and "judge_error" not in found[key]:
            out[r["cid"]] = found[key]
    return out


def main():
    rows = _jsonl(CAL / "set_v1.jsonl")
    lpath = CAL / "labels_v1.jsonl"
    labels = {lb["cid"]: lb for lb in _jsonl(lpath)} if lpath.exists() else {}  # last label wins
    raters = {"gemini": judge_scores(rows, False), "qwen": judge_scores(rows, True)}
    faith = {name: {c: faith_level(j["faithfulness"]) for c, j in s.items()}
             for name, s in raters.items()}
    rel = {name: {c: rel_level(j["relevance"]) for c, j in s.items()}
           for name, s in raters.items()}
    faith["human"] = {c: HUMAN_FAITH[lb["faithfulness"]] for c, lb in labels.items()}
    rel["human"] = {c: rel_level(lb["relevance"]) for c, lb in labels.items()}
    real = {r["cid"] for r in rows if r["kind"] == "real"}
    # Binary on all 100: fully faithful (1) or not (0); corrupted answers are never faithful.
    binary = {name: {c: int(v == 2) for c, v in d.items()} for name, d in faith.items()}
    if labels:  # without human labels there is no human rater, not a constant one
        binary["human"] |= {r["cid"]: 0 for r in rows if r["kind"] == "corrupt"}
    faith = {name: {c: v for c, v in d.items() if c in real} for name, d in faith.items()}
    rel = {name: {c: v for c, v in d.items() if c in real} for name, d in rel.items()}

    result = {"kind": "judge_calibration", "date": datetime.date.today().isoformat(),
              "set": "eval_results/calibration/set_v1.jsonl", "method": __doc__.split("Three")[1],
              "n_set": len(rows), "n_human_labels": len(labels), "pairs": {}}
    for metric, data, k in (("faithfulness", faith, 3), ("relevance", rel, 3),
                            ("faithful_binary", binary, 2)):
        for x, y in (("gemini", "human"), ("qwen", "human"), ("gemini", "qwen")):
            shared = sorted(data[x].keys() & data[y].keys())
            if not shared:
                continue
            res = agreement([data[x][c] for c in shared], [data[y][c] for c in shared], k)
            res["disagreements"] = [c for c in shared if data[x][c] != data[y][c]]
            result["pairs"][f"{metric}:{x}-{y}"] = res
    corrupt = [r["cid"] for r in rows if r["kind"] == "corrupt"]
    result["corruption_detected"] = {
        name: {"n": sum(c in binary[name] for c in corrupt),
               "detected": sum(binary[name].get(c, 1) == 0 for c in corrupt)}
        for name in ("gemini", "qwen")}
    out = ROOT / "eval_results" / "judge_calibration_v1.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for name, res in result["pairs"].items():
        print(f"{name:28s} n={res['n']:3d} exact={res['exact_agreement']} "
              f"kappa={res['weighted_kappa']} ci={res['ci95']}")
    print("corruption detected:", result["corruption_detected"])
    print("->", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
