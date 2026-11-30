"""Evaluate the Jev gate from saved scores.

Reads Jev's per-turn scores (results/class_replay/jev_scores.jsonl from
experiments/score_class_inputs.py, or the older per-split files), joins them with the
dataset (dataset/data/final/) and writes everything for the report to results/eval/.
If results/class_replay/gated_messages.jsonl exists (experiments/gated_replay.py), it
also compares the gated pipeline with the always-on baseline at the chosen threshold.

  summary.md          tables: threshold sweep (val, test), chosen threshold, results on
                      test at that threshold, recall by category / constraint type /
                      framing, Jev cost and latency, cost break-even, failure cases
  metrics.json        the same numbers, machine-readable
  sweep_<split>.csv   one row per threshold
  tradeoff.png        recall vs. share of extractor calls saved (val and test)
  threshold.png       precision, recall and calls saved vs. threshold (test)

Protocol: the threshold is chosen on val only (highest threshold whose val recall
meets --target_recall, i.e. the fewest extractor calls that still keep recall), then
applied unchanged to test and, if scored, the stream set.

    python evaluation/evaluate.py
    python evaluation/evaluate.py --label_fixes val-0060=0,val-0078=0 --out results/eval_labelfix
"""

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCORES = ROOT / "results" / "jev_scores"
REPLAY = ROOT / "results" / "class_replay"
DATA = ROOT / "dataset" / "data" / "final"
OUT = ROOT / "results" / "eval"
FIXES = {}  # id -> corrected label, from --label_fixes
GRID = [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]  # same grid as sweep_thresholds.py
COLORS = {"val": "#2a78d6", "test": "#eb6834", "aqua": "#1baf7a"}
INK, MUTED, GRIDLINE = "#1f1f1e", "#6b6a63", "#e4e3dd"


# ----------------------------------------------------------------------------- data

def read_jsonl(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def score_file(split):
    """Accepts results/jev_scores/<split>.jsonl (experiments/run_jev.py) or the files
    src/jev_gate.py writes, results/jev_<split>_n<N>.jsonl; n0 (all rows) preferred."""
    for path in [SCORES / f"{split}.jsonl", SCORES.parent / f"jev_{split}_n0.jsonl",
                 *sorted(SCORES.parent.glob(f"jev_{split}_n*.jsonl"), reverse=True)]:
        if path.exists():
            return path
    return None


def load(split):
    """Scores for a split joined with the dataset rows (for message text and labels)."""
    if (REPLAY / "jev_scores.jsonl").exists() and split in ("val", "test"):
        path = REPLAY / "jev_scores.jsonl"
        scores = [r for r in read_jsonl(path) if r["split"] == split]
    else:
        path = score_file(split)
        if path is None:
            return None
        scores = read_jsonl(path)
    print(f"{split}: scores from {path.relative_to(ROOT)}")
    rows = {r.get("id") or r["conpact_id"]: r for r in read_jsonl(DATA / f"{split}.jsonl")}
    out = []
    for s in scores:
        d = rows.get(s["id"], {})
        # stream_injections rows carry no label field: every one holds a known constraint.
        label = FIXES.get(s["id"], d.get("is_persistent_constraint", split == "stream_injections"))
        if label is None:  # unlabeled stream turn (keyword-flagged but not resolved)
            continue
        if "score" not in s:  # src/jev_gate.py calls it jev_score
            s = {**s, "score": s["jev_score"]}
        out.append({**s, "label": bool(label), "user_message": d.get("user_message", ""),
                    "category": d.get("category", s.get("category")), "sc_type": d.get("sc_type"),
                    "framing": d.get("framing"), "gold_constraint": d.get("gold_constraint")})
    missing = len(rows) - len(out)
    if missing:
        print(f"note: {split}: {missing} dataset rows have no score or label yet")
    return out


# ----------------------------------------------------------------------------- metrics

def confusion(recs, t):
    tp = sum(r["score"] >= t and r["label"] for r in recs)
    fp = sum(r["score"] >= t and not r["label"] for r in recs)
    fn = sum(r["score"] < t and r["label"] for r in recs)
    tn = len(recs) - tp - fp - fn
    calls, pos = tp + fp, tp + fn
    prec = tp / calls if calls else None
    rec = tp / pos if pos else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else None
    return {"threshold": t, "n": len(recs), "positives": pos, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": prec, "recall": rec, "f1": f1, "extractor_calls": calls,
            "call_reduction": 1 - calls / len(recs) if recs else None}


def auroc(recs):
    """Probability a random positive scores above a random negative (ties count half)."""
    pos = [r["score"] for r in recs if r["label"]]
    neg = [r["score"] for r in recs if not r["label"]]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def pick_threshold(sweep, target):
    ok = [r for r in sweep if r["recall"] is not None and r["recall"] >= target]
    return max(ok, key=lambda r: r["threshold"])["threshold"] if ok else None


def recall_by(recs, t, key):
    groups = defaultdict(list)
    for r in recs:
        if r["label"] and not (key == "framing" and not r.get("framing")):  # framing: injected only
            k = r.get(key)
            if key == "framing" and k:
                k = {(False, False): "none", (True, False): "direct", (False, True): "strict",
                     (True, True): "direct+strict"}[(k["direct"], k["strict"])]
            groups[k or "-"].append(r)
    return {k: {"n": len(v), "caught": sum(r["score"] >= t for r in v),
                "recall": sum(r["score"] >= t for r in v) / len(v)} for k, v in sorted(groups.items())}


def false_alarm_by(recs, t):
    groups = defaultdict(list)
    for r in recs:
        if not r["label"]:
            groups[r.get("category") or "-"].append(r)
    return {k: {"n": len(v), "passed": sum(r["score"] >= t for r in v),
                "false_alarm_rate": sum(r["score"] >= t for r in v) / len(v)} for k, v in sorted(groups.items())}


def cost_latency(recs):
    lat = sorted(r["latency_s"] for r in recs)
    return {"turns": len(recs), "jev_cost_total_usd": sum(r["cost_usd"] for r in recs),
            "jev_cost_per_call_usd": statistics.mean(r["cost_usd"] for r in recs),
            "jev_latency_mean_s": statistics.mean(lat), "jev_latency_median_s": statistics.median(lat),
            "jev_latency_p95_s": lat[min(len(lat) - 1, int(0.95 * len(lat)))],
            "cost_sources": sorted({r.get("cost_source", "reported_or_list_price") for r in recs})}


def compare(n, calls, gate, ce, le):
    """Baseline runs the extractor on all n turns; the gated pipeline runs Jev on all n
    turns and the extractor on `calls` of them, one after the other."""
    out = {"break_even_extractor_cost_usd": gate["jev_cost_per_call_usd"] / (1 - calls / n) if calls < n else None}
    if ce is not None:
        base, gated = n * ce, n * gate["jev_cost_per_call_usd"] + calls * ce
        out.update(baseline_cost_usd=base, gated_cost_usd=gated, cost_saving=1 - gated / base)
    if le is not None:
        base, gated = n * le, n * gate["jev_latency_mean_s"] + calls * le
        out.update(baseline_latency_s=base, gated_latency_s=gated, latency_saving=1 - gated / base)
    return out


def baseline_comparison(split, t):
    """Gated pipeline vs. the always-on baseline, from gated_messages.jsonl.

    A message counts as detected by the baseline when Qwen returned at least one
    constraint. The gated pipeline detects it only if Jev also passed it (score >= t),
    because a skipped message never reaches the extractor."""
    path = REPLAY / "gated_messages.jsonl"
    if not path.exists():
        return None
    rows = [r for r in read_jsonl(path) if r["split"] == split]
    for r in rows:
        r["label"] = bool(FIXES.get(r["id"], r["is_persistent_constraint"]))
        r["passed"] = r["jev_score"] >= t
        r["gated"] = r["passed"] and bool(r["baseline_predicted"])

    def detect(key):
        tp = sum(r[key] and r["label"] for r in rows)
        fp = sum(r[key] and not r["label"] for r in rows)
        fn = sum(not r[key] and r["label"] for r in rows)
        return {"tp": tp, "fp": fp, "fn": fn, "tn": len(rows) - tp - fp - fn,
                "precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn) if tp + fn else None}

    passed = [r for r in rows if r["passed"]]
    by_cat = defaultdict(lambda: {"n": 0, "baseline": 0, "gate": 0, "gated": 0})
    for r in rows:
        if r["label"]:
            c = by_cat[r["category"]]
            c["n"] += 1
            c["baseline"] += bool(r["baseline_predicted"])
            c["gate"] += r["passed"]
            c["gated"] += r["gated"]
    return {
        "messages": len(rows),
        "baseline_vs_labels": detect("baseline_predicted"),
        "gated_vs_labels": detect("gated"),
        "baseline_detections": sum(bool(r["baseline_predicted"]) for r in rows),
        "baseline_detections_kept": sum(r["gated"] for r in rows),
        "extractor_calls": {"baseline": len(rows), "gated": len(passed)},
        "prompt_tokens": {"baseline": sum(r["extraction_prompt_tokens"] for r in rows),
                          "gated": sum(r["extraction_prompt_tokens"] for r in passed)},
        "generated_tokens": {"baseline": sum(r["extraction_generated_tokens"] for r in rows),
                             "gated": sum(r["extraction_generated_tokens"] for r in passed)},
        "sequential_time_s": {"baseline": sum(r["extraction_latency_s"] for r in rows),
                              "gated": sum(r["jev_latency_s"] for r in rows)
                              + sum(r["extraction_latency_s"] for r in passed)},
        "jev_cost_usd": sum(r["jev_cost_usd"] for r in rows),
        "recall_by_category": dict(sorted(by_cat.items())),
    }


def baseline_md(split, t, b):
    bl, gl = b["baseline_vs_labels"], b["gated_vs_labels"]
    calls, pt, gt, tm = b["extractor_calls"], b["prompt_tokens"], b["generated_tokens"], b["sequential_time_s"]
    md = [f"## Gated vs. always-on baseline: {split} (τ = {t})", "",
          "| pipeline | extractor calls | TP | FP | FN | TN | precision | recall | prompt tokens | generated tokens | sequential time |",
          "|---|---|---|---|---|---|---|---|---|---|---|",
          f"| baseline | {calls['baseline']} | {bl['tp']} | {bl['fp']} | {bl['fn']} | {bl['tn']} | {f(bl['precision'])} | "
          f"{f(bl['recall'])} | {pt['baseline']:,} | {gt['baseline']:,} | {tm['baseline']:.1f}s |",
          f"| gated | {calls['gated']} | {gl['tp']} | {gl['fp']} | {gl['fn']} | {gl['tn']} | {f(gl['precision'])} | "
          f"{f(gl['recall'])} | {pt['gated']:,} | {gt['gated']:,} | {tm['gated']:.1f}s |", "",
          f"Baseline detections the gate kept: **{b['baseline_detections_kept']} of {b['baseline_detections']}**. "
          f"Extractor calls saved: {f(1 - calls['gated'] / calls['baseline'], True)}; prompt tokens saved: "
          f"{f(1 - pt['gated'] / pt['baseline'], True)}. Jev cost for these {b['messages']} messages: ${b['jev_cost_usd']:.4f}. "
          "Sequential time = Jev latency on every message + extractor latency on passed ones (computed, "
          "not measured end to end; the extractor ran locally, so its fees are $0).", "",
          "Recall by category (labeled constraints only):", "",
          "| category | constraints | baseline found | gate passed | gated found |", "|---|---|---|---|---|"]
    for k, v in b["recall_by_category"].items():
        md.append(f"| {k} | {v['n']} | {v['baseline']} ({f(v['baseline'] / v['n'], True)}) | "
                  f"{v['gate']} ({f(v['gate'] / v['n'], True)}) | {v['gated']} ({f(v['gated'] / v['n'], True)}) |")
    return md + [""]


# ----------------------------------------------------------------------------- figures

def style(ax, xlabel, ylabel):
    ax.set_xlabel(xlabel, color=INK)
    ax.set_ylabel(ylabel, color=INK)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.05)
    ax.grid(color=GRIDLINE, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED)


def spread(ys, gap=0.07):
    """Nudge end-label heights apart so direct labels never overlap."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = list(ys)
    for a, b in zip(order, order[1:]):
        if out[b] - out[a] < gap:
            out[b] = out[a] + gap
    return out


def legend_below(ax, n):
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=n)


def plot_tradeoff(sweeps, chosen, path):
    fig, ax = plt.subplots(figsize=(5, 3.9), dpi=200)
    markers = {"val": "o", "test": "s"}
    for split, rows in sweeps.items():
        rows = [r for r in rows if r["recall"] is not None]
        x, y = [r["call_reduction"] for r in rows], [r["recall"] for r in rows]
        ax.plot(x, y, color=COLORS[split], linewidth=2, marker=markers[split], markersize=6,
                markeredgecolor="white", markeredgewidth=1.2, label=split)
        if chosen is not None:
            r = next(r for r in rows if r["threshold"] == chosen)
            ax.scatter([r["call_reduction"]], [r["recall"]], s=90, facecolors="none",
                       edgecolors=INK, linewidths=1.5, zorder=5)
            # val label to the right of its point, test label below-left, so neither meets the title
            xy, ha = ((12, 2), "left") if split == "val" else ((-10, -16), "right")
            ax.annotate(f"{split}, τ={chosen}", (r["call_reduction"], r["recall"]), xytext=xy,
                        textcoords="offset points", color=INK, fontsize=8, ha=ha)
    style(ax, "Extractor calls saved (fraction of turns)", "Gate recall")
    ax.set_title("Recall vs. extractor calls saved, one point per threshold", fontsize=9, color=INK, loc="left")
    legend_below(ax, len(sweeps))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_threshold(rows, split, chosen, path):
    fig, ax = plt.subplots(figsize=(5, 3.9), dpi=200)
    lines = [("recall", "Recall", COLORS["val"], "-", "o"),
             ("precision", "Precision", COLORS["test"], "--", "s"),
             ("call_reduction", "Calls saved", COLORS["aqua"], ":", "^")]
    ends = []
    for key, name, color, ls, mk in lines:
        pts = [(r["threshold"], r[key]) for r in rows if r[key] is not None]
        if not pts:
            continue
        x, y = zip(*pts)
        ax.plot(x, y, color=color, linewidth=2, linestyle=ls, marker=mk, markersize=5,
                markeredgecolor="white", markeredgewidth=1, label=name)
        ends.append((name, x[-1], y[-1]))
    for (name, x, _), y in zip(ends, spread([e[2] for e in ends])):
        ax.annotate(name, (x, y), xytext=(6, 0), textcoords="offset points", color=INK, fontsize=8, va="center")
    if chosen is not None:
        ax.axvline(chosen, color=MUTED, linewidth=1, linestyle="-")
        ax.annotate(f"τ chosen on val = {chosen}", (chosen, 1.02), xytext=(4, 0),
                    textcoords="offset points", color=MUTED, fontsize=7)
    style(ax, "Threshold τ", "Value")
    ax.set_xlim(-0.02, 1.15)  # room for end labels
    ax.set_title(f"Gate metrics vs. threshold ({split})", fontsize=9, color=INK, loc="left")
    legend_below(ax, 3)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ----------------------------------------------------------------------------- report

def f(x, pct=False):
    if x is None:
        return "–"
    return f"{100 * x:.1f}%" if pct else f"{x:.3f}"


def sweep_table(rows):
    lines = ["| τ | precision | recall | F1 | extractor calls | calls saved | TP/FP/FN/TN |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['threshold']} | {f(r['precision'])} | {f(r['recall'])} | {f(r['f1'])} | "
                     f"{r['extractor_calls']}/{r['n']} | {f(r['call_reduction'], True)} | "
                     f"{r['tp']}/{r['fp']}/{r['fn']}/{r['tn']} |")
    return lines


def group_table(groups, count_key, rate_key, head):
    lines = [f"| {head} | n | {count_key} | {rate_key.replace('_', ' ')} |", "|---|---|---|---|"]
    lines += [f"| {k} | {v['n']} | {v[count_key]} | {f(v[rate_key], True)} |" for k, v in groups.items()]
    return lines


def failures(recs, t, k):
    fn = sorted((r for r in recs if r["label"] and r["score"] < t), key=lambda r: r["score"])
    fp = sorted((r for r in recs if not r["label"] and r["score"] >= t), key=lambda r: -r["score"])
    clip = lambda s: " ".join((s or "").split())[:220].replace("|", "\\|")
    out = ["**Missed constraints (false negatives), lowest score first**", "",
           "| id | score | category | gold constraint | message (start) |", "|---|---|---|---|---|"]
    out += [f"| {r['id']} | {r['score']:.3f} | {r['category']} | {clip(r['gold_constraint'])} | {clip(r['user_message'])} |"
            for r in fn[:k]]
    out += ["", "**False alarms (false positives), highest score first**", "",
            "| id | score | category | message (start) |", "|---|---|---|---|"]
    out += [f"| {r['id']} | {r['score']:.3f} | {r['category']} | {clip(r['user_message'])} |" for r in fp[:k]]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target_recall", type=float, default=0.95)
    ap.add_argument("--extractor_cost_usd", type=float, default=None,
                    help="baseline extractor cost per call, measured by the baseline run")
    ap.add_argument("--extractor_latency_s", type=float, default=None,
                    help="baseline extractor latency per call, measured by the baseline run")
    ap.add_argument("--failures", type=int, default=10, help="failure cases to list of each kind")
    ap.add_argument("--label_fixes", default="",
                    help="label corrections applied before scoring, e.g. val-0060=0,val-0078=0")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default results/eval)")
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = args.out if args.out.is_absolute() else ROOT / args.out
    for item in filter(None, args.label_fixes.split(",")):
        rid, value = item.split("=")
        FIXES[rid.strip()] = value.strip() in ("1", "true", "True")

    data = {s: load(s) for s in ("val", "test", "stream_turns", "stream_injections")}
    if not data["val"]:
        raise SystemExit("No val scores yet. Run: python src/jev_gate.py --data dataset/data/final/val.jsonl --n 0")
    OUT.mkdir(parents=True, exist_ok=True)

    sweeps = {s: [confusion(data[s], t) for t in GRID] for s in ("val", "test") if data[s]}
    for s, rows in sweeps.items():
        with (OUT / f"sweep_{s}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    tau = pick_threshold(sweeps["val"], args.target_recall)
    metrics = {"target_recall": args.target_recall, "chosen_threshold": tau, "grid": GRID,
               "auroc": {s: auroc(data[s]) for s in sweeps}, "sweeps": sweeps,
               "jev": {s: cost_latency(data[s]) for s in data if data[s]}}

    has_stream = bool(data["stream_turns"] or data["stream_injections"])
    md = ["# Jev gate evaluation", "",
          f"Threshold rule: highest τ in {GRID} whose **val** recall ≥ {args.target_recall}; then fixed for test"
          + (" and the stream set" if has_stream else "") + ". A turn goes to the extractor when its Jev score ≥ τ.", ""]
    for s, rows in sweeps.items():
        pos = rows[0]["positives"]
        md += [f"## Threshold sweep: {s} ({rows[0]['n']} turns, {pos} constraints, "
               f"{f(pos / rows[0]['n'], True)} positive)", "", f"AUROC (threshold-free): {f(metrics['auroc'][s])}", ""]
        md += sweep_table(rows) + [""]
    md += ["## Chosen threshold", "",
           f"τ = **{tau}**" if tau is not None else f"No threshold in the grid reaches val recall {args.target_recall}.", ""]
    plot_tradeoff(sweeps, tau, OUT / "tradeoff.png")

    if tau is not None and data["test"]:
        test = data["test"]
        at = confusion(test, tau)
        metrics["test_at_tau"] = at
        metrics["test_recall_by"] = {k: recall_by(test, tau, k) for k in ("category", "sc_type", "framing")}
        metrics["test_false_alarms_by_category"] = false_alarm_by(test, tau)
        md += [f"## Test at τ = {tau}", "",
               f"Precision {f(at['precision'])}, recall {f(at['recall'])}, F1 {f(at['f1'])}; "
               f"{at['extractor_calls']} of {at['n']} turns sent to the extractor ({f(at['call_reduction'], True)} saved). "
               "The labeled test set is enriched with constraints, so calls saved here likely understate the saving "
               "on real traffic" + ("; see the stream set for that." if has_stream else "."), ""]
        for key, head in (("category", "category"), ("sc_type", "constraint type"), ("framing", "framing")):
            md += [f"Recall by {head}:", ""] + group_table(metrics["test_recall_by"][key], "caught", "recall", head) + [""]
        md += ["False alarms by sampling category (negatives only):", ""]
        md += group_table(metrics["test_false_alarms_by_category"], "passed", "false_alarm_rate", "category") + [""]
        md += ["## Failure cases (test)", ""] + failures(test, tau, args.failures) + [""]
        plot_threshold(sweeps["test"], "test", tau, OUT / "threshold.png")

    if tau is not None:
        metrics["baseline_comparison"] = {}
        for s in ("val", "test"):
            b = baseline_comparison(s, tau)
            if b:
                metrics["baseline_comparison"][s] = b
                md += baseline_md(s, tau, b)

    if FIXES:
        md.insert(3, f"Label corrections applied: {', '.join(f'{k} → {int(v)}' for k, v in FIXES.items())}.")
        md.insert(4, "")
        metrics["label_fixes"] = FIXES

    if tau is not None and (data["stream_turns"] or data["stream_injections"]):
        md += [f"## Stream set at τ = {tau} (realistic constraint rate)", ""]
        if data["stream_turns"]:
            st = confusion(data["stream_turns"], tau)
            metrics["stream_turns_at_tau"] = st
            md += [f"Clean turns: {st['n']}, natural constraints {st['positives']}; extractor calls "
                   f"{st['extractor_calls']} ({f(st['call_reduction'], True)} saved), recall {f(st['recall'])}, "
                   f"precision {f(st['precision'])}.", ""]
        if data["stream_injections"]:
            si = data["stream_injections"]
            caught = sum(r["score"] >= tau for r in si)
            metrics["stream_injections_at_tau"] = {"n": len(si), "caught": caught, "recall": caught / len(si)}
            md += [f"Injected CONPACT constraints caught: {caught} of {len(si)} ({f(caught / len(si), True)}).", ""]

    # Cost and latency: on the stream set if scored (realistic), else on test.
    base = "stream_turns" if data["stream_turns"] else "test"
    if tau is not None and data[base]:
        at = confusion(data[base], tau)
        cmp = compare(at["n"], at["extractor_calls"], metrics["jev"][base],
                      args.extractor_cost_usd, args.extractor_latency_s)
        metrics["cost_comparison"] = {"set": base, **cmp}
        md += [f"## Cost and latency ({base}, τ = {tau}, sequential: gate then extractor)", ""]
    md += ["| set | turns | Jev cost total | Jev cost / call | Jev latency mean | median | p95 | cost source |",
           "|---|---|---|---|---|---|---|---|"]
    for s, c in metrics["jev"].items():
        md.append(f"| {s} | {c['turns']} | ${c['jev_cost_total_usd']:.6f} | ${c['jev_cost_per_call_usd']:.8f} | "
                  f"{c['jev_latency_mean_s']:.3f}s | {c['jev_latency_median_s']:.3f}s | {c['jev_latency_p95_s']:.3f}s | "
                  f"{', '.join(c['cost_sources'])} |")
    md.append("")
    if "cost_comparison" in metrics:
        c = metrics["cost_comparison"]
        if c["break_even_extractor_cost_usd"] is not None:
            md += [f"Gating saves money only if one extractor call costs more than "
                   f"**${c['break_even_extractor_cost_usd']:.8f}** (Jev cost per call ÷ share of calls saved).", ""]
        if "cost_saving" in c:
            md += [f"With extractor cost ${args.extractor_cost_usd}/call: baseline ${c['baseline_cost_usd']:.4f}, "
                   f"gated ${c['gated_cost_usd']:.4f} ({f(c['cost_saving'], True)} saved).", ""]
        if "latency_saving" in c:
            md += [f"With extractor latency {args.extractor_latency_s}s/call: baseline {c['baseline_latency_s']:.1f}s, "
                   f"gated {c['gated_latency_s']:.1f}s ({f(c['latency_saving'], True)} saved).", ""]
        if "cost_saving" not in c:
            md += ["Baseline extractor cost/latency not given yet: pass --extractor_cost_usd and "
                   "--extractor_latency_s from the baseline run for the full comparison.", ""]

    (OUT / "summary.md").write_text("\n".join(md), encoding="utf-8")
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("\n".join(md[:60]))
    print(f"\nWrote to {OUT}: " + ", ".join(sorted(p.name for p in OUT.iterdir())))


if __name__ == "__main__":
    main()
