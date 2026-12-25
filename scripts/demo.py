"""Small helper for the demo video. Needs a running gateway (see DEMO.md).

Usage: python scripts/demo.py ask "a question" [--tokens 300]
       python scripts/demo.py many          four requests at once
       python scripts/demo.py prefix        two questions that share a long opening
       python scripts/demo.py status        which workers are up and busy
       python scripts/demo.py kill          stop the worker that is busy right now
"""
import argparse
import json
import os
import signal
import subprocess
import threading
import time

import httpx

URL = os.environ.get("DEMO_URL", "http://127.0.0.1:8000")
HANDBOOK = " ".join(f"Rule {i}: answer politely, keep to the facts and say when you are not sure." for i in range(1, 41))


def stream(question, tokens=60, system=None, echo=True):
    """Ask, print the reply as it arrives, return (seconds to first text, total seconds)."""
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": question}]
    body = {"messages": messages, "max_tokens": tokens, "temperature": 0, "stream": True}
    key = os.environ.get("ENGINE_API_KEY")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    start, first = time.perf_counter(), None
    with httpx.stream("POST", f"{URL}/v1/chat/completions", json=body, headers=headers, timeout=120) as reply:
        reply.raise_for_status()
        for line in reply.iter_lines():
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            event = json.loads(line[6:])
            if "error" in event:
                raise SystemExit(f"\nerror: {event['error']}")
            piece = event["choices"][0]["delta"].get("content", "") if event.get("choices") else ""
            if piece:
                first = first or time.perf_counter() - start
                if echo:
                    print(piece, end="", flush=True)
    return first, time.perf_counter() - start


def workers():
    return httpx.get(f"{URL}/health", timeout=10).json()


def status():
    health = workers()
    for worker in health["workers"]:
        state = f"up, {worker['in_flight']} request(s) in progress" if worker["alive"] else "DOWN"
        print(f"{worker['url']}: {state}")
    print(f"requests moved to another worker so far: {health['retries']}")


def kill():
    busy = [w for w in workers()["workers"] if w["alive"] and w["in_flight"]]
    if not busy:
        raise SystemExit("no worker is busy: start a long request first")
    port = busy[0]["url"].rsplit(":", 1)[1]
    pids = subprocess.run(["lsof", "-ti", f"tcp:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout.split()
    for pid in pids:
        os.kill(int(pid), signal.SIGKILL)
    print(f"killed the worker on port {port}")


def many():
    questions = ["Name three fruits.", "Why is the sky blue?", "What is a prime number?", "Describe a quiet morning."]
    start, results = time.perf_counter(), {}

    def one(question):
        results[question] = stream(question, tokens=60, echo=False)

    threads = [threading.Thread(target=one, args=(q,)) for q in questions]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for question, (first, total) in results.items():
        print(f"{question:30s} first word {first:5.2f} s, finished {total:5.2f} s")
    print(f"all four finished in {time.perf_counter() - start:.2f} s")


def prefix():
    for question in ["How do I reset my password?", "Where can I see my invoices?"]:
        first, _ = stream(question, tokens=20, system=HANDBOOK, echo=False)
        print(f"{question:32s} first word after {first * 1000:5.0f} ms")


parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("command", choices=["ask", "many", "prefix", "status", "kill"])
parser.add_argument("question", nargs="?", default="Explain in detail how rain forms.")
parser.add_argument("--tokens", type=int, default=300)
args = parser.parse_args()
if args.command == "ask":
    first, total = stream(args.question, args.tokens)
    print(f"\n\n[first word after {first:.2f} s, finished in {total:.1f} s]")
else:
    {"many": many, "prefix": prefix, "status": status, "kill": kill}[args.command]()
