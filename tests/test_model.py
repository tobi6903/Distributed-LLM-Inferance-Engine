"""Our model must agree with the Hugging Face implementation."""
import pytest
import torch
from transformers import AutoModelForCausalLM

from engine.config import DEFAULT_MODEL_DIR
from engine.generator import Engine
from engine.kv_cache import KVCache

pytestmark = pytest.mark.skipif(not (DEFAULT_MODEL_DIR / "model.safetensors").exists(),
                                reason="model not downloaded")


@pytest.fixture(scope="module")
def engine():
    return Engine(device="cpu")


@pytest.fixture(scope="module")
def reference():
    return AutoModelForCausalLM.from_pretrained(
        DEFAULT_MODEL_DIR, dtype=torch.float32, local_files_only=True).eval()


def new_cache(engine, size):
    return KVCache(engine.model.config, 1, size, engine.device, engine.dtype)


@torch.inference_mode()
def test_logits_match_reference(engine, reference):
    ids = torch.tensor([engine.encode_chat("Explain what a KV cache is.")])
    ours = engine.model(ids, new_cache(engine, ids.shape[1]))
    assert torch.allclose(ours, reference(ids).logits, atol=1e-2)


@torch.inference_mode()
def test_cached_steps_match_full_pass(engine):
    ids = torch.tensor([engine.encode_chat("Count to five.")])
    size = ids.shape[1]
    full = engine.model(ids, new_cache(engine, size))
    cache = new_cache(engine, size)
    # A multi-token prefix, then a multi-token chunk, then single tokens.
    chunks = [ids[:, :5], ids[:, 5:9]] + [ids[:, i:i + 1] for i in range(9, size)]
    stepped = torch.cat([engine.model(chunk, cache) for chunk in chunks], dim=1)
    assert torch.allclose(full, stepped, atol=1e-2)


def test_greedy_generation_matches_reference(engine, reference):
    ids = engine.encode_chat("What is the capital of France?")
    ours = list(engine.generate_ids(ids, max_new_tokens=20))
    theirs = reference.generate(
        torch.tensor([ids]), attention_mask=torch.ones(1, len(ids), dtype=torch.long),
        max_new_tokens=20, do_sample=False, repetition_penalty=1.0,
        temperature=None, top_p=None, top_k=None, pad_token_id=151643)[0, len(ids):].tolist()
    assert ours == [t for t in theirs if t not in engine.stop_ids]


@pytest.mark.skipif(not torch.backends.mps.is_available(), reason="no Apple GPU")
def test_apple_gpu_matches_cpu(engine):
    gpu = Engine(device="mps")
    for prompt in ["What is the capital of France?", "Count to five.", "What is 12 plus 30?"]:
        ids = engine.encode_chat(prompt)
        assert list(gpu.generate_ids(ids, max_new_tokens=24)) == list(engine.generate_ids(ids, max_new_tokens=24))
