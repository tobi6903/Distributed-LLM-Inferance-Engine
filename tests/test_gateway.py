"""Routing choices, and recovery when real worker processes are killed."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from gateway.app import create_gateway
from gateway.workers import Flight, LeastConnections, LeastQueue, LoadAware, RoundRobin, Worker

ROOT = Path(__file__).resolve().parent.parent
ALPHABET = "abcdefghijklmnopqrstuvwxyz"


def expected(n):
    return (ALPHABET * (n // 26 + 1))[:n]


def workers(n=3):
    return [Worker(f"w{i}") for i in range(n)]


def test_round_robin_takes_turns():
    policy, three = RoundRobin(), workers()
    assert [policy.choose(three).url for _ in range(4)] == ["w0", "w1", "w2", "w0"]


def test_least_connections():
    three = workers()
    three[0].flights, three[1].flights = {Flight(1), Flight(1)}, {Flight(1)}
    assert LeastConnections().choose(three) is three[2]


def test_least_queue_uses_worker_reports():
    three = workers()
    for w, queued in zip(three, (4, 0, 2)):
        w.stats = {"queued": queued}
    assert LeastQueue().choose(three) is three[1]


def test_load_aware_weighs_work_speed_and_memory():
    a, b, c = workers()
    a.flights, b.flights, c.flights = {Flight(500)}, {Flight(50), Flight(50)}, set()
    c.stats = {"cache_blocks": 100, "cache_blocks_used": 95}
    assert LoadAware().choose([a, b, c]) is b  # least work among those with memory
    b.seconds_per_token = 1.0
    assert LoadAware().choose([a, b, c]) is a  # b is now much slower


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_worker(port, delay=0.02):
    env = {**os.environ, "PYTHONPATH": f"{ROOT}{os.pathsep}{ROOT / 'tests'}"}
    process = subprocess.Popen([sys.executable, str(ROOT / "tests" / "fake_worker.py"), str(port), str(delay)], env=env)
    for _ in range(200):
        try:
            httpx.get(f"http://127.0.0.1:{port}/health", trust_env=False, timeout=0.5)
            return process
        except httpx.HTTPError:
            time.sleep(0.05)
    process.kill()
    raise RuntimeError("fake worker did not start")


@pytest.fixture
def cluster():
    ports = [free_port(), free_port()]
    processes = [start_worker(p) for p in ports]
    urls = tuple(f"http://127.0.0.1:{p}" for p in ports)
    with TestClient(create_gateway("round-robin", api_key="", workers=urls, check_every_s=0.1)) as client:
        yield client, processes, ports
    for process in processes:
        process.kill()
        process.wait()


def body(n, **extra):
    return {"messages": [{"role": "user", "content": "w"}], "max_tokens": n, **extra}


def content(response):
    assert response.status_code == 200, response.text
    return response.json()["choices"][0]["message"]["content"]


def test_requests_are_spread_over_workers(cluster):
    client, *_ = cluster
    for _ in range(4):
        assert content(client.post("/v1/chat/completions", json=body(3))) == "abc"
    assert client.get("/health").json()["retries"] == 0


def test_killing_a_worker_midway_gives_the_same_reply(cluster):
    client, processes, _ = cluster
    # Round robin sends this to the first worker, which dies about halfway.
    killer = subprocess.Popen(["/bin/sh", "-c", f"sleep 0.8; kill -9 {processes[0].pid}"])
    reply = content(client.post("/v1/chat/completions", json=body(80)))
    killer.wait()
    health = client.get("/health").json()
    assert reply == expected(80)  # nothing lost, nothing repeated
    assert health["retries"] == 1 and [w["alive"] for w in health["workers"]] == [False, True]


def test_frozen_worker_is_detected(cluster):
    client, processes, _ = cluster
    processes[0].send_signal(signal.SIGSTOP)  # the connection stays open but nothing happens
    assert content(client.post("/v1/chat/completions", json=body(10))) == expected(10)


def test_streaming_reply_survives_a_crash(cluster):
    client, processes, _ = cluster
    killer = subprocess.Popen(["/bin/sh", "-c", f"sleep 0.8; kill -9 {processes[0].pid}"])
    response = client.post("/v1/chat/completions", json=body(80, stream=True))
    killer.wait()
    lines = [line[6:] for line in response.text.splitlines() if line.startswith("data: ")]
    chunks = [json.loads(line) for line in lines[:-1]]
    assert "".join(c["choices"][0]["delta"].get("content", "") for c in chunks) == expected(80)
    assert len({c["id"] for c in chunks}) == 1


def test_worker_returns_after_restart(cluster):
    client, processes, ports = cluster
    processes[0].kill()
    processes[0].wait()
    time.sleep(1)
    assert client.get("/health").json()["workers"][0]["alive"] is False
    processes[0] = start_worker(ports[0])
    time.sleep(1)
    assert client.get("/health").json()["workers"][0]["alive"] is True


def test_no_workers():
    with TestClient(create_gateway(api_key="")) as client:
        assert client.post("/v1/chat/completions", json=body(3)).status_code == 503


def test_registration_rules():
    with TestClient(create_gateway(api_key="")) as client:
        assert client.post("/workers", json={"url": "http://example.com"}).status_code == 400
        assert client.post("/workers", json={"url": "http://127.0.0.1:9"}).status_code == 200
    with TestClient(create_gateway(api_key="test-key")) as client:
        assert client.post("/workers", json={"url": "http://127.0.0.1:9"}).status_code == 401


def test_a_worker_still_loading_gets_no_requests(cluster):
    client, *_ = cluster
    client.post("/workers", json={"url": f"http://127.0.0.1:{free_port()}"})  # nothing listens yet
    for _ in range(6):
        assert content(client.post("/v1/chat/completions", json=body(3))) == "abc"
    assert client.get("/health").json()["retries"] == 0
