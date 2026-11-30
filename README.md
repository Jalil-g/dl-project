# Selective Persistent Constraint Extraction with Jev

Cornell Tech CS 5787 Deep Learning, final project (Fall 2026).
Team: Rahul Devasia, Jalil Jabbarli, Tejas Mutneja.

**Final report:** [`report/FinalReportDL.pdf`](report/FinalReportDL.pdf)

## What this project does

Long LLM conversations get compacted (old turns are summarized), and rules the user set
earlier ("always answer in metric units") can be lost. The paper
[*Lost in Context Compaction*](https://arxiv.org/abs/2608.11242)
([code](https://github.com/ZhiqiEliWang/compaction-integrity)) fixes this with a
side-constraint extractor: an LLM call on **every** user message that writes standing
rules into a registry that survives compaction.

Most messages contain no rule, so most of those calls find nothing. We put a cheap
yes/no gate, **Jev** (`typesafe/jev-1.14`), in front of the extractor. Jev scores each
message; only messages scoring at least a threshold τ go to the extractor. τ is chosen
on the validation set so that recall stays ≥ 0.95, then fixed for test.

**Results on the 200-message test set (τ = 0.05):**

| | Always-on baseline | Jev-gated |
|---|---|---|
| Extractor calls | 200 | 146 (27% fewer) |
| Prompt tokens | 343,978 | 253,828 (26% fewer) |
| Gate recall on labeled rules | n/a | 0.976 (81 of 83) |
| Extractor detections kept | 42 | 42 (identical) |
| Sequential time (local Qwen) | 743.3 s | 767.9 s |

The gate keeps every detection while skipping about a quarter of the calls. With a fast
local extractor it does not save time; it saves money once one extractor call costs more
than about $0.000144. Full results: [`results/eval/summary.md`](results/eval/summary.md).

## Repository layout

| Path | What it is |
|---|---|
| `dataset/` | Builds the labeled val/test sets from CONPACT, SWE-Natural and WildChat; built files in `dataset/data/final/`. See [`dataset/README.md`](dataset/README.md) |
| `sc_baseline.py`, `sc_common.py` | The paper's side-constraint extractor (Qwen3.5-9B), registry, runners and model runtimes. See [`BASELINE_README.md`](BASELINE_README.md) |
| `src/jev_gate.py` | The Jev gate (two yes/no questions, score = max) |
| `experiments/` | Rebuilds the class-run inputs, scores them with Jev, replays the gated pipeline, and the A/B ablation |
| `evaluation/` | Threshold selection, metrics, baseline comparison and plots. See [`evaluation/README.md`](evaluation/README.md) |
| `results/` | Saved outputs of every step (Jev scores, gated replay, evaluation, ablation) |
| `report/` | Final report: LaTeX source and compiled PDF |
| `tests/` | Unit tests for the extractor, dataset adapter and Ollama runtime |

Background notes: [`PROJECT.md`](PROJECT.md) (project plan),
[`BASELINE_CLASS_RESULTS.md`](BASELINE_CLASS_RESULTS.md) (baseline run),
[`JEV_CLASS_REPLAY.md`](JEV_CLASS_REPLAY.md) (gated replay),
[`JEV_ABLATION.md`](JEV_ABLATION.md) (variant A vs. B),
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) (upstream sources).

## Setup

- Python 3.11 or newer.
- Python packages:
  ```bash
  python -m pip install -r dataset/requirements.txt   # dataset build: pyarrow, huggingface_hub
  python -m pip install requests matplotlib            # Jev scoring and evaluation plots
  ```
  The extractor and tests use only the standard library.
- Only for re-running the baseline: [Ollama](https://ollama.com) 0.40.18 with
  `qwen3.5:9b-q4_K_M` (setup in [`BASELINE_README.md`](BASELINE_README.md#local-qwen-timing-pilot)).
- Only for re-scoring with Jev: an OpenRouter key in `OPENROUTER_API_KEY`, or in a
  `.env` file at the repo root (git-ignored, never commit it).

## How to run

Run everything from the repository root. The outputs of steps 2 and 4–7 are saved in the
repo, and the baseline's per-message outputs are included in `results/class_replay/`, so
steps 1 and 7 can be run on their own without models, keys or network.

**What runs where:**

| Step | Needs | Output (already in the repo) |
|---|---|---|
| 1. Tests | nothing | — |
| 2. Build dataset | network (Hugging Face) | `dataset/data/final/` |
| 3. Baseline run | Ollama + Qwen, about 23 min on an M1 Pro | Rahul's local run folder (summarized in `BASELINE_CLASS_RESULTS.md`) |
| 4. Jev scoring | `OPENROUTER_API_KEY`, about $0.015 for 396 calls | `results/class_replay/jev_scores.jsonl` |
| 5. Gated replay | the step 3 run folder | `results/class_replay/` |
| 6. A/B ablation | `OPENROUTER_API_KEY` (saved scores are reused, so no new calls) | `results/jev_ablation/` |
| 7. Evaluation | `matplotlib` only | `results/eval/`, `results/eval_labelfix/` |

```bash
# 1. Unit tests (52 tests, offline)
python -m unittest discover -s tests -v

# 2. Build the dataset (downloads CONPACT from Hugging Face)
python dataset/build_dataset.py

# 3. Baseline: Qwen extractor on all 300 val/test messages and 6 short chats
#    (start the Ollama server first, see BASELINE_README.md)
mkdir -p runs && cp report/sections/class_baseline_worker.py runs/
export BASELINE_ROOT="$PWD"
PYTHONPATH="$PWD" python runs/class_baseline_worker.py

# 4. Score the same 396 inputs with Jev
python experiments/score_class_inputs.py --limit 3   # smoke test
python experiments/score_class_inputs.py             # all 396

# 5. Replay the gated pipeline from the saved baseline outputs and Jev scores
python experiments/gated_replay.py --baseline_run runs/class-baseline-<timestamp>

# 6. Variant A vs. B ablation (needs the key, but reuses the saved scores: no new calls)
python experiments/jev_ab.py --tag clean
python experiments/jev_ab.py --data dataset/data/final/test.jsonl --tag clean

# 7. Evaluation: threshold sweep, metrics, baseline comparison, plots
python evaluation/evaluate.py
python evaluation/evaluate.py --label_fixes val-0060=0,val-0078=0 --out results/eval_labelfix
```

## Report

The LaTeX source is in `report/` (`main.tex`, one file per section in `report/sections/`,
ACM `acmart` v2.20). The appendix lists all code. To rebuild the PDF:

```bash
cd report
pdflatex main && bibtex main && pdflatex main && pdflatex main
```
