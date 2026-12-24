"""Connects HTTP requests to the batching scheduler.

All model work happens on a single thread so the event loop stays free to accept
requests and send tokens. The scheduler is only touched between steps.
"""
import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from engine.blocks import BlockPool
from engine.sampling import SamplingParams
from engine.scheduler import Batcher, Sequence

log = logging.getLogger(__name__)


class QueueFull(Exception):
    pass


class RequestTimeout(Exception):
    pass


class GenerationFailed(Exception):
    pass


@dataclass
class Job:
    prompt_ids: list[int]
    max_tokens: int
    params: SamplingParams
    seed: int | None = None
    ignore_eos: bool = False
    events: asyncio.Queue = field(default_factory=asyncio.Queue)
    cancelled: bool = False
    arrived: float = field(default_factory=time.monotonic)
    sequence: Sequence | None = None


@dataclass(frozen=True)
class Token:
    id: int


@dataclass(frozen=True)
class Done:
    reason: str  # "stop" or "length"


class InferenceService:
    def __init__(self, engine, max_queue: int = 64, timeout_s: float = 120.0,
                 policy: str = "continuous", max_batch: int = 8, window_s: float | None = None,
                 cache_tokens: int = 16384, block_size: int = 16, prefix_cache: bool = False):
        self.engine = engine
        self.max_queue = max_queue
        self.timeout_s = timeout_s
        pool = BlockPool(cache_tokens // block_size, block_size)
        self.batcher = Batcher(engine.runner(pool), pool, policy, max_batch, window_s, prefix_cache)
        self._inbox: deque[Job] = deque()      # accepted, not yet given to the scheduler
        self._cancelled: list[Job] = []        # to be removed from the scheduler
        self._wake = asyncio.Event()
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="model")
        self._worker: asyncio.Task | None = None

    @property
    def queue_length(self) -> int:
        return len(self._inbox) + len(self.batcher.waiting)

    def stats(self) -> dict:
        pool = self.batcher.pool
        return {"queued": self.queue_length, "running": len(self.batcher.running),
                "policy": self.batcher.policy, "preemptions": self.batcher.preemptions,
                "cache_blocks_used": pool.num_blocks - pool.free_blocks, "cache_blocks": pool.num_blocks,
                "prompt_tokens": self.batcher.prompt_tokens, "reused_tokens": self.batcher.reused_tokens}

    def start(self) -> None:
        self._worker = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._worker:
            self._worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._worker
        self._thread.shutdown(wait=True)

    def submit(self, job: Job) -> None:
        if self.queue_length >= self.max_queue:
            raise QueueFull
        job.sequence = Sequence(job.prompt_ids, job.max_tokens, job.params, job.seed,
                                job.ignore_eos, job.arrived, owner=job)
        self._inbox.append(job)
        self._wake.set()

    def cancel(self, job: Job) -> None:
        """Free a queued request at once; stop a running one after the current step."""
        if job.cancelled:
            return
        job.cancelled = True
        if job in self._inbox:
            self._inbox.remove(job)
        else:
            self._cancelled.append(job)
        self._wake.set()

    async def stream(self, job: Job) -> AsyncIterator[Token | Done]:
        """Events for a submitted job. Leaving this loop early cancels the job."""
        deadline = job.arrived + self.timeout_s
        try:
            while True:
                try:
                    event = await asyncio.wait_for(job.events.get(), max(0.0, deadline - time.monotonic()))
                except asyncio.TimeoutError:  # not the built-in TimeoutError before Python 3.11
                    raise RequestTimeout from None
                if isinstance(event, Exception):
                    raise GenerationFailed from event
                yield event
                if isinstance(event, Done):
                    return
        finally:
            self.cancel(job)

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            self._wake.clear()
            while self._inbox:
                self.batcher.add(self._inbox.popleft().sequence)
            while self._cancelled:
                self.batcher.remove(self._cancelled.pop().sequence)
            delay = self.batcher.delay(time.monotonic())
            if delay != 0.0:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._wake.wait(), delay)
                continue
            try:
                outputs = await loop.run_in_executor(self._thread, self.batcher.step, time.monotonic())
            except Exception as error:  # a scheduler bug: fail what it held, keep serving
                log.exception("scheduler step failed")
                for sequence in [*self.batcher.running, *self.batcher.waiting]:
                    self.batcher.remove(sequence)
                    sequence.owner.events.put_nowait(error)
                continue
            for out in outputs:
                events = out.sequence.owner.events
                if out.error:
                    log.error("generation failed", exc_info=out.error)
                    events.put_nowait(out.error)
                    continue
                if out.token is not None:
                    events.put_nowait(Token(out.token))
                if out.finished:
                    events.put_nowait(Done(out.finished))
