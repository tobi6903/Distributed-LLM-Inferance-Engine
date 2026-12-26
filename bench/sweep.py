"""Ordinary against cache-aware routing, changing one factor at a time. Simulation only.

Predictions: results/m5/sweep_plan.md, written before this was run.
Usage: python -m bench.sweep
"""
import json
import statistics

from gateway.workers import CacheAware

from .loadgen import make_specs
from .prefix_sim import assign, measure, paired
from .simulate import OUT, CostModel, simulate

SEEDS, REQUESTS = range(400, 410), 300
BASE = {"workers": 3, "slots": 4, "openings": 16, "tokens": 600, "skew": 1.0, "rate": 2.5, "read": 1.0}
FACTORS = {
    "openings kept per worker": ("slots", (2, 4, 8, 16)),
    "prompt reading cost": ("read", (1.0, 0.3, 0.1)),
    "workers": ("workers", (2, 3, 5)),
    "requests/sec (3 workers)": ("rate", (1.5, 2.5, 3.5)),
    "opening length, tokens": ("tokens", (150, 600, 1200)),
    "number of openings": ("openings", (4, 16, 64)),
    "popularity skew": ("skew", (0.0, 1.0, 2.0)),
}
GPU_LIKE = {**BASE, "workers": 2, "slots": 16, "openings": 32, "read": 0.1, "remember": 8}


class Reading(CostModel):
    """The fitted costs with prompt reading made cheaper."""

    def __init__(self, factor: float):
        super().__init__()
        self.factor = factor

    def prefill(self, tokens: int) -> float:
        return max(self.factor * super().prefill(tokens), 0.005)


def compare(setting: dict, costs: dict) -> dict:
    s = setting
    rate = s["rate"] * s["workers"] / 3  # the same load per worker
    runs = {"ordinary": [], "cache-aware": []}
    for name in runs:
        for seed in SEEDS:
            router = "least-connections" if name == "ordinary" else CacheAware(2, s.get("remember", s["slots"]))
            runs[name].append(measure(simulate(
                router, make_specs(REQUESTS, rate, "mixed", seed), costs[s["read"]], workers=s["workers"],
                prefixes=assign(REQUESTS, s["openings"], s["tokens"], seed, s["skew"]), prefix_slots=s["slots"],
                cache_tokens=16384 + s["slots"] * s["tokens"])))  # the same room for running requests
    return {"setting": s, "runs": runs,
            "hit": [statistics.mean(r["hit_rate"] for r in runs[n]) for n in runs],
            "ttft": paired(runs["cache-aware"], runs["ordinary"], "ttft_p50"),
            "total": paired(runs["cache-aware"], runs["ordinary"], "total_p95")}


def main():
    costs = {f: Reading(f) for f in (1.0, 0.3, 0.1)}
    lines = ["Cache-aware (limit 2) against least connections with the same caches, paired by seed, 95% intervals. "
             "Negative is faster.", "",
             "| Changed | Value | Hits, ordinary | Hits, cache-aware | Median first token | p95 total |", "|---" * 6 + "|"]
    results = {}
    cells = lambda r: (f"{100 * r['hit'][0]:.0f}% | {100 * r['hit'][1]:.0f}% | "
                       + " | ".join(f"{100 * m:+.0f}% ± {100 * h:.0f}" for m, h in (r["ttft"], r["total"])))
    for label, (key, values) in FACTORS.items():
        for value in values:
            r = results[key, value] = compare({**BASE, key: value}, costs)
            lines.append(f"| {label} | {value:g} | {cells(r)} |")
    gpu = results["gpu"] = compare(GPU_LIKE, costs)
    lines.append(f"| GPU-like setting | - | {cells(gpu)} |")

    total = lambda key, value: results[key, value]["total"][0]
    checks = [("P1", -total("slots", 16) < -total("slots", 4) / 2, f"16 kept {100 * total('slots', 16):+.0f}%, 4 kept {100 * total('slots', 4):+.0f}%"),
              ("P2", abs(total("read", 0.1)) <= 0.03, f"{100 * total('read', 0.1):+.0f}%"),
              ("P3", -total("workers", 2) < -total("workers", 5), f"2 workers {100 * total('workers', 2):+.0f}%, 5 workers {100 * total('workers', 5):+.0f}%"),
              ("P4", total("tokens", 1200) < total("tokens", 600) < total("tokens", 150), " / ".join(f"{100 * total('tokens', v):+.0f}%" for v in (150, 600, 1200))),
              ("P5", abs(gpu["total"][0]) <= 0.03, f"{100 * gpu['total'][0]:+.0f}%")]
    lines += [""] + [f"- **{n} {'held' if ok else 'FAILED'}:** {detail}." for n, ok, detail in checks]
    (OUT / "sweep.json").write_text(json.dumps([r for r in results.values()]))
    (OUT / "sweep.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
