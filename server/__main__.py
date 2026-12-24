"""Usage: python -m server [--port 8000]. Set ENGINE_API_KEY to require a key."""
import argparse
import os

import uvicorn

from engine.scheduler import POLICIES

from .app import create_app
from .announce import announce

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8000)
parser.add_argument("--policy", choices=POLICIES, default="continuous")
parser.add_argument("--max-batch", type=int, default=8)
parser.add_argument("--window-ms", type=float, help="how long static or dynamic batching waits")
parser.add_argument("--cache-tokens", type=int, default=16384, help="KV cache size in tokens")
parser.add_argument("--register", metavar="GATEWAY_URL", help="announce this worker to a gateway")
args = parser.parse_args()
if args.host != "127.0.0.1" and not os.environ.get("ENGINE_API_KEY"):
    parser.error("set ENGINE_API_KEY before listening beyond this machine")
app = create_app(policy=args.policy, max_batch=args.max_batch, cache_tokens=args.cache_tokens,
                 window_s=None if args.window_ms is None else args.window_ms / 1000)
if args.register:
    announce(args.register, f"http://{args.host}:{args.port}", os.environ.get("ENGINE_API_KEY"))
uvicorn.run(app, host=args.host, port=args.port)
