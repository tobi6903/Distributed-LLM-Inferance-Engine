"""Single-request baseline: time to first token, decode speed, memory."""
import statistics
import time

import torch

from engine.generator import Engine
from engine.kv_cache import KVCache

PROMPT = "Explain how a transformer generates text, step by step."
NEW_TOKENS, RUNS = 64, 3


def run(engine, ids):
    engine.stop_ids = set()  # fixed output length makes runs comparable
    start = time.perf_counter()
    times = [time.perf_counter() for _ in engine.generate_ids(ids, max_new_tokens=NEW_TOKENS)]
    return times[0] - start, (len(times) - 1) / (times[-1] - times[0])


for device in ["cpu"] + (["mps"] if torch.backends.mps.is_available() else []):
    engine = Engine(device=device)
    ids = engine.encode_chat(PROMPT)
    run(engine, ids)  # warm-up
    results = [run(engine, ids) for _ in range(RUNS)]
    cache = KVCache(engine.model.config, 1, 1024, engine.device, engine.dtype)
    weights = sum(p.numel() * p.element_size() for p in engine.model.parameters())
    print(f"{device} ({engine.dtype}): prompt {len(ids)} tokens, "
          f"TTFT {statistics.median(r[0] for r in results) * 1000:.0f} ms, "
          f"{statistics.median(r[1] for r in results):.1f} tokens/s, "
          f"weights {weights / 1e9:.2f} GB, KV cache per 1024 tokens {cache.memory_bytes() / 1e6:.0f} MB")
    del engine, cache
