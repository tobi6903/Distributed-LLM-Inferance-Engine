"""Measures speculative decoding, quantization and pipeline parallelism on the Apple GPU.

Usage: python -m bench.extensions speculative | quantize | pipeline
"""
import json
import statistics
import sys
import time
from pathlib import Path

import torch
import torch.nn.functional as F

from engine.generator import Engine, default_device
from engine.kv_cache import KVCache
from engine.pipeline import Pipeline
from engine.quantize import quantize, weight_bytes
from engine.speculative import generate_speculative

OUT = Path("results/m7")
NEW = 64
CODE = ("def total(prices):\n    result = 0\n    for price in prices:\n        result = result + price\n"
        "    return result\n")
TASKS = {
    "rewrite code": "Rename `result` to `amount` and output only the full code:\n\n" + CODE,
    "repeat text": "Repeat this exactly: " + "The server reads each request and places it in a queue. " * 3,
    "open question": "Explain how rain forms.",
}
OPEN_PROMPT = "Explain how a transformer generates text, step by step."
# Plain English for measuring how well each model predicts the next word.
EVAL_TEXT = (Path(__file__).parent / "eval_text.txt").read_text()  # frozen, so the result can be repeated


def rate(run):
    """Median of 3 timed runs after a warm-up: (tokens per second, tokens)."""
    run()
    samples = []
    for _ in range(3):
        start = time.perf_counter()
        tokens = run()
        samples.append(len(tokens) / (time.perf_counter() - start))
    return statistics.median(samples), tokens


def speculative():
    engine, rows = Engine(), []
    for name, prompt in TASKS.items():
        ids = engine.encode_chat(prompt)
        plain, expected = rate(lambda: list(engine.generate_ids(ids, max_new_tokens=NEW)))
        stats = {}
        fast, got = rate(lambda: list(generate_speculative(engine, ids, NEW, stats=stats)))
        rows.append({"task": name, "plain_tps": plain, "speculative_tps": fast, "tokens": len(got),
                     "same_output": got == expected,
                     "tokens_per_step": len(got) / stats["steps"]})
        print("{task:14s} plain {plain_tps:5.1f} tok/s, speculative {speculative_tps:5.1f} tok/s, "
              "{tokens_per_step:.2f} tokens per step, same output: {same_output}".format(**rows[-1]), flush=True)
    return rows


@torch.inference_mode()
def predictions(engine, ids):
    cache = KVCache(engine.model.config, 1, ids.shape[1], engine.device, engine.dtype)
    return engine.model(ids, cache)[0].float().cpu()


def quantization():
    rows, reference = [], None
    for bits in (16, 8, 4):
        engine = Engine()
        if bits < 16:
            quantize(engine.model.model.layers, bits)
        ids = torch.tensor([engine.tokenizer.encode(EVAL_TEXT)[:600]], device=engine.device)
        logits = predictions(engine, ids)
        loss = float(F.cross_entropy(logits[:-1], ids[0, 1:].cpu()))
        top = logits.argmax(-1)
        reference = top if reference is None else reference
        engine.stop_ids = set()
        prompt = engine.encode_chat(OPEN_PROMPT)
        speed, _ = rate(lambda: list(engine.generate_ids(prompt, max_new_tokens=NEW)))
        engine.stop_ids = {151645, 151643}
        rows.append({"bits": bits, "weights_gb": weight_bytes(engine.model) / 1e9, "loss": loss,
                     "same_next_token": float((top == reference).float().mean()), "tokens_per_s": speed,
                     "sample": Engine.generate(engine, "What is the capital of France?", max_new_tokens=20)})
        print("{bits:2d}-bit: weights {weights_gb:.2f} GB, loss {loss:.3f}, same next word {same_next_token:.0%}, "
              "{tokens_per_s:.1f} tok/s | {sample!r}".format(**rows[-1]), flush=True)
        del engine
    return rows


def pipeline():
    engine = Engine()
    engine.stop_ids = set()
    ids = engine.encode_chat(OPEN_PROMPT)
    single, expected = rate(lambda: list(engine.generate_ids(ids, max_new_tokens=NEW)))
    rows = [{"setup": "one process", "tokens_per_s": single, "largest_weights_gb": weight_bytes(engine.model) / 1e9,
             "kb_per_token": 0.0, "same_tokens": 1.0}]
    del engine
    for name, options in (("2 stages", {}), ("3 stages", {"stages": 3}),
                          ("2 stages, int8 hand-off", {"compress": True}),
                          ("2 stages, 5 ms per hop", {"delay_ms": 5.0})):
        with Pipeline(device=default_device(), **options) as pipe:
            sizes = pipe.reset(1)
            speed, got = rate(lambda: pipe.generate_ids(ids, NEW))
            before = pipe.bytes_sent
            pipe.generate_ids(ids, NEW)
            # Replies diverge after one different token, so count the matching start.
            same = next((i for i, (a, b) in enumerate(zip(got, expected)) if a != b), len(expected))
            rows.append({"setup": name, "tokens_per_s": speed, "largest_weights_gb": max(sizes) / 1e9,
                         "kb_per_token": (pipe.bytes_sent - before) / NEW / 1000,
                         "same_tokens": same / len(expected)})
    for row in rows:
        print("{setup:24s} {tokens_per_s:5.1f} tok/s, largest process holds {largest_weights_gb:.2f} GB, "
              "{kb_per_token:5.1f} KB sent per token, same reply for {same_tokens:.0%}".format(**row), flush=True)
    return rows


if __name__ == "__main__":
    name = sys.argv[1]
    result = {"speculative": speculative, "quantize": quantization, "pipeline": pipeline}[name]()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(result, indent=1))
