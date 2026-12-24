"""Where does the time go in a busy run?

Replays the load-test arrivals straight into the scheduler (no HTTP) and times
every model call. Each call returns its result to the CPU, so the GPU has
finished when the timer stops and no extra synchronisation is needed.

Usage: python -m bench.profile trace --method continuous --seed 0
       python -m bench.profile steps | ops | padding | prefix
"""
import argparse
import json
import time
from pathlib import Path

import torch

from engine.blocks import BlockPool
from engine.generator import Engine
from engine.runner import BlockCacheView
from engine.scheduler import Batcher, Sequence

from .loadgen import make_specs, prompt_for
from .simulate import CostModel

OUT = Path("results/profile")
BATCH = {"one-at-a-time": 1, "continuous": 8}
CACHE_TOKENS, BLOCK = 16384, 16


class TimedRunner:
    def __init__(self, runner):
        self.runner, self.calls = runner, []

    def _time(self, kind, sequences, call):
        lengths = [s.length for s in sequences]
        start = time.perf_counter()
        result = call()
        longest = max(s.length for s in sequences)
        self.calls.append({"kind": kind, "seconds": time.perf_counter() - start, "batch": len(sequences),
                           "longest": longest, "tokens_in": sum(s.length for s in sequences) - sum(lengths)})
        return result

    def prefill(self, sequence):
        return self._time("prefill", [sequence], lambda: self.runner.prefill(sequence))

    def decode(self, sequences):
        return self._time("decode", sequences, lambda: self.runner.decode(sequences))


def replay(engine, method, rate, seed):
    specs = make_specs(30, rate, "mixed", seed)
    pool = BlockPool(CACHE_TOKENS // BLOCK, BLOCK)
    runner = TimedRunner(engine.runner(pool))
    batcher = Batcher(runner, pool, "continuous", BATCH[method])
    arrivals = [(s.at, Sequence(engine.encode_chat(prompt_for(i, s.prompt_words)), s.max_tokens,
                                ignore_eos=True)) for i, s in enumerate(specs)]
    pending, idle, tokens = list(arrivals), 0.0, 0
    start = time.perf_counter()
    while pending or batcher.running or batcher.waiting:
        now = time.perf_counter() - start
        while pending and pending[0][0] <= now:
            batcher.add(pending.pop(0)[1])
        if batcher.delay(now) is None:
            wait = pending[0][0] - now
            time.sleep(wait)
            idle += wait
            continue
        tokens += sum(o.token is not None for o in batcher.step(now))
    wall = time.perf_counter() - start
    return {"wall_s": wall, "idle_s": idle, "output_tokens": tokens,
            "preemptions": batcher.preemptions, "calls": runner.calls}


def describe(label, r):
    total = {k: sum(c["seconds"] for c in r["calls"] if c["kind"] == k) for k in ("prefill", "decode")}
    decodes = [c for c in r["calls"] if c["kind"] == "decode"]
    decoded = sum(c["batch"] for c in decodes)
    other = r["wall_s"] - r["idle_s"] - total["prefill"] - total["decode"]
    print(f"{label}: wall {r['wall_s']:.1f}s = prefill {total['prefill']:.1f} + decode {total['decode']:.1f} "
          f"+ idle {r['idle_s']:.1f} + other {other:.1f} | {r['output_tokens'] / r['wall_s']:.1f} tok/s | "
          f"mean batch {decoded / len(decodes):.1f} | decode tok/s {decoded / total['decode']:.1f} | "
          f"preemptions {r['preemptions']}", flush=True)


@torch.inference_mode()
def steps(engine):
    """Time one decode step, and the cache copying inside it, at fixed sizes."""
    pool = BlockPool(CACHE_TOKENS // BLOCK, BLOCK)
    runner = engine.runner(pool)
    c = engine.model.config
    rows = []
    for context in (64, 256, 768):
        for batch in (1, 2, 4, 8):
            sequences = [Sequence([100] * context, 64) for _ in range(batch)]
            for s in sequences:
                pool.grow(s.blocks, context + 64)
                runner.prefill(s)
                s.generated.append(100)

            def decode():
                runner.decode(sequences)

            def copy():  # the same writes and reads as one decode step, without the model
                view = BlockCacheView(runner, sequences, 1)
                fresh = torch.zeros(batch, c.num_key_value_heads, 1, c.head_dim,
                                    device=engine.device, dtype=engine.dtype)
                for layer in range(c.num_hidden_layers):
                    view.write(layer, fresh, fresh)
                torch.mps.synchronize()

            timed = {}
            for name, action in (("decode", decode), ("copy", copy)):
                for _ in range(3):
                    action()  # warm up
                torch.mps.synchronize()
                start = time.perf_counter()
                for _ in range(10):
                    action()
                timed[name] = (time.perf_counter() - start) / 10
            rows.append({"context": context, "batch": batch, "decode_ms": timed["decode"] * 1000,
                         "copy_ms": timed["copy"] * 1000, "tokens_per_s": batch / timed["decode"]})
            print("context {context:4d} batch {batch}: step {decode_ms:6.1f} ms, of which copying "
                  "{copy_ms:5.1f} ms -> {tokens_per_s:5.1f} tok/s".format(**rows[-1]), flush=True)
            for s in sequences:
                pool.release(s.blocks)
    return rows


def timed(action, repeats=10):
    for _ in range(3):
        action()  # warm up
    torch.mps.synchronize()
    start = time.perf_counter()
    for _ in range(repeats):
        action()
    torch.mps.synchronize()
    return (time.perf_counter() - start) / repeats * 1000


@torch.inference_mode()
def ops(engine):
    """Cost of each kind of operation in one decode step (all layers), by batch and key length."""
    c, model = engine.model.config, engine.model
    repeat = c.num_attention_heads // c.num_key_value_heads
    rows = []
    for total in (128, 768):
        for batch in (1, 8):
            def tensor(*shape):
                return torch.randn(*shape, device=engine.device, dtype=engine.dtype)

            x = tensor(batch, 1, c.hidden_size)
            q = tensor(batch, c.num_attention_heads, 1, c.head_dim)
            keys = tensor(batch, c.num_key_value_heads, total, c.head_dim)
            full = keys.repeat_interleave(repeat, dim=1)
            mask = torch.ones(batch, 1, 1, total, dtype=torch.bool, device=engine.device)
            flat = x.reshape(batch, c.hidden_size)
            # Alternative to expanding the keys: line the query heads up along the query axis.
            grouped = q.reshape(batch, c.num_key_value_heads, repeat, c.head_dim)
            actions = {
                "mlp": lambda: [layer.mlp(x) for layer in model.model.layers],
                "expand_keys": lambda: [(keys.repeat_interleave(repeat, 1), keys.repeat_interleave(repeat, 1))
                                        for _ in model.model.layers],
                "attention": lambda: [torch.nn.functional.scaled_dot_product_attention(q, full, full, attn_mask=mask)
                                      for _ in model.model.layers],
                "output_layer": lambda: torch.nn.functional.linear(x, model.model.embed_tokens.weight).cpu(),
                "mlp_flat": lambda: [layer.mlp(flat) for layer in model.model.layers],
                "output_flat": lambda: torch.nn.functional.linear(flat, model.model.embed_tokens.weight).cpu(),
                "attention_grouped": lambda: [torch.nn.functional.scaled_dot_product_attention(
                    grouped, keys, keys, attn_mask=mask) for _ in model.model.layers],
            }
            rows.append({"keys": total, "batch": batch, **{k: timed(a) for k, a in actions.items()}})
            print("keys {keys:4d} batch {batch}: mlp {mlp:5.1f}  expand_keys {expand_keys:5.1f}  "
                  "attention {attention:6.1f}  output_layer {output_layer:5.1f} ms | alternatives: mlp_flat {mlp_flat:5.1f}  "
                  "output_flat {output_flat:5.1f}  attention_grouped {attention_grouped:5.1f} ms".format(**rows[-1]),
                  flush=True)
    return rows


@torch.inference_mode()
def padding(engine):
    """Does one long request make a whole batch of short ones slower?"""
    pool = BlockPool(CACHE_TOKENS // BLOCK, BLOCK)
    runner = engine.runner(pool)
    rows = []
    for name, lengths in (("8 short", [64] * 8), ("7 short + 1 long", [64] * 7 + [768]), ("8 long", [768] * 8)):
        sequences = [Sequence([100] * n, 64) for n in lengths]
        for s in sequences:
            pool.grow(s.blocks, len(s.prompt_ids) + 64)
            runner.prefill(s)
            s.generated.append(100)
        rows.append({"batch": name, "step_ms": timed(lambda: runner.decode(sequences))})
        print(f"{name:18s} step {rows[-1]['step_ms']:6.1f} ms", flush=True)
        for s in sequences:
            pool.release(s.blocks)
    return rows


@torch.inference_mode()
def prefix(engine):
    """Time to the first token with a long opening: read in full, or already cached."""
    fitted = CostModel()
    rows = []
    for opening in (250, 500, 1000, 2000):
        times = {}
        for cached in (False, True):
            pool = BlockPool(CACHE_TOKENS // BLOCK, BLOCK)
            batcher = Batcher(engine.runner(pool), pool, "continuous", 8, prefix_cache=cached)
            samples = []
            for trial in range(6):
                # The same opening every time, then 32 tokens that differ.
                tokens = [1000 + i % 500 for i in range(opening)] + [2000 + trial] * 32
                sequence = Sequence(tokens, 1, ignore_eos=True)
                batcher.add(sequence)
                start = time.perf_counter()
                batcher.step(0)
                samples.append(time.perf_counter() - start)
            times[cached] = sorted(samples[1:])[2] * 1000  # median; the first run fills the cache
        rows.append({"opening": opening, "full_ms": times[False], "cached_ms": times[True],
                     "simulator_full_ms": fitted.prefill(opening + 32) * 1000})
        print("opening {opening:4d} tokens: full {full_ms:6.0f} ms, cached {cached_ms:5.0f} ms "
              "(simulator assumes {simulator_full_ms:.0f} ms for a full read)".format(**rows[-1]), flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["trace", "steps", "ops", "padding", "prefix"])
    parser.add_argument("--method", choices=BATCH, default="continuous")
    parser.add_argument("--rate", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    engine = Engine(device="mps")
    if args.what != "trace":
        measure = {"steps": steps, "ops": ops, "padding": padding, "prefix": prefix}[args.what]
        (OUT / f"{args.what}.json").write_text(json.dumps(measure(engine), indent=1))
        return
    # The first pass meets every tensor shape for the first time; the second repeats them.
    report = {}
    for name in ("first pass", "second pass"):
        report[name] = replay(engine, args.method, args.rate, args.seed)
        describe(f"{args.method} seed {args.seed}, {name}", report[name])
    (OUT / f"{args.method}_seed{args.seed}.json").write_text(json.dumps(report))


if __name__ == "__main__":
    main()
