"""Batched output must be the same as running each request alone."""
import pytest
import torch

from engine.blocks import BlockPool
from engine.config import DEFAULT_MODEL_DIR
from engine.generator import Engine
from engine.scheduler import Batcher, Sequence

pytestmark = pytest.mark.skipif(not (DEFAULT_MODEL_DIR / "model.safetensors").exists(),
                                reason="model not downloaded")

PROMPTS = ["What is the capital of France?", "Count to ten.", "Name three fruits and describe each one.", "Hi"]
DEVICES = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])


@pytest.fixture(scope="module", params=DEVICES)
def engine(request):
    return Engine(device=request.param)


def run(engine, blocks, policy, ignore_eos=False):
    alone = [list(engine.generate_ids(engine.encode_chat(p), max_new_tokens=24, ignore_eos=ignore_eos))
             for p in PROMPTS]
    pool = BlockPool(blocks, 16)
    batcher = Batcher(engine.runner(pool), pool, policy, max_batch=4, window_s=0.0)
    sequences = [Sequence(engine.encode_chat(p), 24, ignore_eos=ignore_eos) for p in PROMPTS]
    # Join at different times so the batch holds requests of different lengths.
    batcher.add(sequences[0])
    batcher.step(0)
    batcher.step(0)
    for s in sequences[1:]:
        batcher.add(s)
        batcher.step(0)
    for _ in range(500):
        if not batcher.running and not batcher.waiting:
            break
        batcher.step(0)
    assert [s.generated for s in sequences] == alone
    assert pool.free_blocks == pool.num_blocks
    return batcher


@pytest.mark.parametrize("policy", ["continuous", "dynamic"])
def test_batched_matches_single(engine, policy):
    run(engine, 64, policy)


def test_batched_matches_single_after_preemption(engine):
    assert run(engine, 7, "continuous", ignore_eos=True).preemptions > 0


def test_resuming_from_delivered_tokens_gives_the_same_reply(engine):
    """What the gateway relies on after a worker fails."""
    ids = engine.encode_chat("Name three fruits and describe each one.")
    full = list(engine.generate_ids(ids, max_new_tokens=24, ignore_eos=True))
    assert list(engine.generate_ids(ids + full[:10], max_new_tokens=14, ignore_eos=True)) == full[10:]
