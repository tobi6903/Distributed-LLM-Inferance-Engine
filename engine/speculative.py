"""Speculative decoding with drafts copied from text already seen ("prompt lookup").

Guess the next few tokens, then check all of them in one forward pass. Correct
guesses are kept, so several tokens can come out of a single step. The guesses
come from the last place the same few tokens appeared, so no second model is
needed. It helps when the reply repeats the prompt (rewriting, code edits).
Greedy decoding only. In exact arithmetic the output equals ordinary generation; with 16-bit
weights on a GPU, rounding can flip a near-tie between two tokens and the replies then differ.
"""
from collections.abc import Iterator

import torch

from .kv_cache import KVCache


def find_draft(tokens: list[int], length: int = 8, match: int = 3) -> list[int]:
    """What followed the most recent earlier occurrence of the last few tokens."""
    for n in range(match, 0, -1):
        tail = tokens[-n:]
        for start in range(len(tokens) - n - 1, -1, -1):
            if tokens[start:start + n] == tail:
                return tokens[start + n:start + n + length]
    return []


@torch.inference_mode()
def generate_speculative(engine, prompt_ids: list[int], max_new_tokens: int, draft_length: int = 8,
                         ignore_eos: bool = False, stats: dict | None = None) -> Iterator[int]:
    cache = KVCache(engine.model.config, 1, len(prompt_ids) + max_new_tokens + draft_length,
                    engine.device, engine.dtype)
    history, pending, produced = list(prompt_ids), list(prompt_ids), 0
    stats = {} if stats is None else stats
    stats.update(steps=0, drafted=0, accepted=0)
    while produced < max_new_tokens:
        draft = find_draft(history, draft_length) if produced else []
        start = cache.length
        logits = engine.model(torch.tensor([pending + draft], device=engine.device), cache)[0]
        # guesses[i] is the model's token after the pending ones plus i draft tokens.
        guesses = logits[len(pending) - 1:].argmax(-1).tolist()
        correct = 0
        while correct < len(draft) and draft[correct] == guesses[correct]:
            correct += 1
        stats["steps"] += 1
        stats["drafted"] += len(draft)
        stats["accepted"] += correct
        # Keep the cache up to the last correct guess; anything after it was wrong.
        cache.length = start + len(pending) + correct
        for token in guesses[:correct + 1]:
            if (token in engine.stop_ids and not ignore_eos) or produced >= max_new_tokens:
                return
            history.append(token)
            produced += 1
            yield token
        pending = history[-1:]
