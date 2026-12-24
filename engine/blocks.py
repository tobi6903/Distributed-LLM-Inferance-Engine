"""Bookkeeping for a KV cache cut into fixed-size blocks.

A request takes blocks as it grows, so memory is not reserved for output it may
never produce, and freed blocks can be reused by any other request.
"""


class BlockPool:
    def __init__(self, num_blocks: int, block_size: int = 16):
        self.num_blocks = num_blocks
        self.block_size = block_size
        self._free = list(range(num_blocks - 1, -1, -1))

    @property
    def free_blocks(self) -> int:
        return len(self._free)

    def blocks_for(self, tokens: int) -> int:
        return -(-tokens // self.block_size)

    def grow(self, blocks: list[int], tokens: int) -> bool:
        """Extend `blocks` to hold `tokens` tokens. Changes nothing if there is no room."""
        need = self.blocks_for(tokens) - len(blocks)
        if need > len(self._free):
            return False
        for _ in range(need):
            blocks.append(self._free.pop())
        return True

    def release(self, blocks: list[int]) -> None:
        self._free.extend(reversed(blocks))
        blocks.clear()
