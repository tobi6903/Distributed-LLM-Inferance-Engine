"""Qwen2 decoder, written from scratch. Module names match the checkpoint's weight names."""
from pathlib import Path

import torch
import torch.nn.functional as F
from safetensors.torch import load_file
from torch import nn

from .config import ModelConfig
from .kv_cache import KVCache, causal_mask


def project(layer, x):
    """Apply a matrix to the last axis, passing it to the GPU as a 2-D input.

    On Apple's GPU a (batch, 1, size) input cost about as much as one matrix
    multiply per row; one 2-D multiply is several times faster.
    """
    return layer(x.flatten(0, -2)).view(*x.shape[:-1], -1)


class RMSNorm(nn.Module):
    def __init__(self, size: int, eps: float):
        super().__init__()
        self.weight = nn.Parameter(torch.empty(size))
        self.eps = eps

    def forward(self, x):
        # Normalise in float32: float16 squares overflow.
        h = x.float()
        h = h * torch.rsqrt(h.pow(2).mean(-1, keepdim=True) + self.eps)
        return self.weight * h.to(x.dtype)


def rotary_angles(config: ModelConfig, positions: torch.Tensor):
    """Cosines and sines for rotary position embeddings, shape positions.shape + (head_dim,)."""
    step = torch.arange(0, config.head_dim, 2, device=positions.device).float()
    inv_freq = 1.0 / (config.rope_theta ** (step / config.head_dim))
    angles = positions.float()[..., None] * inv_freq
    angles = torch.cat([angles, angles], dim=-1)
    return angles.cos(), angles.sin()


def rotate(x, cos, sin):
    half = x.shape[-1] // 2
    rotated = torch.cat([-x[..., half:], x[..., :half]], dim=-1)
    return x * cos + rotated * sin


class Attention(nn.Module):
    def __init__(self, config: ModelConfig):
        super().__init__()
        self.heads = config.num_attention_heads
        self.kv_heads = config.num_key_value_heads
        self.head_dim = config.head_dim
        self.q_proj = nn.Linear(config.hidden_size, self.heads * self.head_dim)
        self.k_proj = nn.Linear(config.hidden_size, self.kv_heads * self.head_dim)
        self.v_proj = nn.Linear(config.hidden_size, self.kv_heads * self.head_dim)
        self.o_proj = nn.Linear(self.heads * self.head_dim, config.hidden_size, bias=False)

    def forward(self, x, cos, sin, cache: KVCache, layer: int):
        batch, seq, _ = x.shape
        q = project(self.q_proj, x).view(batch, seq, self.heads, self.head_dim).transpose(1, 2)
        k = project(self.k_proj, x).view(batch, seq, self.kv_heads, self.head_dim).transpose(1, 2)
        v = project(self.v_proj, x).view(batch, seq, self.kv_heads, self.head_dim).transpose(1, 2)
        q = rotate(q, cos, sin)
        k = rotate(k, cos, sin)

        k, v = cache.write(layer, k, v)
        # A slice of a larger cache has gaps in memory, which is slow on Apple's GPU.
        k, v = k.contiguous(), v.contiguous()
        # Grouped-query attention: several query heads share one key/value head.
        # Line those queries up along the query axis instead of copying the keys.
        repeat = self.heads // self.kv_heads
        mask = cache.mask(seq, k.shape[2])
        if mask is not None and mask.dim() == 2:  # one row per query, so repeat per head
            mask = mask.repeat(repeat, 1)
        q = q.reshape(batch, self.kv_heads, repeat * seq, self.head_dim)
        out = F.scaled_dot_product_attention(q, k, v, attn_mask=mask)
        out = out.reshape(batch, self.heads, seq, self.head_dim)
        return project(self.o_proj, out.transpose(1, 2).reshape(batch, seq, -1))


class MLP(nn.Module):
    def __init__(self, config: ModelConfig):
        super().__init__()
        self.gate_proj = nn.Linear(config.hidden_size, config.intermediate_size, bias=False)
        self.up_proj = nn.Linear(config.hidden_size, config.intermediate_size, bias=False)
        self.down_proj = nn.Linear(config.intermediate_size, config.hidden_size, bias=False)

    def forward(self, x):
        return project(self.down_proj, F.silu(project(self.gate_proj, x)) * project(self.up_proj, x))


class Layer(nn.Module):
    def __init__(self, config: ModelConfig):
        super().__init__()
        self.input_layernorm = RMSNorm(config.hidden_size, config.rms_norm_eps)
        self.self_attn = Attention(config)
        self.post_attention_layernorm = RMSNorm(config.hidden_size, config.rms_norm_eps)
        self.mlp = MLP(config)

    def forward(self, x, cos, sin, cache, layer):
        x = x + self.self_attn(self.input_layernorm(x), cos, sin, cache, layer)
        return x + self.mlp(self.post_attention_layernorm(x))


class Decoder(nn.Module):
    def __init__(self, config: ModelConfig):
        super().__init__()
        self.embed_tokens = nn.Embedding(config.vocab_size, config.hidden_size)
        self.layers = nn.ModuleList(Layer(config) for _ in range(config.num_hidden_layers))
        self.norm = RMSNorm(config.hidden_size, config.rms_norm_eps)


class Qwen2(nn.Module):
    def __init__(self, config: ModelConfig):
        super().__init__()
        self.config = config
        self.model = Decoder(config)

    def forward(self, tokens: torch.Tensor, cache: KVCache, last_only: bool = False):
        """tokens: (batch, seq) of new token ids. Returns logits (batch, seq or 1, vocab)."""
        seq = tokens.shape[1]
        positions = cache.positions(seq)
        cos, sin = rotary_angles(self.config, positions)
        if positions.dim() == 2:  # one row per request: add the attention-head axis
            cos, sin = cos[:, None], sin[:, None]
        x = self.model.embed_tokens(tokens)
        cos, sin = cos.to(x.dtype), sin.to(x.dtype)
        for i, layer in enumerate(self.model.layers):
            x = layer(x, cos, sin, cache, i)
        cache.advance(seq)
        if last_only:
            x = x[:, -1:]
        # The output projection reuses the embedding weights.
        x = self.model.norm(x)
        logits = F.linear(x.flatten(0, 1), self.model.embed_tokens.weight)
        return logits.view(*x.shape[:2], -1)


def load_model(model_dir: Path, device: torch.device, dtype: torch.dtype) -> Qwen2:
    config = ModelConfig.load(model_dir)
    with torch.device("meta"):  # build the structure without allocating weights
        model = Qwen2(config)
    weights = load_file(Path(model_dir) / "model.safetensors")
    weights = {name: tensor.to(dtype) for name, tensor in weights.items()}
    model.load_state_dict(weights, strict=True, assign=True)
    return model.to(device).eval()
