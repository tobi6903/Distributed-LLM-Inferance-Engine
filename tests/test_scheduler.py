"""Scheduling and memory rules, without a real model."""
import pytest
import torch

from engine.blocks import BlockPool
from engine.scheduler import Batcher, Sequence


class Runner:
    """Always predicts token 7, and records the size of each decode batch."""

    def __init__(self):
        self.batches = []

    def prefill(self, s):
        s.length = len(s.tokens)
        return self._logits()

    def decode(self, sequences):
        self.batches.append(len(sequences))
        for s in sequences:
            s.length += 1
        return [self._logits() for _ in sequences]

    def _logits(self):
        logits = torch.zeros(10)
        logits[7] = 1
        return logits


def make(policy="continuous", blocks=100, **options):
    pool = BlockPool(blocks, 4)
    return Batcher(Runner(), pool, policy, **options), pool


def drain(batcher, now=100.0):
    done = []
    for _ in range(1000):
        done += [o.sequence for o in batcher.step(now) if o.finished]
        if not batcher.running and not batcher.waiting:
            return done
    raise AssertionError("did not finish")


def test_pool_grow_is_all_or_nothing():
    pool, blocks = BlockPool(2, 4), []
    assert pool.grow(blocks, 5) and len(blocks) == 2
    other = []
    assert not pool.grow(other, 1) and other == []
    pool.release(blocks)
    assert pool.free_blocks == 2


def test_continuous_lets_a_new_request_join():
    batcher, _ = make()
    batcher.add(Sequence([1], 5))
    batcher.step(0)
    batcher.add(Sequence([1], 5))
    batcher.step(0)  # the newcomer gets its first token, the other decodes
    batcher.step(0)
    assert batcher.runner.batches == [1, 2]


@pytest.mark.parametrize("policy", ["static", "dynamic"])
def test_closed_batches_make_newcomers_wait(policy):
    batcher, _ = make(policy, max_batch=2, window_s=1.0)
    first, second, late = Sequence([1], 4), Sequence([1], 4), Sequence([1], 4)
    batcher.add(first)
    batcher.add(second)
    batcher.step(0)
    batcher.add(late)
    batcher.step(0)
    assert late.generated == [] and batcher.running == [first, second]


def test_waiting_window():
    batcher, _ = make("dynamic", max_batch=4, window_s=1.0)
    batcher.add(Sequence([1], 2, arrived=10.0))
    assert batcher.step(10.5) == [] and batcher.delay(10.5) == 0.5
    assert batcher.step(11.0)


def test_preemption_when_memory_runs_out_still_finishes_everything():
    batcher, pool = make(blocks=6)  # 24 slots; the three requests need up to 36
    sequences = [Sequence([1, 2], 10) for _ in range(3)]
    for s in sequences:
        batcher.add(s)
    done = drain(batcher)
    assert batcher.preemptions > 0
    assert sorted(map(id, done)) == sorted(map(id, sequences))
    assert all(s.generated == [7] * 10 for s in sequences)
    assert pool.free_blocks == pool.num_blocks


def test_remove_frees_memory():
    batcher, pool = make()
    s = Sequence([1] * 9, 5)
    batcher.add(s)
    batcher.step(0)
    batcher.remove(s)
    assert pool.free_blocks == pool.num_blocks and not batcher.running


def test_request_larger_than_cache():
    batcher, _ = make(blocks=2)
    assert batcher.fits(4, 4) and not batcher.fits(5, 4)
