# Jev gate ablation: variant A vs variant B

The original Jev runs behind the report's Jev table (`tab:jev` in `report/sections/results.tex`), run on 2026-11-15 and 2026-11-16 with `typesafe/jev-1.14` on OpenRouter.

## Gate configurations

- **Variant A** is the gate in `src/jev_gate.py`. It asks two yes/no questions, `sets_ongoing_rule` and `changes_earlier_rule`, and takes the higher score.
- **Variant B** is A plus a third question, `restricts_how_task_is_done`, which asks whether the message restricts *how* the work is done (for example "don't change the public API"). The score is the highest of the three.
  The exact wording is `TASK_RESTRICTION` in `experiments/jev_ab.py`. It mirrors the paper's SWE-Natural extractor prompt.

The script calls Jev separately for A and B on every turn, so each row has both scores.

## Files

| File | What it is |
|---|---|
| `experiments/jev_ab.py` | The A/B ablation script. It scores a split with both variants and prints AUROC, a threshold table and mean score by category. |
| `results/jev_ablation/jev_pilot_val_n10.jsonl` | Step 1, the pilot: 10 val turns (5 positive, 5 negative), variant A only, made with `src/jev_gate.py --n 10`. |
| `results/jev_ablation/jev_ab_val.jsonl` | Step 3, first try: 100 val turns, A and B, using the first B wording. |
| `results/jev_ablation/jev_ab_val_clean.jsonl` | Step 3, final: 100 val turns, A and B, using the rewritten B wording now in `jev_ab.py`. Thresholds were picked here. |
| `results/jev_ablation/jev_ab_test_clean.jsonl` | Step 4: 200 test turns, A and B, final wording, scored once with the thresholds already fixed. |

Fields in the `jev_ab_*` files:
- `id`, `category`, `y` (gold label)
- `A`, `B` (gate scores)
- `A_answers`, `B_answers` (score per question)
- `lat_A`, `lat_B` (seconds)
- `tok_A`, `tok_B` (input tokens)
- `cost_usd` (both calls)

In `jev_ab_test_clean.jsonl` and `jev_ab_val_clean.jsonl`, the A scores were reused from earlier runs with `--reuse-a`, so those rows' `cost_usd` covers the B call only.

## Check against the report

Recomputed from these files:

| File | A at 0.05: recall / FP / saved / AUROC | B at 0.80: recall / FP / saved / AUROC |
|---|---|---|
| `jev_ab_val_clean.jsonl` | 1.00 / 33 / 39% / 0.972 | 1.00 / 1 / 71% / 0.997 |
| `jev_ab_test_clean.jsonl` | 0.98 / 67 / 26% / 0.949 | 0.92 / 15 / 54% / 0.954 |
| `jev_pilot_val_n10.jsonl` | 1.00 / 3 / 20% / 0.92 | — |

These match the report table. On the first B wording (`jev_ab_val.jsonl`), B at 0.80 reached recall 0.93 on val.

## Caveats

- **The first B wording is not saved.** It paraphrased two validation turns, so it was replaced by the neutral wording in `jev_ab.py`; only its scores remain (`jev_ab_val.jsonl`).
- **Different runs from the class replay.** The class-run replay (`JEV_CLASS_REPLAY.md`, `results/class_replay/`) re-scored the same val and test turns with variant A on 2026-11-27. Those are separate calls, so the scores differ slightly (for example, 65 test false positives at 0.05 instead of 67).
