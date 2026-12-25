"""Open-loop load generator: requests arrive at random times at a chosen rate,
whether or not earlier ones have finished, as real users do.

Usage: python -m bench.loadgen --rate 0.5 --requests 30 --workload mixed
"""
import argparse
import asyncio
import json
import math
import os
import random
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import httpx


@dataclass(frozen=True)
class Spec:
    at: float          # seconds after the start
    kind: str
    prompt_words: int
    max_tokens: int


@dataclass
class Result:
    kind: str
    status: str = "ok"
    ttft: float | None = None
    total: float | None = None
    tokens: int = 0
    prompt_tokens: int = 0


# (prompt words, output tokens), each an inclusive range
SHAPES = {"short": ((10, 40), (8, 32)), "long": ((200, 600), (128, 256))}
LONG_SHARE = {"short": 0.0, "long": 1.0, "mixed": 0.2}
WORDS = "the system reads each request and writes a short answer about data queues and memory".split()


def make_specs(n: int, rate: float, workload: str, seed: int, surprise: float = 0.0) -> list[Spec]:
    """The same arguments always give the same requests at the same times."""
    rng = random.Random(seed)
    # An exact share of long requests, in random order: drawing each one separately
    # can leave a small run with none at all.
    n_long = round(n * LONG_SHARE[workload])
    kinds = ["long"] * n_long + ["short"] * (n - n_long)
    rng.shuffle(kinds)
    specs, at = [], 0.0
    for kind in kinds:
        at += rng.expovariate(rate)  # Poisson arrivals
        words, tokens = SHAPES[kind]
        specs.append(Spec(at, kind, rng.randint(*words), rng.randint(*tokens)))
    if surprise:
        # Shuffle output lengths among a share of requests, so prompts stop predicting them.
        chosen = rng.sample(range(n), round(n * surprise))
        lengths = [specs[i].max_tokens for i in chosen]
        rng.shuffle(lengths)
        for i, length in zip(chosen, lengths):
            specs[i] = replace(specs[i], max_tokens=length)
    return specs


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


def summarize(results: list[Result], duration: float) -> dict:
    ok = [r for r in results if r.status == "ok"]
    measures = {
        "ttft_s": [r.ttft for r in ok],
        "inter_token_s": [(r.total - r.ttft) / (r.tokens - 1) for r in ok if r.tokens > 1],
        "total_s": [r.total for r in ok],
    }
    errors = {}
    for r in results:
        if r.status != "ok":
            errors[r.status] = errors.get(r.status, 0) + 1
    return {
        "completed": len(ok),
        "errors": errors,
        "duration_s": duration,
        "requests_per_s": len(ok) / duration,
        "output_tokens_per_s": sum(r.tokens for r in ok) / duration,
        **{name: {"mean": sum(v) / len(v) if v else None,
                  "p50": percentile(v, 50), "p95": percentile(v, 95), "p99": percentile(v, 99)}
           for name, v in measures.items()},
    }


async def send(client: httpx.AsyncClient, spec: Spec, rng_words: str, system: str | None = None) -> Result:
    result = Result(spec.kind)
    opening = [{"role": "system", "content": system}] if system else []
    body = {"messages": opening + [{"role": "user", "content": rng_words}], "max_tokens": spec.max_tokens,
            "stream": True, "ignore_eos": True}
    start = time.perf_counter()
    finished = False
    try:
        async with client.stream("POST", "/v1/chat/completions", json=body) as response:
            if response.status_code != 200:
                result.status = f"http_{response.status_code}"
                return result
            async for line in response.aiter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                data = json.loads(line[6:])
                if "error" in data:
                    result.status = data["error"]["message"]
                    return result
                if "usage" in data:
                    finished = True
                    result.tokens = data["usage"]["completion_tokens"]
                    result.prompt_tokens = data["usage"]["prompt_tokens"]
                elif result.ttft is None:
                    result.ttft = time.perf_counter() - start
        result.total = time.perf_counter() - start
        if not finished:
            result.status = "incomplete_stream"
    except httpx.HTTPError as error:
        result.status = type(error).__name__
    return result


def prompt_for(i: int, words: int) -> str:
    return " ".join(WORDS[(i + j) % len(WORDS)] for j in range(words))


async def run(client: httpx.AsyncClient, specs: list[Spec]) -> tuple[list[Result], float]:
    start = time.perf_counter()

    async def one(i: int, spec: Spec) -> Result:
        await asyncio.sleep(max(0.0, spec.at - (time.perf_counter() - start)))
        return await send(client, spec, prompt_for(i, spec.prompt_words))

    results = await asyncio.gather(*(one(i, s) for i, s in enumerate(specs)))
    return results, time.perf_counter() - start


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--rate", type=float, default=0.5, help="average requests per second")
    parser.add_argument("--requests", type=int, default=30)
    parser.add_argument("--workload", choices=LONG_SHARE, default="mixed")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, help="save the summary and every request as JSON")
    args = parser.parse_args()

    key = os.environ.get("ENGINE_API_KEY")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    specs = make_specs(args.requests, args.rate, args.workload, args.seed)
    limits = httpx.Limits(max_connections=None)  # never hold a request back on the client side
    async with httpx.AsyncClient(base_url=args.url, headers=headers, timeout=600, limits=limits) as client:
        results, duration = await run(client, specs)

    report = {"settings": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
              "summary": summarize(results, duration)}
    print(json.dumps(report, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({**report, "requests": [asdict(r) for r in results]}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
