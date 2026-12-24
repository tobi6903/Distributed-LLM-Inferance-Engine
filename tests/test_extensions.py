"""Speculative decoding, quantization and pipeline parallelism."""
import pytest
import torch
from torch import nn

from engine.config import DEFAULT_MODEL_DIR
from engine.generator import Engine
from engine.pipeline import Pipeline, split
from engine.quantize import QuantLinear, quantize, weight_bytes
from engine.speculative import find_draft, generate_speculative

needs_model = pytest.mark.skipif(not (DEFAULT_MODEL_DIR / "model.safetensors").exists(),
                                 reason="model not downloaded")
REPEAT = "Repeat this sentence exactly: the quick brown fox jumps over the lazy dog near the quiet river bank."


def test_draft_is_what_followed_last_time():
    assert find_draft([1, 2, 3, 4, 9, 1, 2, 3], length=2) == [4, 9]
    assert find_draft([1, 2, 3], length=4) == []


def test_layers_are_split_evenly_without_gaps():
    assert split(24, 3) == [(0, 8), (8, 16), (16, 24)]
    assert split(24, 5)[0][0] == 0 and split(24, 5)[-1][1] == 24


@pytest.mark.parametrize("bits,limit", [(8, 0.01), (4, 0.15)])
def test_quantized_layer_is_close_to_the_original(bits, limit):
    torch.manual_seed(0)
    linear = nn.Linear(128, 32)
    x = torch.randn(5, 128)
    small = QuantLinear(linear, bits)
    assert (small(x) - linear(x)).norm() / linear(x).norm() < limit
    assert small.packed.numel() == 32 * 128 * bits // 8


@pytest.fixture(scope="module")
def engine():
    return Engine(device="cpu")


@needs_model
def test_speculative_output_equals_ordinary_output(engine):
    ids = engine.encode_chat(REPEAT)
    stats = {}
    fast = list(generate_speculative(engine, ids, 30, stats=stats))
    assert fast == list(engine.generate_ids(ids, max_new_tokens=30))
    assert stats["accepted"] > 0 and stats["steps"] < len(fast)


@needs_model
@pytest.mark.parametrize("stages", [2, 3])
def test_split_model_gives_the_same_reply(engine, stages):
    ids = engine.encode_chat("Name three fruits.")
    with Pipeline(stages=stages) as pipeline:
        sizes = pipeline.reset(1)
        assert pipeline.generate_ids(ids, 12, engine.stop_ids) == list(engine.generate_ids(ids, max_new_tokens=12))
    assert max(sizes) < weight_bytes(engine.model)


@needs_model
def test_8_bit_model_still_answers(engine):
    model = Engine(device="cpu")
    before = weight_bytes(model.model)
    quantize(model.model.model.layers, 8)
    assert weight_bytes(model.model) < 0.7 * before
    ids = model.encode_chat("What is the capital of France?")
    assert "Paris" in model.decode(list(model.generate_ids(ids, max_new_tokens=16)))


@pytest.mark.skipif(not torch.backends.mps.is_available(), reason="no Apple GPU")
@pytest.mark.parametrize("bits", [8, 4])
def test_weights_unpack_the_same_on_the_apple_gpu(bits):
    torch.manual_seed(0)
    small = QuantLinear(nn.Linear(128, 64).half(), bits)
    on_cpu = small.weight()
    assert torch.allclose(small.to("mps").weight().cpu(), on_cpu)
