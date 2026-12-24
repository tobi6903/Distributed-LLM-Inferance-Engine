"""Bookkeeping for a KV cache cut into fixed-size blocks.

A request takes blocks as it grows, so memory is not reserved for output it may
never produce, and freed blocks can be reused by any other request.

Prefix caching: a full block can also be shared. Its keys and values depend only
on its own tokens and all tokens before it, so a request that starts the same
way can use it instead of computing it again. A full block is never written to
again, which makes sharing safe. Blocks nobody is using stay cached until the
space is needed, oldest first.
"""
from collections import OrderedDict
from itertools import count


class BlockPool:
    def __init__(self, num_blocks: int, block_size: int = 16):
        self.num_blocks = num_blocks
        self.block_size = block_size
        self._free = list(range(num_blocks - 1, -1, -1))  # empty blocks
        self._idle: OrderedDict[int, None] = OrderedDict()  # cached but unused, oldest first
        self._users: dict[int, int] = {}                    # block -> requests holding it
        self._index: dict[tuple, int] = {}                  # (parent, tokens) -> block
        self._entry: dict[int, tuple] = {}                  # block -> (its key, its id)
        self._ids = count(1)

    @property
    def free_blocks(self) -> int:
        """Blocks a request could take now, counting cached ones that can be dropped."""
        return len(self._free) + len(self._idle)

    def blocks_for(self, tokens: int) -> int:
        return -(-tokens // self.block_size)

    def grow(self, blocks: list[int], tokens: int) -> bool:
        """Extend `blocks` to hold `tokens` tokens. Changes nothing if there is no room."""
        need = self.blocks_for(tokens) - len(blocks)
        if need > self.free_blocks:
            return False
        for _ in range(need):
            blocks.append(self._take())
        return True

    def release(self, blocks: list[int]) -> None:
        # Last block first, so the end of a prompt is dropped before its shared start.
        for block in reversed(blocks):
            self._users[block] -= 1
            if self._users[block]:
                continue
            del self._users[block]
            if block in self._entry:
                self._idle[block] = None
            else:
                self._free.append(block)
        blocks.clear()

    def match(self, tokens: list[int]) -> list[int]:
        """Take the cached blocks that hold the start of `tokens`.

        At least one token is always left over, because the model must process
        something to predict what comes next.
        """
        found, parent, size = [], 0, self.block_size
        for i in range((len(tokens) - 1) // size):
            block = self._index.get((parent, tuple(tokens[i * size:(i + 1) * size])))
            if block is None:
                break
            self._idle.pop(block, None)
            self._users[block] = self._users.get(block, 0) + 1
            found.append(block)
            parent = self._entry[block][1]
        return found

    def publish(self, tokens: list[int], blocks: list[int]) -> None:
        """Offer for reuse the full blocks whose contents are `tokens`."""
        parent, size = 0, self.block_size
        for i in range(len(tokens) // size):
            key = (parent, tuple(tokens[i * size:(i + 1) * size]))
            block = self._index.get(key)
            if block is None:
                block = blocks[i]
                if block in self._entry:
                    return
                self._index[key] = block
                self._entry[block] = (key, next(self._ids))
            parent = self._entry[block][1]

    def _take(self) -> int:
        if self._free:
            block = self._free.pop()
        else:
            block, _ = self._idle.popitem(last=False)
            del self._index[self._entry.pop(block)[0]]
        self._users[block] = 1
        return block
