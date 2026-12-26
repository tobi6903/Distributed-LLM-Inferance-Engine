"""Usage: python -m gateway [--port 8000] [--policy round-robin]. Workers register themselves."""
import argparse
import logging
import os

import uvicorn

from .app import create_gateway
from .workers import POLICIES

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8000)
parser.add_argument("--policy", choices=POLICIES, default="round-robin")
parser.add_argument("--remember", type=int, help="cache-aware: openings each worker is assumed to hold")
args = parser.parse_args()
if args.host != "127.0.0.1" and not os.environ.get("ENGINE_API_KEY"):
    parser.error("set ENGINE_API_KEY before listening beyond this machine")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
uvicorn.run(create_gateway(args.policy, remember=args.remember), host=args.host, port=args.port)
