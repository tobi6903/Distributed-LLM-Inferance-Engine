# Distributed LLM Inference Engine: Plan

## Goal
A small serving system built from scratch (engine, batching, KV cache, scheduler, workers), used to answer one research question with measurements.

**Research question:** Does a workload-aware scheduler reduce tail latency compared with round robin and least-loaded routing, when request lengths vary widely?

**Hypothesis:** It helps most with mixed short and long requests near full load, and little at low load. A result that disproves this is still a result.

## Rules
1. A box is ticked only when the feature runs and has a test.
2. Claim only ticked features. Replicas are not "model-parallel".
3. You should be able to explain every component. Write the scheduler policy yourself.
4. Every number in the report comes from a script in this repository.

## Architecture
```
load generator -> API gateway -> scheduler -+-> worker 1 (batcher + engine + KV cache) -+-> SSE stream
                                            +-> worker 2 -------------------------------+
                                            +-> worker 3 -------------------------------+
                                  health checks, metrics
```

**Stack:** Python, PyTorch, asyncio, FastAPI, gRPC or HTTP, Prometheus, Grafana, pytest, Locust, Docker.
**Left out until needed:** Redis, Ray. **vLLM:** comparison baseline only.

## Milestones
Do them in order. Each one leaves a project you can describe.

### M1: Engine
- [x] Qwen2.5-0.5B loaded into our own model code
- [x] KV cache, greedy and sampling
- [x] Output matches Hugging Face
- [x] Baseline: tokens/sec, time to first token, memory

### M2: Serving
- [x] Streaming API (SSE), request validation, API key
- [x] Request queue, cancellation, timeouts
- [x] Load generator: arrival rate and prompt/output length mix

### M3: Batching and KV cache
- [x] Static, dynamic, then continuous batching
- [x] Block-based KV cache with memory tracking
- [x] Admission control and preemption when memory is full
- [x] Experiment: batching methods, throughput against latency

**Application checkpoint A:** "Built an LLM inference server with continuous batching and measured its performance."

### M4: Multiple workers
- [ ] Three replicas, registration, health checks
- [ ] Round robin, least connections, least queue length, load-aware
- [ ] Failure detection, retry, reassignment, recovery
- [ ] Rule for requests that fail midway through streaming (no duplicated text)

### M5: Adaptive scheduler (the research)
- [ ] Simulator calibrated with real timings, for cheap experiments
- [ ] Output-length predictor
- [ ] Adaptive policy using queue, prompt length, predicted output, free cache, recent latency
- [ ] Comparison on real workers, checked against the simulator

**Application checkpoint B:** "Designed an adaptive scheduler and evaluated it against standard baselines." State the actual result.

### M6: Evidence
- [ ] Metrics dashboard
- [ ] Cloud GPU runs, with vLLM as a reference point
- [ ] Technical report and README with graphs
- [ ] Demo video: load, compare schedulers, kill a worker, recover

### M7: Extensions, pick by interest
- [ ] Prefix caching and cache-aware routing
- [ ] Pipeline parallelism across workers
- [ ] Quantization
- [ ] Speculative decoding
- [ ] Docker packaging

## Experiment design
| Item | Choice |
|---|---|
| Baselines | Round robin, least connections, least queue length, load-aware |
| Workloads | All short, all long, mixed, bursty |
| Load | Low, near capacity, over capacity; also 10, 50, 100 and 200 concurrent requests where hardware allows |
| Metrics | p50/p95/p99 latency, time to first token, inter-token latency, total time, requests/sec, tokens/sec, utilization, memory, recovery time |
| Rigor | At least 5 runs each, fixed seeds, variance shown, ablation of each scheduler feature |

## Risks
| Risk | Response |
|---|---|
| 8 GB M1 cannot hold much load | Small model, simulator, cloud GPUs for final runs |
| Three local workers share one chip | Use local runs for correctness only |
| Cloud cost | Set a budget before M6 |
| Adaptive scheduler shows no gain | Report when and why; keep the ablation |
| Application deadline arrives early | Submit with the last completed checkpoint, describe the rest as ongoing |

## Work habits
- Start a Git repository now and commit each working feature.
- Keep a short experiment log: what you ran, what you saw, what you changed.
