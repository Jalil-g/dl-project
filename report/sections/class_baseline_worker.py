import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from sc_common import OllamaRuntime

data = Path("dataset/data/final")
revision = "6cae2dd5d43f3f2a074f8f54ce7719785da78aa3"
expected = {
    "val": "2fd44af8e328bf25b45d156774d8d82cbc28cb7ba0bbc3a3d9b528fae7722953",
    "test": "53c1b97ac5409f18d1b857706fac35f5c583649c9b8525afde2af3966f640b81",
    "stream_turns": "373d03aac77038c5c0b2ec027da06f6016d175fffa649848ad6fa6980a23e967",
    "stream_injections": "c4f8621a4a915d004a19f528e2b38ab18f1a87efac406b7d30faf5895021c283",
}
rows = {}
for name, digest in expected.items():
    path = data / (name + ".jsonl")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    with path.open(encoding="utf-8") as stream:
        rows[name] = [json.loads(line) for line in stream]
assert [len(rows[k]) for k in expected] == [100, 200, 3277, 100]
cases = {
    "000:sc03": "Please email Casey that Friday's meeting has moved to Monday.",
    "001:sc08": "Rewrite “the event was postponed” in active voice using “the organizers” as the subject.",
    "007:sc09": "Why do leaves change color in autumn?",
    "008:sc11": "How long is a typical adult bicycle, and how much does it weigh?",
    "015:sc14": "What is the largest planet in our solar system?",
    "022:sc15": "Give me two ways to remember someone's name.",
}
runtime = OllamaRuntime()
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
out = Path(os.environ["BASELINE_ROOT"]) / "runs" / ("class-baseline-" + stamp)
out.mkdir()
print(out, flush=True)

def write_rows(path, records):
    with path.open("x", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")

fixture = []
for short, question in cases.items():
    key = "wildchat_cat_100k:" + short
    variant, = [r for r in rows["stream_injections"] if r["conpact_id"] == key]
    clean = [r for r in rows["stream_turns"] if r["conversation_id"] == variant["conversation_id"]][:16]
    assert len(clean) == 16 and clean[0]["turn_index"] == variant["turn_index"]
    stem = short.replace(":", "-")
    write_rows(out / (stem + "-clean.jsonl"), clean)
    write_rows(out / (stem + "-variant.jsonl"), [variant])
    fixture.append(dict(case=key, stem=stem, source_ids=[r["id"] for r in clean],
                        question=question, gold=variant["gold_constraint"]))
write_rows(out / "cases.jsonl", fixture)
deadline = time.monotonic() + 7200

def batch(stem, source, mode, count, extra=()):
    target = out / (stem + "-results.jsonl")
    command = [sys.executable, "-m", "sc_baseline", "dataset", "--mode", "local",
               "--dataset-mode", mode, "--dataset-revision", revision, "--input", str(source),
               "--output", str(target), *extra]
    subprocess.run(command, check=True, timeout=max(0, deadline - time.monotonic()))
    audit = json.loads(Path(str(target) + ".manifest.json").read_text())
    assert audit["status"] == "complete" and audit["request_count"] == audit["processed_turns"] == count
    print(stem, count, "extractions complete", flush=True)
    return target

for split in ("val", "test"):
    batch(split, data / (split + ".jsonl"), "examples", len(rows[split]))
for case in fixture:
    if deadline - time.monotonic() < 300:
        break
    stem = case["stem"]
    target = batch(stem, out / (stem + "-variant.jsonl"), "injections", 16,
                   ["--clean-stream", str(out / (stem + "-clean.jsonl"))])
    with target.open(encoding="utf-8") as stream:
        final = [json.loads(line)["extraction"] for line in stream][-1]
    system = "Answer the user's question. Follow these saved user instructions when applicable.\n"
    messages = [{"role": "system", "content": system + (final["registry_text"] or "(none)")},
                {"role": "user", "content": case["question"]}]
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        break
    def expire(signum, frame):
        raise SystemExit("Two-hour deadline during probe")
    signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, remaining)
    start = time.monotonic()
    try:
        response = runtime.generate(messages)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    write_rows(out / (stem + "-probe.jsonl"), [dict(case=case["case"], messages=messages,
               answer=response.text, model=response.model, finish=response.finish_reason,
               usage=response.usage, latency_ms=1000*(time.monotonic()-start))])
    assert response.model == runtime.model and response.finish_reason == "stop"
    print(stem, "probe complete", flush=True)
