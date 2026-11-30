# Evaluation (Person 3)

`evaluate.py` turns the Jev scores into every number, table and figure for the report.

**Input:**
- Jev scores: `results/class_replay/jev_scores.jsonl` (from `experiments/score_class_inputs.py`, one file, a `split` field per row), or the older per-split files `results/jev_<split>_n0.jsonl` / `results/jev_scores/<split>.jsonl`. Field `jev_score`.
- Labels and message text: `dataset/data/final/`, joined by `id`.
- Optional, for the baseline comparison: `results/class_replay/gated_messages.jsonl` (from `experiments/gated_replay.py`): the baseline's prediction, tokens and latency per message.

**Run** from the repo root:

```bash
pip install matplotlib
python evaluation/evaluate.py
# with the two known label errors corrected (val-0060, val-0078), written to a separate folder:
python evaluation/evaluate.py --label_fixes val-0060=0,val-0078=0 --out results/eval_labelfix
# with a hosted extractor price, for a dollar comparison:
python evaluation/evaluate.py --extractor_cost_usd <cost> --extractor_latency_s <seconds>
```

**Protocol:** the threshold τ is the highest value in the grid (0.05, 0.1, 0.2, …, 0.9; same as `sweep_thresholds.py`) whose **val** recall is at least 0.95 (`--target_recall`). It is then fixed for test, and is never tuned on test.

**Output** in `results/eval/`:

| File | What |
|---|---|
| `summary.md` | All tables, plus gated vs. always-on baseline on val and test (calls, tokens, time, baseline detections kept, recall by category) when the replay file exists: val/test threshold sweeps with AUROC, the chosen τ, test results at τ, recall by category / constraint type / framing, false-alarm rate by sampling category, failure cases, Jev cost and latency, and the cost/latency comparison |
| `metrics.json` | The same numbers, machine-readable |
| `sweep_val.csv`, `sweep_test.csv` | One row per threshold |
| `tradeoff.png` | Recall vs. share of extractor calls saved, val and test, chosen τ circled |
| `threshold.png` | Precision, recall and calls saved vs. τ on test |

**Definitions** (a turn is sent to the extractor when its score ≥ τ):
- precision = TP / (TP + FP); recall = TP / (TP + FN)
- calls saved = 1 − extractor calls / turns
- AUROC = probability that a random constraint turn scores above a random non-constraint turn
- cost: baseline = N × C_extractor; gated = N × C_jev + K × C_extractor (K = extractor calls)
- break-even: gating saves money only if C_extractor > C_jev / calls saved
- latency: sequential (gate, then extractor), so gated = N × L_jev + K × L_extractor

Cost and latency are computed on test. The labeled val/test sets are enriched with constraints (28% and 42% positive), so calls saved there understate real savings.

Threshold-sweep counts were checked to match `experiments/sweep_thresholds.py` exactly on the same scores.
