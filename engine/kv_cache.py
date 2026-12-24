"""Preallocated key-value cache.

Attention needs the keys and values of every earlier token. Keeping them means each
new token costs one forward step instead of reprocessing the whole sequence.
"""
import torch

from .config import ModelConfig


def causal_mask(new: int, total: int, device: torch.device):
    """Each new token sees all cached tokens and earlier new ones, never later ones."""
    if new == 1:
        return None
    return torch.ones(new, total, dtype=torch.bool, device=device).tril(total - new)


class KVCache:
    def __init__(self, config: ModelConfig, batch_size: int, max_tokens: int,
                 device: torch.device, dtype: torch.dtype):
        shape = (batch_size, config.num_key_value_heads, max_tokens, config.head_dim)
        self.keys = [torch.zeros(shape, device=device, dtype=dtype) for _ in range(config.num_hidden_layers)]
        self.values = [torch.zeros(shape, device=device, dtype=dtype) for _ in range(config.num_hidden_layers)]
        self.max_tokens = max_tokens
        self.length = 0  # tokens stored so far

    def write(self, layer: int, keys: torch.Tensor, values: torch.Tensor):
        """Store new entries and return everything cached up to and including them.

        Call advance() once after all layers have written.
        """
        end = self.length + keys.shape[2]
        if end > self.max_tokens:
            raise ValueError(f"KV cache full: need {end} tokens, capacity {self.max_tokens}")
        self.keys[layer][:, :, self.length:end] = keys
        self.values[layer][:, :, self.length:end] = values
        return self.keys[layer][:, :, :end], self.values[layer][:, :, :end]

    def positions(self, new: int) -> torch.Tensor:
        return torch.arange(self.length, self.length + new, device=self.keys[0].device)

    def mask(self, new: int, total: int):
        return causal_mask(new, total, self.keys[0].device)

    def advance(self, n: int) -> None:
        self.length += n

    def memory_bytes(self) -> int:
        return sum(t.numel() * t.element_size() for t in self.keys + self.values)
