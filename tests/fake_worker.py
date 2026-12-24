"""A real worker process with the fake model, so tests can kill it."""
import sys

import uvicorn

from server.app import create_app
from test_server import FakeEngine

port, delay = int(sys.argv[1]), float(sys.argv[2])
uvicorn.run(create_app(FakeEngine(delay), api_key=""), host="127.0.0.1", port=port, log_level="warning")
