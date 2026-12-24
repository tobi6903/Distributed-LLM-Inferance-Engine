"""Guesses how long a reply will be from the prompt's length, learning as replies finish.

Prompts are grouped into size bands (each twice as wide as the last) and the guess
is the average reply length seen so far in that band.
"""


class LengthPredictor:
    def __init__(self, first_guess: float = 64.0):
        self.first_guess = first_guess
        self._seen: dict[int, tuple[int, float]] = {}  # band -> (replies, mean length)

    def predict(self, prompt_tokens: int, max_tokens: int) -> float:
        _, mean = self._seen.get(prompt_tokens.bit_length(), (0, self.first_guess))
        return min(mean, max_tokens)

    def observe(self, prompt_tokens: int, output_tokens: int) -> None:
        band = prompt_tokens.bit_length()
        n, mean = self._seen.get(band, (0, 0.0))
        self._seen[band] = (n + 1, mean + (output_tokens - mean) / (n + 1))
