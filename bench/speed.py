"""Quick CPU speed check, to compare a container with the same machine outside it.

Usage: python -m bench.speed [--device cpu]
"""
import argparse
import platform
import statistics
import time

from engine.generator import Engine

parser = argparse.ArgumentParser()
parser.add_argument("--device", default="cpu")
args = parser.parse_args()
engine = Engine(device=args.device)
engine.stop_ids = set()  # always generate the full length
ids = engine.encode_chat("Explain how rain forms.")
list(engine.generate_ids(ids, max_new_tokens=4))  # warm-up
speeds = []
for _ in range(3):
    start = time.perf_counter()
    count = len(list(engine.generate_ids(ids, max_new_tokens=32)))
    speeds.append(count / (time.perf_counter() - start))
print(f"{platform.system()} {platform.machine()} {args.device}: {statistics.median(speeds):.1f} tokens/s")
