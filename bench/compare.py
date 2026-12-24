"""Compare batching methods: every method sees the same requests at the same times.

Usage: python -m bench.compare            (finished runs are kept, so it can be resumed)
       python -m bench.compare --report   (only rebuild the table)
Plug in the machine, keep the lid open and close other heavy programs: all of these
change the timings. A run during which the machine slept is thrown away.
"""
import argparse
import asyncio
import json
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

import httpx

from .loadgen import Spec, make_specs, run, summarize

METHODS = {  # name: server arguments
    "one-at-a-time": ["--policy", "continuous", "--max-batch", "1"],
    "static": ["--policy", "static", "--max-batch", "8"],
    "dynamic": ["--policy", "dynamic", "--max-batch", "8"],
    "continuous": ["--policy", "continuous", "--max-batch", "8"],
}
RATES = (0.5, 1.0, 2.0)
SEEDS = range(5)
REQUESTS = 30
OUT = Path("results/m3")
PORT = 8001
COLUMNS = [  # title, path into the summary, decimals
    ("Median first token (s)", ("ttft_s", "p50"), 2),
    ("p95 first token (s)", ("ttft_s", "p95"), 2),
    ("p95 total (s)", ("total_s", "p95"), 1),
    ("Median between tokens (ms)", ("inter_token_s", "p50"), 0),
    ("Output tokens/s", ("output_tokens_per_s",), 1),
]


def path_for(method, rate, seed):
    return OUT / f"{method}_rate{rate}_seed{seed}.json"


def on_battery() -> bool:
    if sys.platform != "darwin":
        return False
    return "Battery Power" in subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout


async def measure(method, seed):
    todo = [(r, seed) for r in RATES if not path_for(method, r, seed).exists()]
    if not todo:
        return
    server = subprocess.Popen([sys.executable, "-m", "server", "--port", str(PORT), *METHODS[method]])
    try:
        limits = httpx.Limits(max_connections=None)
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{PORT}", timeout=900, limits=limits) as client:
            for _ in range(120):
                if server.poll() is not None:
                    raise RuntimeError("server exited")
                try:
                    (await client.get("/health")).raise_for_status()
                    break
                except httpx.HTTPError:
                    await asyncio.sleep(1)
            await run(client, [Spec(0, "long", 300, 64)] * 8)  # warm up the GPU
            for rate, seed in todo:
                if on_battery():
                    raise SystemExit("stopped: now running on battery")
                wall, awake = time.time(), time.monotonic()
                results, duration = await run(client, make_specs(REQUESTS, rate, "mixed", seed))
                # The monotonic clock stops while a Mac sleeps; the wall clock does not.
                if (time.time() - wall) - (time.monotonic() - awake) > 2:
                    raise SystemExit("stopped: the machine slept during a run")
                report = {"settings": {"method": method, "rate": rate, "seed": seed, "requests": REQUESTS},
                          "summary": summarize(results, duration),
                          "requests": [asdict(r) for r in results]}
                path_for(method, rate, seed).write_text(json.dumps(report, indent=1))
                print(f"{time.strftime('%H:%M:%S')} {method} rate={rate} seed={seed} "
                      f"ok={report['summary']['completed']}/{REQUESTS}", flush=True)
    finally:
        server.terminate()
        server.wait(30)


def table() -> str:
    lines = []
    for rate in RATES:
        lines += [f"### {rate} requests/sec", "",
                  "| Method | " + " | ".join(c[0] for c in COLUMNS) + " | Failed |",
                  "|---" * (len(COLUMNS) + 2) + "|"]
        for method in METHODS:
            runs = [json.loads(p.read_text())["summary"] for s in SEEDS
                    if (p := path_for(method, rate, s)).exists()]
            if not runs:
                continue
            cells = []
            for _, keys, decimals in COLUMNS:
                values = []
                for summary in runs:
                    for key in keys:
                        summary = summary[key]
                    if summary is not None:
                        values.append(summary * (1000 if keys[0] == "inter_token_s" else 1))
                spread = statistics.stdev(values) if len(values) > 1 else 0.0
                cells.append(f"{statistics.mean(values):.{decimals}f} ± {spread:.{decimals}f}" if values else "-")
            failed = sum(sum(r["errors"].values()) for r in runs)
            lines.append(f"| {method} | " + " | ".join(cells) + f" | {failed} |")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true")
    OUT.mkdir(parents=True, exist_ok=True)
    if not parser.parse_args().report:
        if on_battery():
            raise SystemExit("plug the machine in first")
        # Take turns between methods, so that slow drift (heat, other programs)
        # affects all of them equally.
        for seed in SEEDS:
            for method in METHODS:
                asyncio.run(measure(method, seed))
    text = f"Mean ± standard deviation over {len(SEEDS)} seeds, {REQUESTS} requests each, mixed lengths.\n\n{table()}"
    (OUT / "summary.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
