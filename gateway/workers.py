"""What the gateway knows about each worker, and how it chooses one."""
import asyncio
from dataclasses import dataclass, field
from itertools import count


@dataclass(eq=False)
class Flight:
    """One request currently sent to a worker."""
    tokens_left: int  # estimated prompt tokens plus output still to come


@dataclass(eq=False)
class Worker:
    url: str
    alive: bool = True
    failures: int = 0
    stats: dict = field(default_factory=dict)     # last /health reply
    flights: set = field(default_factory=set)
    seconds_per_token: float = 0.04               # recent, smoothed
    down: asyncio.Event = field(default_factory=asyncio.Event)  # set while dead

    def mark_down(self) -> None:
        self.alive = False
        self.stats = {}  # its last report no longer means anything
        self.down.set()

    def mark_up(self) -> None:
        self.failures = 0
        if not self.alive:
            self.alive = True
            self.stats = {}
            self.down = asyncio.Event()

    def observe(self, gap_s: float) -> None:
        self.seconds_per_token = 0.9 * self.seconds_per_token + 0.1 * gap_s

    def memory_used(self) -> float:
        total = self.stats.get("cache_blocks")
        return self.stats.get("cache_blocks_used", 0) / total if total else 0.0


class RoundRobin:
    def __init__(self):
        self._turn = count()

    def choose(self, workers: list[Worker]) -> Worker:
        return workers[next(self._turn) % len(workers)]


class LeastConnections(RoundRobin):
    """Fewest requests in flight from this gateway."""

    def key(self, worker: Worker):
        return len(worker.flights)

    def choose(self, workers: list[Worker]) -> Worker:
        best = min(map(self.key, workers))
        return super().choose([w for w in workers if self.key(w) == best])  # take turns on ties


class LeastQueue(LeastConnections):
    """Shortest queue as the worker last reported it; it can be a moment out of date."""

    def key(self, worker: Worker):
        return (worker.stats.get("queued", 0), len(worker.flights))


class LoadAware(LeastConnections):
    """Least estimated time to clear outstanding work, penalising a nearly full cache."""

    def key(self, worker: Worker):
        work = sum(f.tokens_left for f in worker.flights) * worker.seconds_per_token
        used = worker.memory_used()
        return (used > 0.9, work)


POLICIES = {"round-robin": RoundRobin, "least-connections": LeastConnections,
            "least-queue": LeastQueue, "load-aware": LoadAware}
