"""Tells the gateway this worker exists, repeating so a restarted gateway finds it again."""
import logging
import threading
import time

import httpx

log = logging.getLogger(__name__)


def announce(gateway: str, own_url: str, api_key: str | None, every_s: float = 2.0) -> None:
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def loop():
        while True:
            try:
                httpx.post(f"{gateway}/workers", json={"url": own_url}, headers=headers,
                           timeout=2).raise_for_status()
            except httpx.HTTPError as error:
                log.debug("could not reach the gateway: %s", error)
            time.sleep(every_s)

    threading.Thread(target=loop, daemon=True).start()
