"""Draws the report's graphs as SVG from the saved results. No plotting library needed.

Usage: python -m bench.plots
"""
import json
import math
import statistics
from html import escape
from pathlib import Path

OUT = Path("figures")
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
WIDTH, LEFT, TOP, PLOT_W, PLOT_H = 720, 70, 92, 620, 270


def text(x, y, body, size=12, color=MUTED, anchor="start", weight=400):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(str(body))}</text>')


def line(x1, y1, x2, y2, color=GRID, width=1):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"/>'


def dot(x, y, color):  # white ring keeps overlapping points apart
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}" stroke="#ffffff" stroke-width="2"/>'


def save(name, title, subtitle, body, height, legend=()):
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
             f'viewBox="0 0 {WIDTH} {height}" font-family="system-ui, -apple-system, Helvetica, sans-serif">',
             f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>',
             text(20, 26, title, 16, INK, weight=600), text(20, 46, subtitle)]
    x = 20
    for label, color in legend:
        parts += [dot(x + 5, 66, color), text(x + 16, 70, label, color=INK)]
        x += 40 + 7 * len(label)
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.svg").write_text("\n".join(parts + body + ["</svg>"]) + "\n")


def y_axis(top_value, step, unit=""):
    scale = lambda v: TOP + PLOT_H - PLOT_H * v / top_value
    body = []
    for i in range(int(top_value / step) + 1):
        body += [line(LEFT, scale(i * step), LEFT + PLOT_W, scale(i * step)),
                 text(LEFT - 10, scale(i * step) + 4, f"{i * step:g}{unit}", anchor="end")]
    return scale, body


def batching():
    methods = [("One at a time", "one-at-a-time", BLUE), ("Static", "static", ORANGE),
               ("Dynamic", "dynamic", AQUA), ("Continuous", "continuous", YELLOW)]
    rates = (0.5, 1.0, 2.0)
    at = lambda rate: LEFT + 40 + (rate - 0.5) / 1.5 * (PLOT_W - 90)
    charts = [("batching_throughput", "Output throughput by batching method", "tokens per second",
               lambda s: s["output_tokens_per_s"], 70, 10),
              ("batching_latency", "Slowest requests by batching method", "p95 total time, seconds",
               lambda s: s["total_s"]["p95"], 70, 10)]
    for name, title, unit, pick, top, step in charts:
        scale, body = y_axis(top, step)
        for rate in rates:
            body.append(text(at(rate), TOP + PLOT_H + 20, f"{rate:g}", anchor="middle"))
        body.append(text(LEFT + PLOT_W / 2, TOP + PLOT_H + 40, "requests per second", anchor="middle"))
        for _, key, color in methods:
            points = []
            for rate in rates:
                values = [pick(json.loads(Path(f"results/m3/{key}_rate{rate}_seed{s}.json").read_text())["summary"])
                          for s in range(5)]
                points.append((at(rate), scale(statistics.mean(values))))
            path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
            body.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="2"/>')
            body += [dot(x, y, color) for x, y in points]
        save(name, title, f"Measured on an Apple M1, mean of 5 runs of 30 requests. Vertical axis: {unit}.",
             body, TOP + PLOT_H + 56, [(label, color) for label, _, color in methods])


def prefix():
    rows = json.loads(Path("results/profile/prefix.json").read_text())
    scale, body = y_axis(2000, 500)
    group = PLOT_W / len(rows)
    for i, row in enumerate(rows):
        middle = LEFT + group * (i + 0.5)
        for x, key, color in ((middle - 41, "full_ms", BLUE), (middle + 1, "cached_ms", ORANGE)):
            y, base = scale(row[key]), TOP + PLOT_H
            r = min(4, base - y)
            body.append(f'<path d="M{x:.1f},{base} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} '
                        f'H{x + 40 - r:.1f} Q{x + 40:.1f},{y:.1f} {x + 40:.1f},{y + r:.1f} V{base} Z" fill="{color}"/>')
            body.append(text(x + 20, y - 6, f"{row[key]:.0f}", color=INK, anchor="middle"))
        body.append(text(middle, TOP + PLOT_H + 20, f"{row['opening']} tokens", anchor="middle"))
    body.append(text(LEFT + PLOT_W / 2, TOP + PLOT_H + 40, "length of the shared opening", anchor="middle"))
    save("prefix_cache", "Time to first token, with and without a cached opening",
         "Measured on an idle Apple M1, median of 5. Vertical axis: milliseconds.", body, TOP + PLOT_H + 56,
         [("Read in full", BLUE), ("Cached", ORANGE)])


def routing():
    rows = json.loads(Path("results/m5/confirmation.json").read_text())
    left, right, low, high, row_h = 250, 690, -30.0, 5.0, 26
    at = lambda v: left + (v - low) / (high - low) * (right - left)
    bottom = TOP + row_h * len(rows)
    body = []
    for v in range(int(low), int(high) + 1, 5):
        body += [line(at(v), TOP - 6, at(v), bottom, MUTED if v == 0 else GRID),
                 text(at(v), bottom + 18, f"{v:+d}%" if v else "0", anchor="middle")]
    for i, row in enumerate(rows):
        tokens, openings, rate, workers, skew = row["setting"]
        ours, base = row["runs"]["cache-aware, slack 2"], row["runs"]["cache, least connections (reference)"]
        change = [100 * (a["total_p95"] / b["total_p95"] - 1) for a, b in zip(ours, base)]
        mean = statistics.mean(change)
        half = 2.262 * statistics.stdev(change) / math.sqrt(len(change))
        y = TOP + row_h * i + 10
        label = f"{tokens} tok, {openings} openings, {rate:g}/s, {workers} workers" + ("" if skew else ", equal")
        body += [text(left - 12, y + 4, label, 11, anchor="end"),
                 line(at(mean - half), y, at(mean + half), y, BLUE, 2), dot(at(mean), y, BLUE),
                 text(at(mean + half) + 6, y + 4, f"{mean:+.0f}%", 11, INK)]
    body.append(text((left + right) / 2, bottom + 38, "change in p95 total time (left of 0 is faster)",
                     anchor="middle"))
    save("routing_confirmation", "Cache-aware routing against least connections",
         "SIMULATED. Both use the same prefix caches. Mean of 10 paired runs, with 95% interval.",
         body, bottom + 54)


if __name__ == "__main__":
    batching()
    prefix()
    routing()
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.svg"))))
