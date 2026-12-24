"""Sharing cached blocks between requests that start the same way."""
import pytest
import torch

from engine.blocks import BlockPool
from engine.config import DEFAULT_MODEL_DIR
from engine.generator import Engine
from engine.scheduler import Batcher, Sequence
from gateway.workers import AdaptiveCacheAware, CacheAware, Flight, RequestInfo, Worker
from test_scheduler import Runner, drain


def held(pool, tokens):
    blocks = []
    assert pool.grow(blocks, len(tokens))
    pool.publish(tokens, blocks)
    return blocks


def test_match_returns_shared_full_blocks_and_leaves_a_token():
    pool = BlockPool(10, 4)
    pool.release(held(pool, list(range(8))))
    assert len(pool.match(list(range(8)) + [99])) == 2
    assert len(pool.match(list(range(8)))) == 1  # one token must still be processed
    assert pool.match([5, 5, 5, 5, 5]) == []


def test_the_same_tokens_after_a_different_start_do_not_match():
    pool = BlockPool(10, 4)
    pool.release(held(pool, [1] * 4 + [2] * 4))
    assert pool.match([3] * 4 + [2] * 4 + [0]) == []


def test_cached_blocks_are_dropped_when_space_is_needed_and_never_while_used():
    pool = BlockPool(2, 4)
    tokens = list(range(8))
    mine = held(pool, tokens)
    other = []
    assert not pool.grow(other, 1)  # both blocks are in use
    pool.release(mine)
    assert pool.free_blocks == 2 and pool.grow(other, 1)
    assert len(pool.match(tokens + [0])) == 1  # the start survived; the end was dropped first


def test_a_shared_block_is_freed_only_by_its_last_user():
    pool = BlockPool(4, 4)
    first = held(pool, list(range(4)))
    second = pool.match(list(range(5)))
    assert second == first[:1]
    pool.release(first)
    assert pool.free_blocks == 3
    pool.release(second)
    assert pool.free_blocks == 4


def batcher(blocks=100, **options):
    pool = BlockPool(blocks, 4)
    return Batcher(Runner(), pool, "continuous", prefix_cache=True, **options), pool


def test_second_request_reuses_the_first_ones_opening():
    b, pool = batcher()
    for _ in range(2):
        b.add(Sequence(list(range(10)), 3))
    drain(b)
    assert b.prompt_tokens == 20 and b.reused_tokens == 8
    assert pool.free_blocks == pool.num_blocks


def test_preemption_still_finishes_everything_with_sharing():
    b, pool = batcher(blocks=6)
    sequences = [Sequence([1, 2, 3, 4, 5], 10) for _ in range(3)]
    for s in sequences:
        b.add(s)
    drain(b)
    assert b.preemptions > 0 and all(s.generated == [7] * 10 for s in sequences)
    assert pool.free_blocks == pool.num_blocks


def test_a_failed_request_is_not_cached():
    class Broken(Runner):
        def prefill(self, s):
            raise RuntimeError("boom")

    pool = BlockPool(10, 4)
    b = Batcher(Broken(), pool, "continuous", prefix_cache=True)
    b.add(Sequence(list(range(10)), 3))
    b.step(0)
    assert pool.match(list(range(10))) == []


def test_router_follows_the_opening_until_that_worker_is_overloaded():
    router = CacheAware(slack=1)
    a, b = Worker("a"), Worker("b")
    request = RequestInfo(10, 256, 64, prefix=7)
    first = router.choose([a, b], request)
    assert router.choose([a, b], request) is first
    first.flights = {Flight(1), Flight(1)}
    assert router.choose([a, b], request) is not first


needs_model = pytest.mark.skipif(not (DEFAULT_MODEL_DIR / "model.safetensors").exists(),
                                 reason="model not downloaded")
SYSTEM = "You are a careful assistant. Answer briefly and do not invent facts. " * 8
QUESTIONS = ["What is the capital of France?", "Count to five.", "Name a fruit.", "What is 12 plus 30?"]


@needs_model
@pytest.mark.parametrize("device", ["cpu"] + (["mps"] if torch.backends.mps.is_available() else []))
def test_replies_are_the_same_with_and_without_the_cache(device):
    engine = Engine(device=device)
    prompts = [engine.encode_messages([{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}])
               for q in QUESTIONS]
    alone = [list(engine.generate_ids(p, max_new_tokens=20)) for p in prompts]
    pool = BlockPool(128, 16)
    b = Batcher(engine.runner(pool), pool, "continuous", max_batch=4, prefix_cache=True)
    for _ in range(2):  # the second round finds everything cached
        sequences = [Sequence(p, 20) for p in prompts]
        for s in sequences:
            b.add(s)
        while b.running or b.waiting:
            b.step(0)
        assert [s.generated for s in sequences] == alone
    assert b.reused_tokens > b.prompt_tokens * 0.8


def test_adaptive_limit_is_tight_for_popular_openings_and_loose_for_rare_ones():
    router = AdaptiveCacheAware(base=2, cap=8)
    router.recent.extend([1] * 90 + [2] * 10)
    assert router.limit(1, workers=3) == 2
    assert router.limit(2, workers=3) == pytest.approx(2 / 0.3)
    router.recent.extend([3])
    assert router.limit(3, workers=3) == 8
