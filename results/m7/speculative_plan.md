# Speculative decoding on more prompts: written before the test was run (2026-12-24 22:05)

**Test:** 24 new prompts, 4 in each of 6 kinds, up to 64 tokens, greedy, Apple M1 GPU. Each prompt: ordinary and
speculative runs alternated 3 times, median speeds compared.

## Predictions
- **S1:** output is identical to ordinary greedy generation on all 24 prompts.
- **S2:** median speed-up of at least 1.5 times for code edits and for copying.
- **S3:** no prompt is slower than 0.9 times the ordinary speed.
