"""API and queue behaviour, using a fake engine so results are exact and fast."""
import asyncio
import json
import threading
import time

import pytest
import torch
from fastapi.testclient import TestClient

from engine.sampling import SamplingParams
from server.app import TextStream, create_app
from server.service import Done, InferenceService, Job, QueueFull, RequestTimeout


class FakeEngine:
    """Each token is one letter. `gate` lets a test hold generation still."""

    def __init__(self, delay=0.0):
        self.delay, self.started, self.produced = delay, [], 0
        self.gate = threading.Event()
        self.gate.set()

    def encode_messages(self, messages):
        return [1] * sum(len(m["content"].split()) for m in messages)

    def decode(self, ids):
        return "".join(chr(i) for i in ids)

    def runner(self, pool):
        return FakeRunner(self)


class FakeRunner:
    def __init__(self, engine):
        self.engine = engine

    def prefill(self, sequence):
        self.engine.started.append(len(sequence.prompt_ids))
        if len(sequence.prompt_ids) == 13:
            raise RuntimeError("boom")
        sequence.length = len(sequence.tokens)
        return self._next(sequence)

    def decode(self, sequences):
        for s in sequences:
            s.length += 1
        return [self._next(s) for s in sequences]

    def _next(self, sequence):
        self.engine.gate.wait(5)
        time.sleep(self.engine.delay)
        self.engine.produced += 1
        logits = torch.zeros(128)
        last = sequence.tokens[-1] - ord("a")
        logits[ord("a") + ((last + 1) % 26 if 0 <= last < 26 else 0)] = 1
        return logits


def body(words=1, **extra):
    return {"messages": [{"role": "user", "content": "w " * words}], **extra}


def job(words=1, max_tokens=3):
    return Job([1] * words, max_tokens, SamplingParams())


async def collect(service, j):
    return [event async for event in service.stream(j)]


def with_service(test, **options):
    async def main():
        engine = FakeEngine(options.pop("delay", 0.0))
        service = InferenceService(engine, **options)
        service.start()
        try:
            await test(service, engine)
        finally:
            engine.gate.set()
            await service.stop()
    asyncio.run(main())


def test_requests_run_in_arrival_order():
    async def test(service, engine):
        jobs = [job(words=n) for n in (3, 1, 2)]
        for j in jobs:
            service.submit(j)
        await asyncio.gather(*(collect(service, j) for j in jobs))
        assert engine.started == [3, 1, 2]
    with_service(test)


def test_queue_limit_and_cancel_frees_the_slot():
    async def test(service, engine):
        first, second = job(), job()
        service.submit(first)  # the worker has not run yet, so it is still queued
        with pytest.raises(QueueFull):
            service.submit(second)
        service.cancel(first)
        service.submit(second)
        assert (await collect(service, second))[-1] == Done("length")
    with_service(test, max_queue=1)


def test_cancel_stops_a_running_request():
    async def test(service, engine):
        long = job(max_tokens=1000)
        service.submit(long)
        stream = service.stream(long)
        await anext(stream)
        await stream.aclose()  # what happens when a client disconnects
        short = job()
        service.submit(short)
        await collect(service, short)
        assert engine.produced < 100
    with_service(test, delay=0.005)


def test_timeout():
    async def test(service, engine):
        engine.gate.clear()
        j = job()
        service.submit(j)
        with pytest.raises(RequestTimeout):
            await collect(service, j)
        assert j.cancelled
    with_service(test, timeout_s=0.1)


def client(**options):
    return TestClient(create_app(FakeEngine(), **{"api_key": "", **options}))


def test_completion():
    with client() as c:
        data = c.post("/v1/chat/completions", json=body(words=2, max_tokens=3)).json()
    assert data["choices"][0]["message"]["content"] == "abc"
    assert data["choices"][0]["finish_reason"] == "length"
    assert data["usage"] == {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5}


def test_streaming_sends_one_chunk_per_token():
    with client() as c:
        response = c.post("/v1/chat/completions", json=body(max_tokens=3, stream=True))
    lines = [line[6:] for line in response.text.splitlines() if line.startswith("data: ")]
    assert lines[-1] == "[DONE]"
    chunks = [json.loads(line)["choices"][0] for line in lines[:-1]]
    assert [c["delta"].get("content") for c in chunks] == ["a", "b", "c", None]
    assert chunks[-1]["finish_reason"] == "length"


def test_api_key():
    with client(api_key="test-key") as c:
        assert c.post("/v1/chat/completions", json=body()).status_code == 401
        ok = c.post("/v1/chat/completions", json=body(), headers={"Authorization": "Bearer test-key"})
        assert ok.status_code == 200


@pytest.mark.parametrize("bad,status", [
    ({"messages": []}, 422),
    (body(max_tokens=0), 422),
    (body(temperature=9), 422),
    (body(unknown=1), 422),
    (body(model="other"), 404),
    (body(words=4096), 400),
])
def test_validation(bad, status):
    with client() as c:
        assert c.post("/v1/chat/completions", json=bad).status_code == status


def test_engine_error_does_not_stop_the_server():
    with client() as c:
        assert c.post("/v1/chat/completions", json=body(words=13)).status_code == 500
        assert c.post("/v1/chat/completions", json=body()).status_code == 200


def test_text_stream_waits_for_whole_characters():
    class Utf8:
        def decode(self, ids):
            return bytes(ids).decode(errors="replace")

    stream = TextStream(Utf8())
    assert [stream.add(b) for b in "é!".encode()] == ["", "é", "!"]
