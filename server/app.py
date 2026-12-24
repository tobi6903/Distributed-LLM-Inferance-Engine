"""OpenAI-style HTTP API with token streaming."""
import asyncio
import contextlib
import hmac
import json
import os
import time
import uuid
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from engine.sampling import SamplingParams

from .service import Done, GenerationFailed, InferenceService, Job, QueueFull, RequestTimeout

MODEL_NAME = "qwen2.5-0.5b-instruct"
MAX_CONTEXT = 4096  # prompt plus output tokens; bounds KV cache memory
VOCAB_SIZE = 151936


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[Message] = Field(min_length=1, max_length=64)
    model: str = MODEL_NAME
    max_tokens: int = Field(128, ge=1, le=1024)
    temperature: float = Field(0.0, ge=0, le=2)
    top_p: float = Field(1.0, gt=0, le=1)
    top_k: int = Field(0, ge=0)
    seed: int | None = Field(None, ge=0, lt=2**63)
    stream: bool = False
    ignore_eos: bool = False  # for benchmarks that need a fixed output length
    # Tokens another worker already delivered. The gateway sends them after a failure.
    resume_ids: list[int] = Field(default_factory=list, max_length=1024)


class TextStream:
    """Turns token ids into text pieces, holding back half-finished characters."""

    def __init__(self, engine):
        self.engine, self.ids, self.sent = engine, [], 0

    def add(self, token: int) -> str:
        self.ids.append(token)
        text = self.engine.decode(self.ids)
        if text.endswith("\ufffd"):
            return ""
        piece, self.sent = text[self.sent:], len(text)
        return piece

    def flush(self) -> str:
        return self.engine.decode(self.ids)[self.sent:] if self.ids else ""


def create_app(engine=None, api_key: str | None = None, max_queue: int = 64,
               timeout_s: float = 120.0, **batching) -> FastAPI:
    api_key = api_key if api_key is not None else os.environ.get("ENGINE_API_KEY")

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        loaded = engine
        if loaded is None:
            from engine.generator import Engine
            loaded = Engine()
        app.state.service = InferenceService(loaded, max_queue, timeout_s, **batching)
        app.state.service.start()
        yield
        await app.state.service.stop()

    app = FastAPI(title="Distributed LLM Inference Engine", lifespan=lifespan)

    def check_key(authorization: str = Header("")):
        if api_key and not hmac.compare_digest(authorization.encode(), f"Bearer {api_key}".encode()):
            raise HTTPException(401, "invalid API key")

    @app.get("/health")
    async def health(request: Request):
        service = request.app.state.service
        return {"status": "ok", **service.stats()}

    @app.post("/v1/chat/completions", dependencies=[Depends(check_key)])
    async def chat(body: ChatRequest, request: Request):
        service: InferenceService = request.app.state.service
        if body.model != MODEL_NAME:
            raise HTTPException(404, f"unknown model; this server has {MODEL_NAME}")
        prompt_ids = service.engine.encode_messages([m.model_dump() for m in body.messages])
        done = body.resume_ids
        if len(done) >= body.max_tokens or any(not 0 <= t < VOCAB_SIZE for t in done):
            raise HTTPException(400, "invalid resume_ids")
        if len(prompt_ids) + body.max_tokens > MAX_CONTEXT:
            raise HTTPException(400, f"prompt ({len(prompt_ids)} tokens) plus max_tokens exceeds {MAX_CONTEXT}")
        if not service.batcher.fits(len(prompt_ids), body.max_tokens):
            raise HTTPException(400, "request is larger than the whole KV cache")
        job = Job(prompt_ids + done, body.max_tokens - len(done), SamplingParams(body.temperature, body.top_k, body.top_p),
                  body.seed, body.ignore_eos)
        try:
            service.submit(job)
        except QueueFull:
            raise HTTPException(429, "queue is full", headers={"Retry-After": "1"}) from None

        base = {"id": f"chatcmpl-{uuid.uuid4().hex}", "created": int(time.time()), "model": MODEL_NAME}

        def usage(n):
            return {"prompt_tokens": len(prompt_ids), "completion_tokens": n,
                    "total_tokens": len(prompt_ids) + n}

        if body.stream:
            return StreamingResponse(sse(service, job, base, usage, done), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache"})

        async def collect():
            ids = list(done)
            async for event in service.stream(job):
                if isinstance(event, Done):
                    return ids, event.reason
                ids.append(event.id)

        task = asyncio.create_task(collect())
        try:
            while not task.done():
                await asyncio.wait({task}, timeout=0.1)
                if not task.done() and await request.is_disconnected():
                    raise HTTPException(499, "client disconnected")
            ids, reason = task.result()
        except RequestTimeout:
            raise HTTPException(504, "request timed out") from None
        except GenerationFailed:
            raise HTTPException(500, "generation failed") from None
        finally:
            task.cancel()
            service.cancel(job)
        message = {"role": "assistant", "content": service.engine.decode(ids) if ids else ""}
        return {**base, "object": "chat.completion", "usage": usage(len(ids)),
                "choices": [{"index": 0, "message": message, "finish_reason": reason}]}

    return app


async def sse(service, job, base, usage, done=()):
    """One chunk per generated token, so clients can time each one."""
    def chunk(delta, reason=None, **extra):
        data = {**base, "object": "chat.completion.chunk",
                "choices": [{"index": 0, "delta": delta, "finish_reason": reason}], **extra}
        return f"data: {json.dumps(data)}\n\n"

    text, count = TextStream(service.engine), len(done)
    for token in done:
        text.add(token)  # already delivered: rebuild the decoder state without sending
    try:
        async for event in service.stream(job):
            if isinstance(event, Done):
                rest = text.flush()
                yield chunk({"content": rest} if rest else {}, event.reason, usage=usage(count))
            else:
                count += 1
                yield chunk({"content": text.add(event.id)}, token_id=event.id)
    except (RequestTimeout, GenerationFailed) as error:
        # The status line has already been sent, so the error travels in the stream.
        message = "request timed out" if isinstance(error, RequestTimeout) else "generation failed"
        yield f"data: {json.dumps({'error': {'message': message}})}\n\n"
    yield "data: [DONE]\n\n"
