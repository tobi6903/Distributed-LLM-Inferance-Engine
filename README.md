# Distributed LLM Inference Engine

A small LLM serving system built from scratch, to study scheduling in distributed inference.
See [ROADMAP.md](ROADMAP.md) for the plan.

**Status:** milestones M1 (engine), M2 (serving), M3 (batching, block-based KV cache) and M4 (multiple workers) are complete. The tests check the output against Hugging Face on CPU, and Apple GPU output against CPU.

## Baseline
Apple M1, 8 GB, one request, 41-token prompt, 64 new tokens, median of 3 runs (`python -m scripts.benchmark`).

| Device | Time to first token | Tokens/sec | Weights | KV cache per 1024 tokens |
|---|---|---|---|---|
| CPU, float32 | 134 ms | 14.7 | 1.98 GB | 25 MB |
| Apple GPU, float16 | 52 ms | 27.9 | 0.99 GB | 13 MB |

## Layout
- `engine/model.py`: Qwen2 decoder
- `engine/kv_cache.py`: preallocated key-value cache for a single request
- `engine/blocks.py`, `engine/runner.py`: block-based cache and batched model passes
- `engine/scheduler.py`: static, dynamic and continuous batching, admission and preemption
- `engine/sampling.py`: greedy, temperature, top-k, top-p
- `engine/generator.py`: token-by-token generation
- `server/`: request queue and streaming API (one worker)
- `gateway/`: routing, health checks and failure recovery across workers
- `bench/loadgen.py`: load generator
- `tests/`, `scripts/`, `results/`

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```
The model is `Qwen/Qwen2.5-0.5B-Instruct`, stored in `models/qwen2.5-0.5b-instruct`.

```bash
python -m pytest
python -m scripts.chat "What is a KV cache?"
python -m scripts.benchmark
```

## Serving
```bash
python -m server
```
Set `ENGINE_API_KEY` to require `Authorization: Bearer <key>`. The server listens only on this machine by default.

- `POST /v1/chat/completions`: OpenAI-style, with `"stream": true` for server-sent events
- `GET /health`: queued and running request counts

```bash
python -m bench.loadgen --rate 1.0 --requests 30 --workload mixed --out results/run.json
```

## First load test (M2: one request at a time, no batching)
Apple M1 GPU, 30 requests (24 short, 6 long), fixed output lengths, one run per rate, seed 0. A single run each, so treat the figures as indicative.

| Arrival rate | Median time to first token | p95 time to first token | Output tokens/sec |
|---|---|---|---|
| 0.2 requests/sec | 0.44 s | 3.2 s | 7.3 |
| 1.0 requests/sec | 14.6 s | 25.1 s | 22.2 |

At 1 request/sec the server cannot keep up, and short requests wait behind long ones. M3 (batching) targets this.

## Batching comparison (M3)
Apple M1 GPU on mains power, batch limit 8, 30 requests per run (24 short, 6 long), mean of 5 seeds, no failed requests. Spreads are in [results/m3/summary.md](results/m3/summary.md). Reproduce with `python -m bench.compare`.

At 2.0 requests/sec:

| Method | Median first token | p95 first token | Median total, short | Median total, long | p95 total | Output tokens/sec |
|---|---|---|---|---|---|---|
| One at a time | 21.4 s | 51.1 s | 27.8 s | 29.9 s | 52.2 s | 23.7 |
| Static | 9.5 s | 19.8 s | 12.6 s | 19.3 s | 23.9 s | 39.3 |
| Dynamic | 10.8 s | 19.7 s | 11.3 s | 20.3 s | 26.3 s | 38.7 |
| Continuous | 0.3 s | 1.4 s | 2.2 s | 16.1 s | 17.9 s | 57.5 |

- Continuous batching gave about 2.4 times the output throughput of one-at-a-time serving, and about a third of its p95 total time.
- It was best on waiting time, total time and throughput at all three rates.
- Its cost: tokens arrive further apart under load (89 ms against 40 ms one at a time).

**Limits:** one laptop, one 0.5B model, 30-request runs.

### An earlier result that was wrong
A first comparison, on a slower engine, showed continuous batching barely improving throughput and making long requests slower. Profiling traced this to inefficient model code (key copies in attention, and input shapes that the Apple GPU handles badly). After the fixes, that trade-off disappeared. Details are in [EXPERIMENTS.md](EXPERIMENTS.md); the old data is in `results/m3_before_fix/` (at rates 0.25, 0.5 and 1.0).

## Multiple workers (M4)
```bash
python -m gateway.cluster --workers 3 --policy least-connections
```
The gateway listens on port 8000 and offers the same chat API. Policies: `round-robin`, `least-connections`, `least-queue`, `load-aware`. Workers are full replicas of the model (data-parallel).

**Failures:** a worker is used only after it passes a health check. If it crashes or freezes, its requests move to another worker. A client never receives the same text twice: the next worker continues after the tokens already delivered. With temperature 0 the reply is unchanged; with sampling it remains a valid continuation but may differ.

**Live check:** three workers, 40 requests at 1 req/s, one busy worker killed. All 40 completed at full length, including three that were mid-reply (`results/m4_kill_worker.json`). This checks behaviour, not speed: the three workers share one GPU.

**Limits:** the gateway itself is a single point of failure, and it has no queue of its own.
