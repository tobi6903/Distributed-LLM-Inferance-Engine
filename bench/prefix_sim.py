"""Is cache-aware routing worth it? Simulation of several workers.

Each request starts with one of several shared openings (think system prompts),
some more popular than others. A worker that still holds an opening reads only
the rest of the prompt.

Usage: python -m bench.prefix_sim            pilot study
       python -m bench.prefix_sim --confirm  predictions on new settings and seeds
"""
import json
import random
import statistics
import sys

from gateway.workers import CacheAware

from .loadgen import make_specs, percentile
from .simulate import OUT, CostModel, simulate

SLOTS = 4        # openings each worker can keep
SEEDS, REQUESTS, WORKERS = 10, 300, 3
# Decided before looking at results: build it only if it beats cache-blind
# least connections by at least this much.
BAR = 0.10


def assign(n: int, openings: int, tokens: int, seed: int, skew: float = 1.0) -> list:
    """Zipf popularity: the k-th opening is used in proportion to 1/k**skew (0: all equal)."""
    rng = random.Random(10_000 + seed)
    weights = [1 / k**skew for k in range(1, openings + 1)]
    return [(i, tokens) for i in rng.choices(range(openings), weights, k=n)]


VARIANTS = {  # name: (router, prefix slots per worker)
    "no prefix cache, least connections": (lambda: "least-connections", 0),
    "cache, round robin": (lambda: "round-robin", SLOTS),
    "cache, least connections (reference)": (lambda: "least-connections", SLOTS),
    "cache-aware, slack 1": (lambda: CacheAware(1, SLOTS), SLOTS),
    "cache-aware, slack 2": (lambda: CacheAware(2, SLOTS), SLOTS),
    "cache-aware, slack 4": (lambda: CacheAware(4, SLOTS), SLOTS),
    "cache-aware, slack 8": (lambda: CacheAware(8, SLOTS), SLOTS),
    "cache-aware, ignore load": (lambda: CacheAware(10**9, SLOTS), SLOTS),
}
REFERENCE = "cache, least connections (reference)"


def measure(records):
    ttft = [r["first"] - r["arrived"] for r in records]
    total = [r["end"] - r["arrived"] for r in records]
    return {"ttft_p50": percentile(ttft, 50), "ttft_p95": percentile(ttft, 95),
            "total_p50": percentile(total, 50), "total_p95": percentile(total, 95),
            "hit_rate": sum(r["prefix_hit"] for r in records) / len(records)}


# See results/m5/confirmation_plan.md, written before these were run.
CONFIRM_SEEDS = range(100, 110)
CONFIRM = [  # (opening tokens, openings, requests/sec, workers, popularity skew)
    *[(t, k, r, 3, 1.0) for t in (400, 800) for k in (16, 32) for r in (2.0, 3.0)],
    (600, 16, 2.5, 3, 0.0),
    (600, 16, 4.0, 5, 1.0),
]
T_95 = 2.262  # two-sided 95% Student t for 10 paired runs


def paired(results, reference, key):
    """Mean change against the reference and the half-width of its 95% interval."""
    change = [r[key] / b[key] - 1 for r, b in zip(results, reference)]
    return statistics.mean(change), T_95 * statistics.stdev(change) / len(change) ** 0.5


def confirm():
    cost = CostModel()
    names = [REFERENCE, "cache-aware, slack 2", "cache-aware, ignore load"]
    lines = ["Changes are cache-aware (slack 2) against least connections with the same caches, "
             "paired by seed, with 95% intervals. Negative is better.", "",
             "| Opening | Openings | Req/s | Workers | Popularity | Median first token | p95 total | "
             "p95 total against ignoring load |", "|---" * 8 + "|"]
    raw, outcome = [], []
    for tokens, openings, rate, workers, skew in CONFIRM:
        runs = {}
        for name in names:
            router, slots = VARIANTS[name]
            runs[name] = [measure(simulate(router(), make_specs(REQUESTS, rate, "mixed", s), cost, workers=workers,
                                           prefixes=assign(REQUESTS, openings, tokens, s, skew),
                                           prefix_slots=slots)) for s in CONFIRM_SEEDS]
        ours = runs["cache-aware, slack 2"]
        ttft = paired(ours, runs[REFERENCE], "ttft_p50")
        total = paired(ours, runs[REFERENCE], "total_p95")
        greedy = paired(ours, runs["cache-aware, ignore load"], "total_p95")
        outcome.append((tokens, openings, rate, ttft[0], total[0], greedy[0]))
        raw.append({"setting": [tokens, openings, rate, workers, skew], "runs": runs})
        lines.append(f"| {tokens} | {openings} | {rate} | {workers} | {'equal' if not skew else 'skewed'} | " +
                     " | ".join(f"{100 * m:+.0f}% ± {100 * h:.0f}" for m, h in (ttft, total, greedy)) + " |")

    better_both = sum(t < 0 and p < 0 for *_, t, p, _ in outcome)
    big = sum(min(t, p) <= -BAR for *_, t, p, _ in outcome)
    worst = max(o[5] for o in outcome)
    totals = {(t, k, r): p for t, k, r, _, p, _ in outcome if t in (400, 800)}
    longer = sum(totals[800, k, r] < totals[400, k, r] for k in (16, 32) for r in (2.0, 3.0))
    verdict = lambda ok: "held" if ok else "FAILED"
    lines += ["", f"- **H1 {verdict(better_both == len(outcome) and big >= 8)}:** better on both measures in "
                  f"{better_both} of {len(outcome)} settings; at least 10% better on one in {big}.",
              f"- **H2 {verdict(worst <= 0.02)}:** worst case against ignoring load: {100 * worst:+.0f}%.",
              f"- **H3 {verdict(longer == 4)}:** larger p95 gain with the longer opening in {longer} of 4 pairs."]
    (OUT / "confirmation.json").write_text(json.dumps(raw))
    (OUT / "confirmation.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    if "--confirm" in sys.argv:
        return confirm()
    cost = CostModel()
    lines = [f"Simulated: {WORKERS} workers, each keeping {SLOTS} openings; {SEEDS} seeds of {REQUESTS} requests; "
             "mixed lengths after the opening. Changes are against cache + least connections, paired by seed.", ""]
    raw = {}
    for tokens in (200, 1000):
        for openings in (8, 64):
            for rate in (1.5, 2.5):
                title = f"{tokens}-token openings, {openings} of them, {rate} requests/sec"
                runs = {}
                for name, (router, slots) in VARIANTS.items():
                    runs[name] = [measure(simulate(router(), make_specs(REQUESTS, rate, "mixed", s), cost,
                                                   workers=WORKERS, prefixes=assign(REQUESTS, openings, tokens, s),
                                                   prefix_slots=slots)) for s in range(SEEDS)]
                raw[title] = runs
                lines += [f"### {title}", "",
                          "| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | "
                          "Median first token vs reference | p95 total vs reference |", "|---" * 7 + "|"]
                for name, results in runs.items():
                    mean = {k: statistics.mean(r[k] for r in results) for k in results[0]}
                    cells = []
                    for key in ("ttft_p50", "total_p95"):
                        change = [r[key] / b[key] - 1 for r, b in zip(results, runs[REFERENCE])]
                        cells.append(f"{100 * statistics.mean(change):+.0f}% ± {100 * statistics.stdev(change):.0f}")
                    lines.append(f"| {name} | {100 * mean['hit_rate']:.0f}% | {mean['ttft_p50']:.2f} | "
                                 f"{mean['ttft_p95']:.2f} | {mean['total_p95']:.1f} | {cells[0]} | {cells[1]} |")
                lines.append("")
                print(title, "done", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "prefix.json").write_text(json.dumps(raw))
    (OUT / "prefix.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
