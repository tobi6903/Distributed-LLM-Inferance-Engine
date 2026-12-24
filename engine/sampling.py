"""Choosing the next token from the model's scores."""
from dataclasses import dataclass

import torch


@dataclass(frozen=True)
class SamplingParams:
    temperature: float = 0.0  # 0 means greedy
    top_k: int = 0            # 0 disables
    top_p: float = 1.0        # 1 disables


def filter_logits(logits: torch.Tensor, params: SamplingParams) -> torch.Tensor:
    """Turn a 1-D tensor of logits into the probabilities to sample from."""
    logits = logits.float() / params.temperature
    if params.top_k > 0:
        kth = torch.topk(logits, min(params.top_k, logits.numel())).values[-1]
        logits = logits.masked_fill(logits < kth, float("-inf"))
    probs = torch.softmax(logits, dim=-1)
    if params.top_p < 1.0:
        ordered, index = torch.sort(probs, descending=True)
        # Keep the smallest set of top tokens whose probability reaches top_p.
        drop = ordered.cumsum(-1) - ordered >= params.top_p
        probs = probs.scatter(0, index, ordered.masked_fill(drop, 0.0))
        probs = probs / probs.sum()
    return probs


def sample(logits: torch.Tensor, params: SamplingParams, generator: torch.Generator | None = None) -> int:
    if params.temperature <= 0:
        return int(logits.argmax())
    probs = filter_logits(logits, params).cpu()
    return int(torch.multinomial(probs, 1, generator=generator))
