# Experiment log

## M2: first-come, first-served baseline
- **Ran:** `python -m bench.loadgen --rate {0.2,1.0} --requests 30 --workload mixed`, seed 0, Apple M1 GPU.
- **Saw:** at 1.0 req/s median time to first token rose from 0.44 s to 14.6 s. Time between tokens stayed near 38 ms, so the delay is queueing. Raw data: `results/`.
- **Found a flaw:** the first version of the load generator drew each request's length independently and produced no long requests in a run of 20. It now sends an exact share. The earlier results were discarded.
- **Next:** batching, then repeat with at least 5 runs per setting.

## M3: first attempt at the batching comparison (discarded)
- **What happened:** the lid was closed at 01:14 on battery and the Mac slept; 30 of 60 runs finished. Data kept in `results/m3_interrupted/`, not used.
- **Changes:** `bench/compare.py` now requires mains power, discards a run that spans sleep, and alternates between methods so drift does not favour any of them.

## M3: batching comparison
- **Ran:** `python -m bench.compare`: 4 methods x 3 rates x 5 seeds, on mains power. Raw data in `results/m3/`.
- **Expected:** continuous batching to improve both waiting time and throughput.
- **Saw:** first-token time improved greatly; output throughput did not (21.6 against 20.2 tokens/s at 1 req/s); long requests and inter-token time got worse.
- **Open question:** why throughput is far below the decode-only probe. Guesses, none tested: long prompts stalling the batch, the cost of copying cached keys each step, the GPU preparing new tensor shapes.
- **Next:** profile one busy run and time prefill, cache copying and decoding separately.

## M3 follow-up: why batching gave little extra throughput
Ran `python -m bench.profile trace|steps|ops|padding` on an M1 GPU, on battery (Low Power Mode off). Raw data in `results/profile/`.

**Where a busy run goes** (continuous, 1 req/s, seeds 0-2, second pass): decoding about 85-90% of wall time, prompt reading (prefill) 8-13%, idle and everything else under 5%.

**Why decoding is slow**
- Mean batch was 3.7-4.5, not 8, and almost all decode time was in steps holding a request longer than 192 tokens. Decode speed was about 24 tokens/s. The earlier probe (45) used a full batch and short contexts.
- A batch of 8 with one 768-token request and seven 64-token ones took as long per step as eight long ones (360 ms against 179 ms for eight short).

**Cost by operation** (all 24 layers, batch 8, 768 keys)
| Operation | Now | Alternative, timed on its own |
|---|---|---|
| Expanding keys for each query head, then attention | 145 + 16 ms | 10 ms, grouping query heads with no key copy |
| MLP | 92 ms | 19 ms, with a 2-D input |
| Output layer, including copy to CPU | 47 ms | 7 ms, with a 2-D input |

**My earlier guesses**
- Long prompts stalling the batch: real but minor (prefill 8-13%).
- Copying cached keys in the block cache: small (41 of 356 ms per step at batch 8, 768 tokens). The large copy is inside attention instead.
- New tensor shapes: minor (second pass about 5-7% faster).
- HTTP overhead: not a factor; a replay without it ran at the same speed.

**Not yet shown:** that the alternatives give the same output inside the engine, or how much end-to-end speed they gain. The M3 results describe the engine before any fix.

## M3 follow-up: fixes applied
- **Changes (`engine/model.py`):** query heads are grouped instead of copying keys; matrix inputs are flattened to 2-D.
- **A regression on the way:** single-request speed fell from about 28 to 17 tokens/s. Without the old key copy, attention received a cache slice with gaps in memory. An A/B run confirmed it; making the keys contiguous restored 27.6 tokens/s.
- **Checks:** all 40 tests pass, including token-for-token comparisons with Hugging Face and with single requests.

| Decode step, batch 8 | Before | After |
|---|---|---|
| 64-token context | 179 ms | 45 ms |
| 768-token context | 356 ms | 94 ms |

| Replay at 1 req/s, second pass, output tokens/s | Before | After |
|---|---|---|
| Continuous, seeds 0 / 1 / 2 | 21.7 / 22.1 / 21.6 | 33.4 / 42.3 / 42.1 |
| One at a time, seed 0 | 20.4 | 23.9 |

All on battery, Low Power Mode off. "Before" data is in `results/profile_before/`.

- **Still true:** one long request slows the whole batch (93 ms against 45 ms), mostly from copying its padded cache.
- **Next:** rerun `bench.compare`. Mean batch is now about 2 at 1 req/s, so add a higher rate to load the server fully.

## M3 rerun after the fixes
- **Ran:** `python -m bench.compare` at 0.5, 1 and 2 req/s, 4 methods x 5 seeds, mains power. 60/60 runs, no failed requests.
- **Saw:** continuous batching best on first token, total time and throughput at every rate. At 2 req/s: 57.5 against 23.7 tokens/s, p95 total 17.9 s against 52.2 s. Inter-token time 89 ms against 40 ms.
- **Learned:** the earlier "long requests pay for continuous batching" finding came from a slow engine, not from the batching method. Profile before explaining a benchmark.

## M4: killing a worker
- **First try:** 3 of 40 requests failed with 503, all in the first seconds. The gateway used workers that had registered but were still loading. Fixed: a new worker must pass a health check first.
- **Also found by tests:** a frozen worker was not handled, because failure was only watched for after its reply had started. Fixed.
- **Second try:** 40 of 40 completed; three moved mid-reply.
