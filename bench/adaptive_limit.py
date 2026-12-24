"""Does a load limit that depends on demand beat a fixed one? Simulation only.

Usage: python -m bench.adaptive_limit develop   choose a version (seeds already used)
       python -m bench.adaptive_limit test      judge it (new seeds and settings)
"""
import json
import statistics
import sys

from gateway.workers import AdaptiveCacheAware, CacheAware

from .loadgen import make_specs
from .prefix_sim import CONFIRM, REQUESTS, SLOTS, assign, measure, paired
from .simulate import OUT, CostModel, simulate

FIXED, GREEDY = "fixed limit 2", "ignore load"
CANDIDATES = {f"adaptive base {b} cap {c}": (b, c) for b in (1, 2) for c in (8, 16)}
CHOSEN = "adaptive base 2 cap 8"  # picked from the `develop` table

# Development: the confirmation settings plus equal and very skewed demand, seeds 0-9.
DEVELOP = CONFIRM + [(t, k, 2.5, 3, skew) for t in (400, 800) for k in (16, 32) for skew in (0.0, 1.5)]
# Test: nothing below has been run before.
TEST_SEEDS = range(200, 210)
TEST = ([(t, k, 2.5, 3, skew) for t in (300, 700) for k in (12, 48) for skew in (0.0, 0.7, 1.3)]
        + [(700, 12, 4.0, 5, 0.0), (700, 12, 4.0, 5, 1.3)])


def router(name):
    if name == FIXED:
        return CacheAware(2, SLOTS)
    if name == GREEDY:
        return CacheAware(10**9, SLOTS)
    base, cap = CANDIDATES[name]
    return AdaptiveCacheAware(base, cap, remember=SLOTS)


def run(cost, settings, names, seeds):
    rows = []
    for tokens, openings, rate, workers, skew in settings:
        runs = {n: [measure(simulate(router(n), make_specs(REQUESTS, rate, "mixed", s), cost, workers=workers,
                                     prefixes=assign(REQUESTS, openings, tokens, s, skew), prefix_slots=SLOTS))
                    for s in seeds] for n in names}
        rows.append({"setting": [tokens, openings, rate, workers, skew], "runs": runs})
    return rows


def develop(cost):
    names = [FIXED, GREEDY, *CANDIDATES]
    rows = run(cost, DEVELOP, names, range(10))
    lines = [f"p95 total time against the best of '{FIXED}' and '{GREEDY}' in each of {len(rows)} settings.", "",
             "| Version | Mean | Worst setting |", "|---|---|---|"]
    for n in names:
        gaps = []
        for row in rows:
            mean = {m: statistics.mean(r["total_p95"] for r in row["runs"][m]) for m in names}
            gaps.append(mean[n] / min(mean[FIXED], mean[GREEDY]) - 1)
        lines.append(f"| {n} | {100 * statistics.mean(gaps):+.1f}% | {100 * max(gaps):+.1f}% |")
    (OUT / "adaptive_develop.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def test(cost):
    rows = run(cost, TEST, [FIXED, GREEDY, CHOSEN], TEST_SEEDS)
    lines = [f"`{CHOSEN}`, p95 total time and median first token, paired by seed, 95% intervals. Negative is better.",
             "", "| Opening | Openings | Req/s | Workers | Skew | p95 vs fixed | p95 vs ignore load | "
             "First token vs fixed |", "|---" * 8 + "|"]
    fixed, greedy, equal = [], [], []
    for row in rows:
        tokens, openings, rate, workers, skew = row["setting"]
        ours = row["runs"][CHOSEN]
        cells = [paired(ours, row["runs"][FIXED], "total_p95"), paired(ours, row["runs"][GREEDY], "total_p95"),
                 paired(ours, row["runs"][FIXED], "ttft_p50")]
        fixed.append(cells[0][0])
        greedy.append(cells[1][0])
        if skew == 0:
            equal.append(cells[0][0])
        lines.append(f"| {tokens} | {openings} | {rate} | {workers} | {skew} | " +
                     " | ".join(f"{100 * m:+.0f}% ± {100 * h:.0f}" for m, h in cells) + " |")
    verdict = lambda ok: "held" if ok else "FAILED"
    gained = sum(e <= -0.03 for e in equal)
    lines += ["", f"- **H4 {verdict(max(fixed) <= 0.02)}:** worst case against the fixed limit: {100 * max(fixed):+.0f}%.",
              f"- **H5 {verdict(max(greedy) <= 0.02)}:** worst case against ignoring load: {100 * max(greedy):+.0f}%.",
              f"- **H6 {verdict(gained == len(equal))}:** at least 3% better than the fixed limit with equal demand in "
              f"{gained} of {len(equal)} settings."]
    (OUT / "adaptive_test.json").write_text(json.dumps(rows))
    (OUT / "adaptive_test.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    {"develop": develop, "test": test}[sys.argv[1]](CostModel())
