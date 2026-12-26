"""Sends each request to a worker and moves it to another if that worker fails.

Rule for a failure partway through a reply: the client never receives the same
text twice. The next worker is given the tokens already delivered and continues
after them. With temperature 0 the reply is the same as without the failure.
"""
import asyncio
import contextlib
import hmac
import json
import logging
import os
import time
import uuid
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from server.app import ChatRequest

from .predictor import LengthPredictor
from .workers import POLICIES, Flight, RequestInfo, Worker

log = logging.getLogger(__name__)


class NoWorker(Exception):
    pass


class Rejected(Exception):
    """A worker refused the request for a reason another worker would share."""

    def __init__(self, status: int, detail):
        self.status, self.detail = status, detail


class Unavailable(Exception):
    """This attempt failed; another worker may succeed."""

    def __init__(self, reason: str, dead: bool = False):
        super().__init__(reason)
        self.dead = dead


class Registration(BaseModel):
    url: str


class Gateway:
    def __init__(self, client: httpx.AsyncClient, policy: str, api_key: str | None,
                 timeout_s: float = 180.0, max_attempts: int = 4,
                 check_every_s: float = 0.5, failures_allowed: int = 3, remember: int | None = None):
        self.client = client
        self.policy = POLICIES[policy]()
        if remember and hasattr(self.policy, "remember"):  # cache-aware policies only
            self.policy.remember = remember
        self.policy_name = policy
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.timeout_s, self.max_attempts = timeout_s, max_attempts
        self.check_every_s, self.failures_allowed = check_every_s, failures_allowed
        self.workers: dict[str, Worker] = {}
        self.retries = 0
        self.predictor = LengthPredictor()

    def register(self, url: str) -> None:
        if url not in self.workers:
            log.info("worker joined: %s", url)
            worker = self.workers[url] = Worker(url)
            worker.mark_down()  # not used until it passes a health check: it may still be loading

    async def check(self, worker: Worker) -> None:
        try:
            response = await self.client.get(f"{worker.url}/health", timeout=2)
            response.raise_for_status()
            stats = response.json()
        except (httpx.HTTPError, ValueError):
            worker.failures += 1
            if worker.alive and worker.failures >= self.failures_allowed:
                log.warning("worker down: %s", worker.url)
                worker.mark_down()
            return
        if not worker.alive:
            log.info("worker ready: %s", worker.url)
        worker.mark_up()
        worker.stats = stats

    async def monitor(self) -> None:
        while True:
            await asyncio.gather(*(self.check(w) for w in list(self.workers.values())))
            await asyncio.sleep(self.check_every_s)

    def pick(self, avoid: set[str], info: RequestInfo | None = None) -> Worker:
        alive = [w for w in self.workers.values() if w.alive]
        choices = [w for w in alive if w.url not in avoid] or alive
        if not choices:
            raise NoWorker
        return self.policy.choose(choices, info)

    async def _lines(self, worker: Worker, body: dict):
        """Stream lines from a worker, giving up as soon as it is declared dead.

        Every wait is guarded, including the wait for the reply to start: a frozen
        worker keeps its connection open and never answers.
        """
        down = asyncio.ensure_future(worker.down.wait())

        async def unless_down(awaitable):
            task = asyncio.ensure_future(awaitable)
            try:
                await asyncio.wait({task, down}, return_when=asyncio.FIRST_COMPLETED)
                if not task.done():
                    raise Unavailable("worker declared dead", dead=True)
                return task.result()
            finally:
                if not task.done():
                    task.cancel()
                    with contextlib.suppress(BaseException):
                        await task

        response = None
        try:
            request = self.client.build_request("POST", f"{worker.url}/v1/chat/completions", json=body,
                                                headers=self.headers, timeout=httpx.Timeout(None, connect=2))
            response = await unless_down(self.client.send(request, stream=True))
            if response.status_code != 200:
                await unless_down(response.aread())
                if response.status_code in (429, 500, 502, 503):
                    raise Unavailable(f"status {response.status_code}")
                raise Rejected(response.status_code, response.json().get("detail"))
            lines = response.aiter_lines()
            while (line := await unless_down(anext(lines, None))) is not None:
                yield line
        except httpx.TransportError as error:
            raise Unavailable(type(error).__name__, dead=True) from error
        finally:
            down.cancel()
            if response is not None:
                await response.aclose()

    async def chunks(self, request: ChatRequest):
        """The reply as parsed chunks, moving between workers as needed."""
        delivered: list[int] = []
        reply_id, avoid = f"chatcmpl-{uuid.uuid4().hex}", set()
        prompt_estimate = sum(len(m.content) for m in request.messages) // 4 + 10
        # The system message is what different requests are likely to share.
        opening = next((m.content for m in request.messages if m.role == "system"), None)
        prefix = None if opening is None else hash(opening)
        deadline = time.monotonic() + self.timeout_s
        attempts = 0
        while attempts < self.max_attempts and time.monotonic() < deadline:
            predicted = self.predictor.predict(prompt_estimate, request.max_tokens)
            worker = self.pick(avoid, RequestInfo(prompt_estimate, request.max_tokens,
                                                  predicted, prefix))
            attempts += 1
            body = {**request.model_dump(), "stream": True, "resume_ids": delivered}
            flight = Flight(prompt_estimate + request.max_tokens - len(delivered))
            worker.flights.add(flight)
            previous = None
            try:
                async with contextlib.aclosing(self._lines(worker, body)) as lines:
                    async for line in lines:
                        if not line.startswith("data: "):
                            continue
                        if line == "data: [DONE]":
                            break
                        data = json.loads(line[6:])
                        if "error" in data:
                            raise Unavailable(data["error"]["message"])
                        data["id"] = reply_id
                        token = data.pop("token_id", None)
                        finished = data["choices"][0]["finish_reason"] is not None
                        yield data
                        # Record a token only once it has been passed on.
                        if token is not None:
                            delivered.append(token)
                            flight.tokens_left -= 1
                            now = time.monotonic()
                            if previous is not None:
                                worker.observe(now - previous)
                            previous = now
                        if finished:
                            self.predictor.observe(prompt_estimate, len(delivered))
                            return
                raise Unavailable("stream ended early", dead=True)
            except Unavailable as error:
                log.warning("attempt on %s failed after %d tokens: %s", worker.url, len(delivered), error)
                self.retries += 1
                avoid.add(worker.url)
                if error.dead and worker.alive:
                    log.warning("worker down: %s", worker.url)
                    worker.mark_down()
                if len(delivered) >= request.max_tokens:  # only the closing chunk was lost
                    yield {"id": reply_id, "object": "chat.completion.chunk",
                           "choices": [{"index": 0, "delta": {}, "finish_reason": "length"}],
                           "usage": {"completion_tokens": len(delivered)}}
                    return
                await asyncio.sleep(min(0.1 * attempts, 1.0))
            finally:
                worker.flights.discard(flight)
        raise NoWorker


def create_gateway(policy: str = "round-robin", api_key: str | None = None,
                   workers: tuple[str, ...] = (), **options) -> FastAPI:
    api_key = api_key if api_key is not None else os.environ.get("ENGINE_API_KEY")

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        limits = httpx.Limits(max_connections=None)
        async with httpx.AsyncClient(limits=limits, trust_env=False) as client:
            gateway = app.state.gateway = Gateway(client, policy, api_key, **options)
            for url in workers:
                gateway.register(url)
            await asyncio.gather(*(gateway.check(w) for w in gateway.workers.values()))
            monitor = asyncio.create_task(gateway.monitor())
            yield
            monitor.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await monitor

    app = FastAPI(title="Inference Gateway", lifespan=lifespan)

    def check_key(authorization: str = Header("")):
        if api_key and not hmac.compare_digest(authorization.encode(), f"Bearer {api_key}".encode()):
            raise HTTPException(401, "invalid API key")

    @app.post("/workers", dependencies=[Depends(check_key)])
    async def register(body: Registration, request: Request):
        # Workers receive users' prompts, so without a key only local ones may join.
        url = urlsplit(body.url)
        if url.scheme != "http" or (not api_key and url.hostname not in ("127.0.0.1", "localhost")):
            raise HTTPException(400, "worker address not allowed")
        request.app.state.gateway.register(body.url.rstrip("/"))
        return {"ok": True}

    @app.get("/health")
    async def health(request: Request):
        gateway = request.app.state.gateway
        return {"status": "ok" if any(w.alive for w in gateway.workers.values()) else "no workers",
                "policy": gateway.policy_name, "retries": gateway.retries,
                "workers": [{"url": w.url, "alive": w.alive, "in_flight": len(w.flights),
                             "queued": w.stats.get("queued"), "running": w.stats.get("running")}
                            for w in gateway.workers.values()]}

    @app.post("/v1/chat/completions", dependencies=[Depends(check_key)])
    async def chat(body: ChatRequest, request: Request):
        if body.resume_ids:
            raise HTTPException(400, "resume_ids is internal")
        gateway: Gateway = request.app.state.gateway
        chunks = gateway.chunks(body)
        # Wait for the first chunk, so that failures can still set the status code.
        try:
            first = await anext(chunks)
        except NoWorker:
            raise HTTPException(503, "no worker available", headers={"Retry-After": "1"}) from None
        except Rejected as error:
            raise HTTPException(error.status, error.detail) from None

        async def all_chunks():
            async with contextlib.aclosing(chunks):
                yield first
                async for chunk in chunks:
                    yield chunk

        if body.stream:
            async def sse():
                try:
                    async for chunk in all_chunks():
                        yield f"data: {json.dumps(chunk)}\n\n"
                except (NoWorker, Rejected):
                    yield f"data: {json.dumps({'error': {'message': 'no worker available'}})}\n\n"
                yield "data: [DONE]\n\n"

            return StreamingResponse(sse(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

        content, last = "", None
        try:
            async for chunk in all_chunks():
                content += chunk["choices"][0]["delta"].get("content", "")
                last = chunk
        except (NoWorker, Rejected):
            raise HTTPException(503, "no worker available") from None
        return {"id": last["id"], "object": "chat.completion", "model": body.model,
                "usage": last.get("usage"),
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                             "finish_reason": last["choices"][0]["finish_reason"]}]}

    return app
