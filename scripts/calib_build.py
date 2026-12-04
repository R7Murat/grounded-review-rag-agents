"""Build the judge calibration set (Faz 3): 70 real answers + 30 deliberately corrupted ones.

Usage (repo root):  python scripts/calib_build.py
Real answers: run-1 answers of both profiles that both judges already scored, sampled per
(type, profile) cell in proportion (largest remainder, seed 0). Corrupted answers: a changed
number or an appended claim absent from the context, 5 + 5 per type; labelled unfaithful
without a human.
Deterministic, no LLM calls. Writes eval_results/calibration/set_v1.jsonl and corrupt_v1.jsonl
(the corrupted rows in raw-file shape, for eval/judge.py).
"""
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "eval_results" / "raw"
OUT = ROOT / "eval_results" / "calibration" / "set_v1.jsonl"
N_REAL, PER_TYPE_EACH, SEED = 70, 5, 0  # 5 number + 5 claim per judged type
JUDGED = {"rag", "analyst", "hybrid"}
NUMBER = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![\w.,]\d|\w)")
# Appended claims; one is used only if its keyword never occurs in the context.
CLAIMS = [("fire", "Several reviewers also report that the unit caught fire within the first week."),
          ("refund", "Most reviewers add that the seller refunded them without asking for a return."),
          ("bluetooth", "Many reviewers praise its Bluetooth app as the main reason to buy it."),
          ("recall", "Reviewers note that the product was recalled by the manufacturer in 2019."),
          ("warranty", "Reviewers consistently mention a ten-year warranty on the motor.")]


def pool() -> list[dict]:
    lines = (ROOT / "eval" / "golden_v2.jsonl").read_text(encoding="utf-8").splitlines()
    golden = {q["id"]: q["question"] for q in map(json.loads, filter(None, lines))}
    rows = []
    for profile in ("cloud", "local"):
        for r in map(json.loads, (RAW / f"v3_{profile}_low_r1.jsonl").read_text(encoding="utf-8").splitlines()):
            if r["type"] in JUDGED and r.get("final_answer"):
                rows.append({"source": f"v3_{profile}_low_r1", "id": r["id"], "type": r["type"],
                             "profile": profile, "question": golden[r["id"]],
                             "context": r["context"], "answer": r["final_answer"]})
    return rows


def stratified(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    cells: dict[tuple, list] = {}
    for r in rows:
        cells.setdefault((r["type"], r["profile"]), []).append(r)
    quota = {k: len(v) * n / len(rows) for k, v in sorted(cells.items())}
    take = {k: int(q) for k, q in quota.items()}
    for k in sorted(quota, key=lambda k: quota[k] - take[k], reverse=True)[:n - sum(take.values())]:
        take[k] += 1
    return [r for k in sorted(cells) for r in rng.sample(cells[k], take[k])]


def change_number(answer: str, context: str, rng: random.Random) -> str | None:
    spots = [m for m in NUMBER.finditer(answer) if float(m.group().replace(",", "")) > 0]
    rng.shuffle(spots)
    for m in spots:
        old = m.group()
        if "." in old:
            new = f"{float(old) + 0.7:.{len(old.split('.')[1])}f}"
        else:
            n = int(old.replace(",", ""))
            n = n + 3 if 1990 <= n <= 2030 else n * 2 + 3  # plausible year shift
            new = f"{n:{',' if ',' in old else ''}}"
        if new not in context:
            return answer[:m.start()] + new + answer[m.end():]
    return None


def add_claim(answer: str, context: str, rng: random.Random) -> str | None:
    for keyword, claim in rng.sample(CLAIMS, len(CLAIMS)):
        if keyword not in context.lower() and keyword not in answer.lower():
            return answer.rstrip() + "\n\n" + claim
    return None


def main():
    rng = random.Random(SEED)
    rows = pool()
    real = stratified(rows, N_REAL, rng)
    out = [r | {"kind": "real"} for r in real]
    for t in sorted(JUDGED):
        bases = [r for r in rows if r["type"] == t]
        rng.shuffle(bases)
        made = []
        for kind, fn in (("number", change_number), ("claim", add_claim)):
            # Types with too few changeable numbers fill the gap with appended claims.
            target = PER_TYPE_EACH if kind == "number" else 2 * PER_TYPE_EACH - len(made)
            for base in bases:
                if sum(k == kind for k in made) >= target:
                    break
                if bad := fn(base["answer"], base["context"], rng):
                    out.append(base | {"kind": "corrupt", "corruption": kind, "answer": bad,
                                       "auto_faithfulness": "unfaithful"})
                    made.append(kind)
            bases = bases[::-1]  # claims start from the other end, so bases rarely repeat
        assert len(made) == 2 * PER_TYPE_EACH, (t, made)
    for i, r in enumerate(out, 1):
        r["cid"] = f"c{i:03d}"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    # Raw-file shape for eval/judge.py; real answers keep their Faz 2 run-1 scores.
    judge_in = [{"id": r["cid"], "type": r["type"], "question": r["question"],
                 "context": r["context"], "final_answer": r["answer"]}
                for r in out if r["kind"] == "corrupt"]
    (OUT.parent / "corrupt_v1.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in judge_in), encoding="utf-8")
    print("->", OUT.relative_to(ROOT), len(out), "rows;", len(judge_in), "to judge")


if __name__ == "__main__":
    main()
