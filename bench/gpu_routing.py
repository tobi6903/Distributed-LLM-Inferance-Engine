"""Routing policies compared on real workers, one NVIDIA GPU each.

Predictions: results/gpu/plan.md and plan_long.md, each written before its run.
Usage: python -m bench.gpu_routing           full experiment
       python -m bench.gpu_routing --long    long openings and small caches (second experiment)
       python -m bench.gpu_routing --quick   a few requests, to check that everything runs
"""
import argparse
import asyncio
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import httpx

from .loadgen import make_specs, percentile, prompt_for, send
from .prefix_sim import assign

OUT = Path("results/gpu")
POLICIES = ["least-connections", "cache-aware", "cache-aware-adaptive"]
REFERENCE, FIXED, ADAPTIVE = POLICIES
LOADS = (0.6, 0.85)
T_95 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776}


def opening(k: int, sentences: int) -> str:
    """A long set of instructions, different from its first words for every k."""
    return f"Handbook {k}. " + " ".join(f"Rule {i} of desk {k}: stay polite and keep to the facts."
                                        for i in range(1, sentences + 1))


class Cluster:
    """A gateway and workers started for one run, so every run begins with empty caches."""

    def __init__(self, policy: str, workers: int, port: int, cache_tokens: int, one_gpu_each: bool,
                 remember: int | None = None):
        self.url, self.port, self.workers = f"http://127.0.0.1:{port}", port, workers
        command = [sys.executable, "-m", "gateway.cluster", "--workers", str(workers), "--port", str(port),
                   "--policy", policy, "--cache-tokens", str(cache_tokens), "--prefix-cache"]
        self.command = command + (["--one-gpu-each"] if one_gpu_each else [])
        self.command += ["--remember", str(remember)] if remember else []

    def __enter__(self):
        self.log = open(OUT / "cluster.log", "a")
        self.process = subprocess.Popen(self.command, stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.time() + 300
        while time.time() < deadline and self.process.poll() is None:
            try:
                health = httpx.get(f"{self.url}/health", timeout=2).json()
                if sum(w["alive"] for w in health["workers"]) == self.workers:
                    return self
            except (httpx.HTTPError, ValueError):
                pass
            time.sleep(1)
        self.__exit__()
        raise SystemExit(f"the workers did not start: see {OUT / 'cluster.log'}")

    def __exit__(self, *exc):
        self.process.terminate()
        self.process.wait(60)
        self.log.close()
        time.sleep(3)  # let the workers release the GPU and their ports

    def reused(self) -> float:
        """Share of prompt tokens that workers found already cached."""
        stats = [httpx.get(f"http://127.0.0.1:{self.port + i}/health", timeout=10).json()
                 for i in range(1, self.workers + 1)]
        return sum(s["reused_tokens"] for s in stats) / max(1, sum(s["prompt_tokens"] for s in stats))


async def load(url: str, specs, openings: list, choices: list):
    """Send every request at its arrival time, each after its opening."""
    limits = httpx.Limits(max_connections=None)
    async with httpx.AsyncClient(base_url=url, timeout=600, limits=limits) as client:
        start = time.perf_counter()

        async def one(i, spec):
            await asyncio.sleep(max(0.0, spec.at - (time.perf_counter() - start)))
            return await send(client, spec, prompt_for(i, spec.prompt_words), openings[choices[i]])

        results = await asyncio.gather(*(one(i, s) for i, s in enumerate(specs)))
        return results, time.perf_counter() - start


def run_once(cluster: Cluster, specs, openings, choices) -> dict:
    with cluster:
        results, duration = asyncio.run(load(cluster.url, specs, openings, choices))
        reused = cluster.reused()
    ok = [r for r in results if r.status == "ok"]
    if not ok:
        raise SystemExit(f"every request failed ({results[0].status}): see {OUT / 'cluster.log'}")
    return {"completed": len(ok), "failed": len(results) - len(ok), "duration_s": duration,
            "ttft_p50": percentile([r.ttft for r in ok], 50), "total_p95": percentile([r.total for r in ok], 95),
            "reused": reused}


def long_verdicts(rows: list, loads) -> list[str]:
    """The predictions of results/gpu/plan_long.md."""
    def change(x, key, relative=True):
        mine = {p: sorted((r for r in rows if r["load"] == x and r["policy"] == p), key=lambda r: r["seed"])
                for p in (REFERENCE, FIXED)}
        return statistics.mean(a[key] / b[key] - 1 if relative else a[key] - b[key]
                               for a, b in zip(mine[FIXED], mine[REFERENCE]))

    reuse = [change(x, "reused", relative=False) for x in loads]
    ttft = [change(x, "ttft_p50") for x in loads]
    total = [change(x, "total_p95") for x in loads]
    verdict = lambda ok: "held" if ok else "FAILED"
    percent = lambda values: ", ".join(f"{100 * v:+.0f}%" for v in values)
    return ["", f"- **L1 {verdict(min(reuse) >= 0.08)}:** extra prompt tokens reused, points: {percent(reuse)}.",
            f"- **L2 {verdict(max(ttft) <= -0.10)}:** median first-token change at each load: {percent(ttft)}.",
            f"- **L3 {verdict(total[-1] <= -0.05)}:** p95 total change at the higher load: {100 * total[-1]:+.0f}%.",
            f"- **L4 {verdict(max(total) <= 0.05)}:** worst p95 total change: {100 * max(total):+.0f}%."]


def table(rows: list, loads, seeds: int, long: bool = False) -> list[str]:
    lines = ["| Load | Policy | Median first token (s) | p95 total (s) | Prompt tokens reused | Failed | "
             "First token vs reference | p95 total vs reference |", "|---" * 8 + "|"]
    changes = {}
    for load_level in loads:
        mine = {p: sorted((r for r in rows if r["load"] == load_level and r["policy"] == p),
                          key=lambda r: r["seed"]) for p in POLICIES}
        for policy, runs in mine.items():
            cells = []
            for key in ("ttft_p50", "total_p95"):
                change = [r[key] / b[key] - 1 for r, b in zip(runs, mine[REFERENCE])]
                changes[load_level, policy, key] = statistics.mean(change)
                half = T_95[seeds] * statistics.stdev(change) / seeds ** 0.5 if seeds > 1 else 0.0
                cells.append(f"{100 * statistics.mean(change):+.0f}% ± {100 * half:.0f}")
            mean = {k: statistics.mean(r[k] for r in runs) for k in ("ttft_p50", "total_p95", "reused")}
            lines.append(f"| {load_level} | {policy} | {mean['ttft_p50']:.2f} | {mean['total_p95']:.1f} | "
                         f"{100 * mean['reused']:.0f}% | {sum(r['failed'] for r in runs)} | "
                         + " | ".join(cells) + " |")
    if long:
        return lines + long_verdicts(rows, loads)
    verdict = lambda ok: "held" if ok else "FAILED"
    ttft = [changes[x, FIXED, "ttft_p50"] for x in loads]
    total = [changes[x, FIXED, "total_p95"] for x in loads]
    against_fixed = [statistics.mean(
        a["total_p95"] / f["total_p95"] - 1 for a, f in zip(
            sorted((r for r in rows if r["load"] == x and r["policy"] == ADAPTIVE), key=lambda r: r["seed"]),
            sorted((r for r in rows if r["load"] == x and r["policy"] == FIXED), key=lambda r: r["seed"])))
        for x in loads]
    return lines + [
        "", f"- **G1 {verdict(max(ttft) < 0)}:** first-token change at each load: {[f'{100 * v:+.0f}%' for v in ttft]}.",
        f"- **G2 {verdict(max(total) <= 0.05)}:** worst p95 total change: {100 * max(total):+.0f}%.",
        f"- **G3 {verdict(total[-1] <= -0.05)}:** p95 total change at the higher load: {100 * total[-1]:+.0f}%.",
        f"- **G4 {verdict(max(against_fixed) <= 0.05)}:** adaptive against fixed, worst p95 total: "
        f"{100 * max(against_fixed):+.0f}%."]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="tiny run: the numbers mean nothing")
    parser.add_argument("--long", action="store_true", help="long openings, small caches")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--port", type=int, default=8400)
    parser.add_argument("--shared-gpu", action="store_true", help="only for rehearsing on a one-GPU machine")
    args = parser.parse_args()

    import torch
    if not args.shared_gpu and torch.cuda.device_count() < args.workers:
        raise SystemExit(f"need {args.workers} NVIDIA GPUs, found {torch.cuda.device_count()}")
    requests, seeds, count, sentences, cache_tokens, warm = \
        (16, 1, 4, 12, 4096, 6) if args.quick else (200, 5, 32, 45, 12288, 40)
    loads = LOADS[-1:] if args.quick else LOADS
    remember = None
    if args.long:  # about 2000-token openings, few of which fit in a worker's cache
        sentences, cache_tokens, remember = 109, 12288, 4
    OUT.mkdir(parents=True, exist_ok=True)
    name = ("quick" if args.quick else "routing") + ("_long" if args.long else "")
    openings = [opening(k, sentences) for k in range(count)]

    def cluster(policy, workers):
        return Cluster(policy, workers, args.port, cache_tokens, not args.shared_gpu, remember)

    burst = make_specs(warm, 1000.0, "mixed", 999)
    capacity = run_once(cluster(REFERENCE, 1), burst, openings,
                        [i for i, _ in assign(warm, count, 0, 999)])
    rate_one = capacity["completed"] / capacity["duration_s"]
    print(f"one worker finishes {rate_one:.2f} requests/sec", flush=True)

    rows = []
    for load_level in loads:
        rate = load_level * args.workers * rate_one
        for seed in range(seeds):
            specs = make_specs(requests, rate, "mixed", seed)
            choices = [i for i, _ in assign(requests, count, 0, seed)]
            for policy in POLICIES:
                result = run_once(cluster(policy, args.workers), specs, openings, choices)
                rows.append({"load": load_level, "rate": rate, "seed": seed, "policy": policy, **result})
                print(f"load {load_level} seed {seed} {policy:22s} first token {result['ttft_p50']:.2f}s, "
                      f"p95 total {result['total_p95']:.1f}s, failed {result['failed']}", flush=True)
                (OUT / f"{name}.json").write_text(json.dumps({"capacity": rate_one, "runs": rows}, indent=1))

    gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "no NVIDIA GPU"
    heading = [f"{'QUICK CHECK, numbers mean nothing. ' if args.quick else ''}{args.workers} workers, {gpu}, "
               f"one worker finishes {rate_one:.2f} requests/sec. Changes are paired by seed, 95% intervals.", ""]
    lines = heading + table(rows, loads, seeds, args.long)
    (OUT / f"{name}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
