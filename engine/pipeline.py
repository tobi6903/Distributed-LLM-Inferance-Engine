"""Pipeline parallelism: each process holds only some of the model's layers.

A token passes through the stages in order, and each stage keeps the KV cache
for its own layers. On one machine this cannot be faster than one process: it
shows that a model can be split, and measures what the hand-offs cost.

The coordinator passes activations from stage to stage. Messages are safetensors
bytes (never pickles), over connections that require a shared random key.
"""
import argparse
import os
import secrets
import subprocess
import sys
import time
from dataclasses import replace
from multiprocessing.connection import Client, Listener
from pathlib import Path

import torch
import torch.nn.functional as F
from safetensors import safe_open
from safetensors.torch import load, save

from .config import DEFAULT_MODEL_DIR, ModelConfig
from .kv_cache import KVCache
from .model import Qwen2, rotary_angles

DTYPES = {"cpu": torch.float32, "mps": torch.float16, "cuda": torch.float16}


def split(layers: int, stages: int) -> list[tuple[int, int]]:
    edges = [round(i * layers / stages) for i in range(stages + 1)]
    return list(zip(edges, edges[1:]))


class Stage:
    """Layers [first, last) of the model, plus the embedding or output step at the ends."""

    def __init__(self, model_dir: Path, first: int, last: int, device: str):
        self.config = ModelConfig.load(model_dir)
        self.first, self.last = first, last
        self.device, self.dtype = torch.device(device), DTYPES[device]
        self.is_first, self.is_last = first == 0, last == self.config.num_hidden_layers
        with torch.device("meta"):
            model = Qwen2(self.config)
        parts = {f"model.layers.{i}": model.model.layers[i] for i in range(first, last)}
        if self.is_first or self.is_last:  # the output layer reuses the embedding table
            parts["model.embed_tokens"] = model.model.embed_tokens
        if self.is_last:
            parts["model.norm"] = model.model.norm
        with safe_open(Path(model_dir) / "model.safetensors", framework="pt") as file:
            for prefix, module in parts.items():
                names = [n for n, _ in module.named_parameters()]
                weights = {n: file.get_tensor(f"{prefix}.{n}").to(self.dtype) for n in names}
                module.load_state_dict(weights, assign=True)
                module.to(self.device).eval()
        self.parts = parts
        self.layers = [parts[f"model.layers.{i}"] for i in range(first, last)]
        self.cache = None

    def weight_bytes(self) -> int:
        return sum(p.numel() * p.element_size() for m in self.parts.values() for p in m.parameters())

    def reset(self, max_tokens: int) -> None:
        config = replace(self.config, num_hidden_layers=len(self.layers))
        self.cache = KVCache(config, 1, max_tokens, self.device, self.dtype)

    @torch.inference_mode()
    def run(self, x: torch.Tensor) -> torch.Tensor:
        """Token ids (first stage) or activations in; activations or last logits out."""
        x = x.to(self.device)
        x = self.parts["model.embed_tokens"](x) if self.is_first else x.to(self.dtype)
        positions = self.cache.positions(x.shape[1])
        cos, sin = rotary_angles(self.config, positions)
        cos, sin = cos.to(self.dtype), sin.to(self.dtype)
        for i, layer in enumerate(self.layers):
            x = layer(x, cos, sin, self.cache, i)
        self.cache.advance(x.shape[1])
        if self.is_last:
            x = self.parts["model.norm"](x[:, -1])
            x = F.linear(x, self.parts["model.embed_tokens"].weight)
        return x.cpu()


def serve(stage: Stage, port: int, key: bytes) -> None:
    with Listener(("127.0.0.1", port), authkey=key) as listener:
        print("ready", flush=True)
        with listener.accept() as connection:
            while True:
                try:
                    message = load(connection.recv_bytes())
                except EOFError:
                    return
                if "reset" in message:
                    stage.reset(int(message["reset"]))
                    reply = {"bytes": torch.tensor(stage.weight_bytes())}
                else:
                    x = message["x"]
                    if "scale" in message:
                        x = x.to(torch.float32) * message["scale"]
                    reply = {"x": stage.run(x).contiguous()}
                connection.send_bytes(save(reply))


class Pipeline:
    """Starts the stage processes and generates text through them."""

    def __init__(self, stages: int = 2, device: str = "cpu", model_dir: Path = DEFAULT_MODEL_DIR,
                 base_port: int = 8300, delay_ms: float = 0.0, compress: bool = False):
        self.delay_s, self.compress = delay_ms / 1000, compress
        self.bytes_sent = 0
        self.processes, self.connections = [], []
        key = secrets.token_hex(32)
        layers = ModelConfig.load(model_dir).num_hidden_layers
        try:
            for i, (first, last) in enumerate(split(layers, stages)):
                process = subprocess.Popen(
                    [sys.executable, "-m", "engine.pipeline", "--first", str(first), "--last", str(last),
                     "--device", device, "--port", str(base_port + i), "--model-dir", str(model_dir)],
                    env={**os.environ, "PIPELINE_KEY": key}, stdout=subprocess.PIPE, text=True,
                    cwd=Path(__file__).resolve().parent.parent)
                self.processes.append(process)
                if process.stdout.readline().strip() != "ready":
                    raise RuntimeError(f"stage {i} did not start")
                self.connections.append(Client(("127.0.0.1", base_port + i), authkey=key.encode()))
        except BaseException:
            self.close()
            raise

    def _call(self, connection, message: dict) -> dict:
        payload = save(message)
        self.bytes_sent += len(payload)
        time.sleep(self.delay_s)  # stands in for network latency on each hop
        connection.send_bytes(payload)
        return load(connection.recv_bytes())

    def reset(self, max_tokens: int) -> list[int]:
        """Clear every stage's cache. Returns each stage's weight size in bytes."""
        return [int(self._call(c, {"reset": torch.tensor(max_tokens)})["bytes"]) for c in self.connections]

    def forward(self, token_ids: list[int]) -> torch.Tensor:
        x = torch.tensor([token_ids])
        for i, connection in enumerate(self.connections):
            if i and self.compress:  # send activations as int8 with one scale per token
                scale = x.abs().amax(-1, keepdim=True).clamp_min(1e-8) / 127
                small = (x / scale).round().to(torch.int8)
                x = self._call(connection, {"x": small.contiguous(), "scale": scale.contiguous()})["x"]
            else:
                x = self._call(connection, {"x": x.contiguous()})["x"]
        return x[0]

    def generate_ids(self, prompt_ids: list[int], max_new_tokens: int, stop_ids=()) -> list[int]:
        self.reset(len(prompt_ids) + max_new_tokens)
        inputs, out = prompt_ids, []
        for _ in range(max_new_tokens):
            token = int(self.forward(inputs).argmax())
            if token in stop_ids:
                break
            out.append(token)
            inputs = [token]
        return out

    def close(self) -> None:
        for connection in self.connections:
            connection.close()
        for process in self.processes:
            process.terminate()
            process.wait(10)
            process.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="One pipeline stage (started by Pipeline).")
    parser.add_argument("--first", type=int, required=True)
    parser.add_argument("--last", type=int, required=True)
    parser.add_argument("--device", choices=DTYPES, default="cpu")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    args = parser.parse_args()
    stage = Stage(args.model_dir, args.first, args.last, args.device)
    serve(stage, args.port, os.environ["PIPELINE_KEY"].encode())


if __name__ == "__main__":
    main()
