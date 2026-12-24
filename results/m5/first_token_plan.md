# Adaptive limit and first-token time: written before the test was run (2026-12-24 22:05)

**Why:** in the earlier test, median first-token time was often lower than with the fixed limit. That was not predicted.
**Rule:** unchanged (`adaptive base 2 cap 8`, against the fixed limit of 2).
**Test:** seeds 300-309, 300 requests, none of these settings run before. 3 workers: openings of 500 and 900 tokens
x 8, 12 and 24 openings x popularity skew 0 and 0.7, at 2.5 requests/sec. Plus 5 workers, 900 tokens, 12 openings,
skew 0 and 0.7, at 4.0 requests/sec.

## Predictions (median first-token time, mean of paired changes)
- **H7:** never more than 2% worse than the fixed limit, in any setting.
- **H8:** at least 10% better in every setting with 8 or 12 equally popular openings.

p95 first-token time and p95 total time are reported too, without predictions.
