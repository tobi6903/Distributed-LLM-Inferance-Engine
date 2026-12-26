"""Start a gateway and several workers on this machine. Ctrl-C stops them all.

Usage: python -m gateway.cluster --workers 3 --policy load-aware
"""
import argparse
import os
import signal
import subprocess
import sys
import time

from .workers import POLICIES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--port", type=int, default=8000, help="gateway port; workers use the ones after it")
    parser.add_argument("--policy", choices=POLICIES, default="round-robin")
    parser.add_argument("--cache-tokens", type=int, default=4096, help="per worker; small to fit in 8 GB")
    parser.add_argument("--prefix-cache", action="store_true", help="workers reuse cached prompt openings")
    parser.add_argument("--one-gpu-each", action="store_true", help="give each worker its own NVIDIA GPU")
    parser.add_argument("--remember", type=int, help="passed to the gateway")
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, signal.default_int_handler)  # stop the workers then too
    gateway = f"http://127.0.0.1:{args.port}"
    processes = [subprocess.Popen([sys.executable, "-m", "gateway", "--port", str(args.port),
                                   "--policy", args.policy,
                                   *(["--remember", str(args.remember)] if args.remember else [])])]
    for i in range(1, args.workers + 1):
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(i - 1)} if args.one_gpu_each else None
        worker = subprocess.Popen([sys.executable, "-m", "server", "--port", str(args.port + i),
                                   "--cache-tokens", str(args.cache_tokens), "--register", gateway,
                                   *(["--prefix-cache"] if args.prefix_cache else [])], env=env)
        processes.append(worker)
        print(f"worker {i}: port {args.port + i}, process {worker.pid}", flush=True)
    try:
        while processes[0].poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            process.terminate()


if __name__ == "__main__":
    main()
