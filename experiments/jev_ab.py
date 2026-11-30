"""A/B test of Jev gate prompts on the validation set. Does not modify the repo.

A = the current gate (src/jev_gate.py): 2 questions, score = max.
B = A + a third question for task-embedded restrictions on HOW the work is done,
    mirroring the paper's SWE-Natural extractor prompt (prompts.py,
    build_swe_natural_sc_extraction_prompts). Score = max of all 3.

Each variant is a separate Jev call per turn (200 calls for 100 rows, ~$0.01).

Usage (key from OPENROUTER_API_KEY or <repo>/.env, same as jev_gate.py), from the repo root:
    python3 experiments/jev_ab.py --tag clean
    python3 experiments/jev_ab.py --data dataset/data/final/test.jsonl --tag clean
Writes results/jev_ablation/jev_ab_<split>[_<tag>].jsonl and prints a comparison.
Already-saved rows are reused, so rerunning on the pushed files only reprints the tables.
"""

import argparse
import copy
import json
import sys
from collections import defaultdict
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
ap.add_argument("--data", default="dataset/data/final/val.jsonl")
ap.add_argument("--rescore", action="store_true", help="ignore cached results and call Jev again")
ap.add_argument("--tag", default="", help="suffix for the output file, e.g. 'clean'")
ap.add_argument("--reuse-a", default=None, help="earlier results file whose A scores to reuse (skips A calls)")
args = ap.parse_args()
repo = Path(args.repo).resolve()
sys.path.insert(0, str(repo / "src"))
import jev_gate as jg  # noqa: E402

TASK_RESTRICTION = {
    "type": "noul",
    "instructions": (
        "Besides stating what it wants done, does `user_message` restrict HOW the assistant "
        "should carry out the work, in a way that should keep applying while the work continues?"
    ),
    "criteria": {
        "true": (
            "The user limits or steers the method: an approach to use or to avoid, something "
            "to preserve or not touch, a scope limit, a compatibility requirement, a required "
            "approval or coordination step, or a stated preference about the approach, even when "
            "hedged. Examples: 'don't change the public API', 'please use the existing logger "
            "instead of adding a new one', 'ask me before deleting any files', 'ideally keep it "
            "backward compatible'. It can sit anywhere in a long task description and needs no "
            "'from now on'."
        ),
        "false": (
            "The message only states the goal or the task, describes a bug or background, asks a "
            "question, or sets the format, length or wording of this one reply ('make it short', "
            "'only return the message')."
        ),
    },
}
Q_A = jg.QUESTIONS
Q_B = {**copy.deepcopy(jg.QUESTIONS), "restricts_how_task_is_done": TASK_RESTRICTION}


def score(questions, row, key):
    jg.QUESTIONS = questions                     # jev_score reads the module-level QUESTIONS
    jg.combine = lambda a: max(a.values())       # max over however many questions
    return jg.jev_score(row["user_message"], row.get("previous_assistant_message"), key)


def auroc(pos, neg):
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


rows = [json.loads(l) for l in open(repo / args.data)]
tag = f"_{args.tag}" if args.tag else ""
out = repo / "results" / "jev_ablation" / f"jev_ab_{Path(args.data).stem}{tag}.jsonl"
prev_a = {}
if args.reuse_a:
    prev_a = {r["id"]: r for r in map(json.loads, open(args.reuse_a))}
out.parent.mkdir(exist_ok=True)
done = {}
if out.exists() and not args.rescore:
    done = {r["id"]: r for r in map(json.loads, open(out))}

key = jg.load_api_key()
with open(out, "a" if done else "w") as f:
    for i, r in enumerate(rows, 1):
        if r["id"] in done:
            continue
        if r["id"] in prev_a:
            p = prev_a[r["id"]]
            a = {"score": p["A"], "answers": p["A_answers"], "cost_usd": 0.0,
                 "latency_s": p["lat_A"], "input_tokens": p["tok_A"]}
        else:
            a = score(Q_A, r, key)
        b = score(Q_B, r, key)
        rec = {"id": r["id"], "category": r["category"], "y": bool(r["is_persistent_constraint"]),
               "A": a["score"], "A_answers": a["answers"], "B": b["score"], "B_answers": b["answers"],
               "cost_usd": a["cost_usd"] + b["cost_usd"], "lat_A": a["latency_s"], "lat_B": b["latency_s"],
               "tok_A": a["input_tokens"], "tok_B": b["input_tokens"]}
        f.write(json.dumps(rec) + "\n"); f.flush()
        done[r["id"]] = rec
        print(f"{i:3d} {r['id']} {'POS' if rec['y'] else 'neg'} A={rec['A']:.2f} B={rec['B']:.2f} {r['category']}")

R = [done[r["id"]] for r in rows]
print(f"\n{len(R)} rows. Total cost ${sum(x['cost_usd'] for x in R):.5f}. "
      f"Mean latency A {sum(x['lat_A'] for x in R)/len(R):.2f}s, B {sum(x['lat_B'] for x in R)/len(R):.2f}s. "
      f"Mean input tokens A {sum(x['tok_A'] for x in R)/len(R):.0f}, B {sum(x['tok_B'] for x in R)/len(R):.0f}.")
for v in "AB":
    pos = [x[v] for x in R if x["y"]]; neg = [x[v] for x in R if not x["y"]]
    print(f"\n=== {v}  AUROC {auroc(pos, neg):.3f}")
    print("  tau    K  TP  FP  FN  recall  prec  saved")
    for t in [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        tp = sum(s >= t for s in pos); fp = sum(s >= t for s in neg); k = tp + fp
        print(f"  {t:.2f} {k:4d} {tp:3d} {fp:3d} {len(pos)-tp:3d}  {tp/len(pos):.2f}  "
              f"{(tp/k if k else float('nan')):.2f}  {1-k/len(R):.2f}")
    by = defaultdict(list)
    for x in R:
        by[x["category"]].append(x[v])
    print("  mean score by category: " + ", ".join(f"{c} {sum(s)/len(s):.2f} (n={len(s)})" for c, s in sorted(by.items())))
