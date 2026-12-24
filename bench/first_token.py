"""Does the adaptive load limit shorten first-token time? Simulation only.

Predictions: results/m5/first_token_plan.md, written before this was run.
Usage: python -m bench.first_token
"""
import json

from .adaptive_limit import CHOSEN, FIXED, run
from .prefix_sim import paired
from .simulate import OUT, CostModel

SEEDS = range(300, 310)
SETTINGS = ([(t, k, 2.5, 3, skew) for t in (500, 900) for k in (8, 12, 24) for skew in (0.0, 0.7)]
            + [(900, 12, 4.0, 5, 0.0), (900, 12, 4.0, 5, 0.7)])


def main():
    rows = run(CostModel(), SETTINGS, [FIXED, CHOSEN], SEEDS)
    lines = [f"`{CHOSEN}` against `{FIXED}`, paired by seed, 95% intervals. Negative is better.", "",
             "| Opening | Openings | Req/s | Workers | Skew | Median first token | p95 first token | p95 total |",
             "|---" * 8 + "|"]
    worst, equal = [], []
    for row in rows:
        tokens, openings, rate, workers, skew = row["setting"]
        cells = [paired(row["runs"][CHOSEN], row["runs"][FIXED], key)
                 for key in ("ttft_p50", "ttft_p95", "total_p95")]
        worst.append(cells[0][0])
        if skew == 0 and openings in (8, 12):
            equal.append(cells[0][0])
        lines.append(f"| {tokens} | {openings} | {rate} | {workers} | {skew} | " +
                     " | ".join(f"{100 * m:+.0f}% ± {100 * h:.0f}" for m, h in cells) + " |")
    verdict = lambda ok: "held" if ok else "FAILED"
    gained = sum(e <= -0.10 for e in equal)
    lines += ["", f"- **H7 {verdict(max(worst) <= 0.02)}:** worst median first token: {100 * max(worst):+.0f}%.",
              f"- **H8 {verdict(gained == len(equal))}:** at least 10% better with equal demand in "
              f"{gained} of {len(equal)} settings."]
    (OUT / "first_token.json").write_text(json.dumps(rows))
    (OUT / "first_token.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
