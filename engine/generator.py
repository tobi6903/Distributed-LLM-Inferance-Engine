"""Single-request text generation."""
from collections.abc import Iterator
from pathlib import Path

import torch
from transformers import AutoTokenizer

from .config import DEFAULT_MODEL_DIR
from .kv_cache import KVCache
from .model import load_model
from .runner import ModelRunner
from .sampling import SamplingParams, sample


def gpu_devices() -> list[str]:
    """The kinds of GPU this machine has: NVIDIA ("cuda"), Apple ("mps"), both or neither."""
    found = {"cuda": torch.cuda.is_available(), "mps": torch.backends.mps.is_available()}
    return [name for name, present in found.items() if present]


def default_device() -> str:
    return (gpu_devices() + ["cpu"])[0]


class Engine:
    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR, device: str | None = None):
        self.device = torch.device(device or default_device())
        self.dtype = torch.float32 if self.device.type == "cpu" else torch.float16
        self.tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
        self.model = load_model(model_dir, self.device, self.dtype)
        self.stop_ids = {151645, 151643}

    def encode_messages(self, messages: list[dict]) -> list[int]:
        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return self.tokenizer.encode(text, add_special_tokens=False)

    def encode_chat(self, prompt: str) -> list[int]:
        return self.encode_messages([{"role": "user", "content": prompt}])

    def runner(self, pool):
        return ModelRunner(self.model, pool, self.device, self.dtype)

    def decode(self, ids: list[int]) -> str:
        return self.tokenizer.decode(ids)

    @torch.inference_mode()
    def generate_ids(self, prompt_ids: list[int], max_new_tokens: int = 128,
                     params: SamplingParams = SamplingParams(),
                     seed: int | None = None, ignore_eos: bool = False) -> Iterator[int]:
        """Yield token ids one at a time, so callers can stream them."""
        if not prompt_ids or max_new_tokens <= 0:
            return
        cache = KVCache(self.model.config, 1, len(prompt_ids) + max_new_tokens, self.device, self.dtype)
        generator = torch.Generator().manual_seed(seed) if seed is not None else None
        tokens = torch.tensor([prompt_ids], device=self.device)
        for i in range(max_new_tokens):
            logits = self.model(tokens, cache, last_only=True)[0, -1]
            token = sample(logits, params, generator)
            if token in self.stop_ids and not ignore_eos:
                return
            yield token
            if i + 1 < max_new_tokens:
                tokens = torch.tensor([[token]], device=self.device)

    def generate(self, prompt: str, **kwargs) -> str:
        return self.tokenizer.decode(list(self.generate_ids(self.encode_chat(prompt), **kwargs)))
