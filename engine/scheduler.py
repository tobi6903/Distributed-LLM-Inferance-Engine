"""Decides which requests run together at each step.

Policies:
  static      wait for a full batch, run it to the end
  dynamic     wait for a full batch or a short window, run it to the end
  continuous  requests join and leave between any two steps
"""
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import torch

from .blocks import BlockPool
from .sampling import SamplingParams, sample

POLICIES = ("static", "dynamic", "continuous")
STOP_IDS = frozenset({151645, 151643})


@dataclass(eq=False)
class Sequence:
    prompt_ids: list[int]
    max_tokens: int
    params: SamplingParams = SamplingParams()
    seed: int | None = None
    ignore_eos: bool = False
    arrived: float = 0.0
    owner: Any = None
    generated: list[int] = field(default_factory=list)
    blocks: list[int] = field(default_factory=list)
    length: int = 0  # tokens held in the KV cache

    def __post_init__(self):
        self.rng = torch.Generator().manual_seed(self.seed) if self.seed is not None else None

    @property
    def tokens(self) -> list[int]:
        return self.prompt_ids + self.generated


@dataclass(frozen=True)
class Output:
    sequence: Sequence
    token: int | None = None
    finished: str | None = None  # "stop" or "length"
    error: Exception | None = None


class Batcher:
    def __init__(self, runner, pool: BlockPool, policy: str = "continuous",
                 max_batch: int = 8, window_s: float | None = None, prefix_cache: bool = False):
        if policy not in POLICIES:
            raise ValueError(f"unknown policy {policy!r}")
        self.runner, self.pool, self.policy, self.max_batch = runner, pool, policy, max_batch
        # Static batching waits for a full batch; the long limit only stops a last
        # partial batch from waiting for ever.
        self.window_s = window_s if window_s is not None else {"static": 10.0, "dynamic": 0.05}.get(policy, 0.0)
        self.waiting: deque[Sequence] = deque()
        self.running: list[Sequence] = []
        self.preemptions = 0
        self.prefix_cache = prefix_cache
        self.prompt_tokens = 0  # tokens of admitted requests
        self.reused_tokens = 0  # of those, how many came from the prefix cache

    def fits(self, prompt_tokens: int, max_tokens: int) -> bool:
        """Could this request finish if it had the whole cache to itself?"""
        return self.pool.blocks_for(prompt_tokens + max_tokens) <= self.pool.num_blocks

    def add(self, sequence: Sequence) -> None:
        self.waiting.append(sequence)

    def remove(self, sequence: Sequence) -> None:
        for group in (self.waiting, self.running):
            if sequence in group:
                group.remove(sequence)
                self._release(sequence)

    def delay(self, now: float) -> float | None:
        """Seconds until there is work: 0 means step now, None means wait for a request."""
        if self.running:
            return 0.0
        if not self.waiting:
            return None
        if self.policy == "continuous" or len(self.waiting) >= self.max_batch:
            return 0.0
        return max(0.0, self.waiting[0].arrived + self.window_s - now)

    def step(self, now: float) -> list[Output]:
        outputs: list[Output] = []
        fresh = self._admit(now, outputs)
        older = [s for s in self.running if s not in fresh]
        if older:
            self._decode(older, outputs)
        return outputs

    def _admit(self, now: float, outputs: list[Output]) -> list[Sequence]:
        if self.policy != "continuous" and (self.running or self.delay(now) != 0.0):
            return []
        admitted = []
        while self.waiting and len(self.running) < self.max_batch and len(admitted) < self._admit_limit():
            s = self.waiting[0]
            # Keep one spare block per running request so they can keep growing.
            spare = len(self.running)
            if self.prefix_cache:
                s.blocks[:] = self.pool.match(s.tokens)
            reused = len(s.blocks)
            if self.pool.blocks_for(len(s.tokens)) - reused + spare > self.pool.free_blocks:
                self.pool.release(s.blocks)
                break  # strictly first come, first served: nobody jumps the queue
            self.waiting.popleft()
            self.pool.grow(s.blocks, len(s.tokens))
            s.length = reused * self.pool.block_size
            self.prompt_tokens += len(s.tokens)
            self.reused_tokens += s.length
            self.running.append(s)
            admitted.append(s)
        for s in list(admitted):
            try:
                logits = self.runner.prefill(s)
                if self.prefix_cache:  # requests admitted after this one can reuse it
                    self.pool.publish(s.tokens[:s.length], s.blocks)
                self._emit(s, logits, outputs)
            except Exception as error:  # fail this request only
                s.length = 0  # its blocks may be half written: do not cache them
                self.remove(s)
                outputs.append(Output(s, error=error))
        return admitted

    def _admit_limit(self) -> int:
        # With a prefix cache, admit one request per step when continuous, so the
        # next one can reuse what this one is about to compute.
        return 1 if self.prefix_cache and self.policy == "continuous" else self.max_batch

    def _decode(self, sequences: list[Sequence], outputs: list[Output]) -> None:
        ready = []
        for s in sequences:
            if s not in self.running:  # preempted earlier in this loop
                continue
            while not self.pool.grow(s.blocks, s.length + 1):
                self._preempt()
                if s not in self.running:
                    break
            else:
                ready.append(s)
        ready = [s for s in ready if s in self.running]
        if not ready:
            return
        try:
            for s, logits in zip(ready, self.runner.decode(ready)):
                self._emit(s, logits, outputs)
        except Exception as error:
            for s in ready:
                s.length = 0
                self.remove(s)
                outputs.append(Output(s, error=error))

    def _preempt(self) -> None:
        """Take back the newest request's blocks. It restarts later from its tokens so far."""
        victim = self.running.pop()
        self._release(victim)
        self.waiting.appendleft(victim)
        self.preemptions += 1

    def _release(self, s: Sequence) -> None:
        if self.prefix_cache:
            self.pool.publish(s.tokens[:s.length], s.blocks)
        self.pool.release(s.blocks)
        s.length = 0

    def _emit(self, s: Sequence, logits: torch.Tensor, outputs: list[Output]) -> None:
        token = sample(logits, s.params, s.rng)
        if token in STOP_IDS and not s.ignore_eos:
            self.remove(s)
            outputs.append(Output(s, finished="stop"))
            return
        s.generated.append(token)
        finished = "length" if len(s.generated) >= s.max_tokens else None
        if finished:
            self.remove(s)
        outputs.append(Output(s, token=token, finished=finished))
