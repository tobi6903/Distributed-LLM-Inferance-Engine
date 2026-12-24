"""YOUR adaptive scheduling policy. This is the research contribution of the project.

`score` is called once for every live worker when a request arrives. The worker
with the LOWEST score gets the request.

What you can use:
  request.prompt_tokens      length of the new prompt
  request.predicted_output   the predictor's guess at the reply length
  request.max_tokens         the client's cap (usually far above the real length)
  worker.flights             requests in progress; each has .tokens_left (estimate)
  worker.stats               last report: queued, running, cache_blocks, cache_blocks_used
  worker.memory_used()       share of the KV cache in use, 0 to 1
  worker.seconds_per_token   recent speed

Try it without any model:  python -m bench.simulate
Then set IS_PLACEHOLDER to False so that results include it.
"""

IS_PLACEHOLDER = True


def score(worker, request) -> float:
    return len(worker.flights)  # placeholder: identical to least connections
