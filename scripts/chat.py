"""Usage: python -m scripts.chat "your prompt" """
import sys

from engine.generator import Engine
from engine.sampling import SamplingParams

engine = Engine()
ids = engine.encode_chat(" ".join(sys.argv[1:]) or "What is a KV cache?")
out, shown = [], ""
for token in engine.generate_ids(ids, max_new_tokens=200, params=SamplingParams(temperature=0.7, top_p=0.8, top_k=20)):
    out.append(token)
    text = engine.tokenizer.decode(out)
    if not text.endswith("\ufffd"):  # wait for a complete character
        print(text[len(shown):], end="", flush=True)
        shown = text
print()
