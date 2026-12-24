"""Runs the model for many requests at once, with their KV cache held in blocks."""
import torch

from .blocks import BlockPool
from .kv_cache import causal_mask

# Padding key lengths to a multiple of this limits how many tensor shapes the GPU must compile.
PAD_TO = 64


class BlockCacheView:
    """The cache for one forward pass, in the form the model expects.

    Every request in the pass adds the same number of tokens: one each when
    decoding, or a whole prompt for a single request.
    """

    def __init__(self, runner: "ModelRunner", sequences, new: int):
        device, size = runner.device, runner.pool.block_size
        ends = [s.length + new for s in sequences]
        total = max(ends) if len(sequences) == 1 else runner.pool.blocks_for(max(ends)) * size
        total = total if len(sequences) == 1 else -(-total // PAD_TO) * PAD_TO
        index = torch.zeros(len(sequences), total, dtype=torch.long)
        for row, (s, end) in enumerate(zip(sequences, ends)):
            blocks = torch.tensor(s.blocks)
            slots = (blocks[:, None] * size + torch.arange(size)).flatten()
            index[row, :end] = slots[:end]
        self.runner, self.new = runner, new
        self.index = index.to(device)  # (requests, total): slot of every cached token
        self.starts = torch.tensor([s.length for s in sequences], device=device)
        self.new_slots = torch.stack(
            [index[row, s.length:s.length + new] for row, s in enumerate(sequences)]).to(device)

    def positions(self, new: int) -> torch.Tensor:
        return self.starts[:, None] + torch.arange(new, device=self.starts.device)

    def mask(self, new: int, total: int):
        if len(self.starts) == 1:
            return causal_mask(new, total, self.starts.device)
        # Requests have different lengths, so hide the padding after each one.
        steps = torch.arange(total, device=self.starts.device)
        return (steps[None] <= self.starts[:, None])[:, None, None, :]

    def write(self, layer: int, keys: torch.Tensor, values: torch.Tensor):
        out = []
        for store, fresh in ((self.runner.keys[layer], keys), (self.runner.values[layer], values)):
            heads, dim = fresh.shape[1], fresh.shape[3]
            store[:, self.new_slots.flatten()] = fresh.permute(1, 0, 2, 3).reshape(heads, -1, dim)
            out.append(store[:, self.index].permute(1, 0, 2, 3))
        return out

    def advance(self, n: int) -> None:
        pass  # the scheduler tracks each request's length


class ModelRunner:
    def __init__(self, model, pool: BlockPool, device: torch.device, dtype: torch.dtype):
        self.model, self.pool, self.device = model, pool, device
        c = model.config
        shape = (c.num_key_value_heads, pool.num_blocks * pool.block_size, c.head_dim)
        self.keys = [torch.zeros(shape, device=device, dtype=dtype) for _ in range(c.num_hidden_layers)]
        self.values = [torch.zeros(shape, device=device, dtype=dtype) for _ in range(c.num_hidden_layers)]

    def cache_bytes(self) -> int:
        return sum(t.numel() * t.element_size() for t in self.keys + self.values)

    @torch.inference_mode()
    def prefill(self, sequence) -> torch.Tensor:
        """Process the tokens of one request that are not cached yet. Returns next-token logits."""
        return self._forward([sequence], [sequence.tokens[sequence.length:]])[0]

    @torch.inference_mode()
    def decode(self, sequences) -> torch.Tensor:
        """One step for each request. Returns (requests, vocab) logits on the CPU."""
        return self._forward(sequences, [s.tokens[-1:] for s in sequences])

    def _forward(self, sequences, inputs):
        view = BlockCacheView(self, sequences, len(inputs[0]))
        tokens = torch.tensor(inputs, device=self.device)
        logits = self.model(tokens, view, last_only=True)[:, -1].cpu()
        for s in sequences:
            s.length += len(inputs[0])
        return logits
