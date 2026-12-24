"""Speculative decoding on 24 prompts of 6 kinds.

Predictions: results/m7/speculative_plan.md, written before this was run.
Usage: python -m bench.speculative_more
"""
import json
import statistics
import time
from pathlib import Path

from engine.generator import Engine
from engine.speculative import generate_speculative

NEW = 64
CODE = [
    "def area(width, height):\n    size = width * height\n    return size\n",
    "class Counter:\n    def __init__(self):\n        self.count = 0\n    def add(self):\n        self.count += 1\n",
    "def evens(numbers):\n    found = []\n    for n in numbers:\n        if n % 2 == 0:\n            found.append(n)\n    return found\n",
    "def greet(users):\n    for user in users:\n        print('Hello', user.name)\n        user.visits += 1\n",
]
EDITS = ["Rename `size` to `area_value`", "Rename `count` to `total`", "Rename `found` to `result`",
         "Change the greeting to 'Welcome'"]
PASSAGES = [
    "The library opens at nine on weekdays and at ten on Saturdays. Members may borrow up to six books for three weeks.",
    "Honey bees share the location of food by dancing. The angle of the dance shows the direction relative to the sun.",
    "The bridge was closed for repairs in March after inspectors found cracks in two of its steel supports.",
    "Our team will move to the new build system next month. Old scripts keep working until the end of the quarter.",
]
QUESTIONS = ["When does the library open on Saturdays?", "What does the angle of the dance show?",
             "Why was the bridge closed?", "Until when do old scripts keep working?"]
OPEN = ["Why is the sky blue?", "Suggest a name for a small bakery and say why.",
        "What should I consider before adopting a dog?", "Describe a quiet morning in a village."]
PROMPTS = {
    "code edit": [f"{edit} and output only the full code:\n\n{code}" for edit, code in zip(EDITS, CODE)],
    "copying": [f"Repeat this text exactly:\n\n{p}" for p in PASSAGES],
    "summary": [f"Summarise in one sentence:\n\n{p}" for p in PASSAGES],
    "question on a text": [f"{p}\n\nQuestion: {q} Answer in a full sentence." for p, q in zip(PASSAGES, QUESTIONS)],
    "translation": [f"Translate into French:\n\n{p}" for p in PASSAGES],
    "open question": OPEN,
}


def timed(run):
    start = time.perf_counter()
    tokens = run()
    return len(tokens) / (time.perf_counter() - start), tokens


def main():
    engine, rows = Engine(), []
    for kind, prompts in PROMPTS.items():
        for prompt in prompts:
            ids = engine.encode_chat(prompt)
            ordinary = lambda: list(engine.generate_ids(ids, max_new_tokens=NEW))
            speculative = lambda: list(generate_speculative(engine, ids, NEW))
            ordinary(), speculative()  # warm-up
            plain, fast = [], []
            for _ in range(3):
                plain.append(timed(ordinary))
                fast.append(timed(speculative))
            rows.append({"kind": kind, "prompt": prompt, "tokens": len(plain[0][1]),
                         "ordinary_tps": statistics.median(s for s, _ in plain),
                         "speculative_tps": statistics.median(s for s, _ in fast),
                         "same_output": all(t == plain[0][1] for _, t in plain + fast)})
        mine = [r for r in rows if r["kind"] == kind]
        ratios = [r["speculative_tps"] / r["ordinary_tps"] for r in mine]
        print(f"{kind:20s} median {statistics.median(ratios):.2f}x (range {min(ratios):.2f}-{max(ratios):.2f}), "
              f"same output {sum(r['same_output'] for r in mine)}/{len(mine)}", flush=True)
    Path("results/m7/speculative_more.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
