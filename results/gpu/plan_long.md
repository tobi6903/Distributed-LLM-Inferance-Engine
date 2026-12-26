# Second GPU test, long openings and small caches: written before the run (2026-12-26 10:46)

**Why:** the first GPU test showed no latency gain. Simulation suggests the gain needs prompt reading to be
expensive and ordinary routing to miss often. This tests a setting chosen for both. It was chosen after seeing the
first result, so it is a new, separate hypothesis. The first result stands and is reported whatever happens here.

**Changed from the first test:** openings of about 2000 tokens (was about 800); cache of 12288 tokens per worker, which
holds only a few openings (same size as before, but openings about 2.5 times longer); the router assumes 4 openings
per worker (was 8). **Unchanged:** 2 Tesla T4 workers, 32 openings, skew 1.0, loads 0.6 and 0.85 of measured
capacity, 200 requests, 5 seeds, the same three policies.

**Simulation of this setting** (M1 decoding speed; prompt reading at 1x, 0.3x, 0.1x): tokens found cached rise from
30% to about 46%, median first token 13-19% lower, p95 total 4-14% lower.

## Predictions (cache-aware against least connections, mean of paired changes)
- **L1:** at least 8 points more prompt tokens reused at both loads.
- **L2:** median first token at least 10% lower at both loads.
- **L3:** p95 total at least 5% lower at the higher load.
- **L4:** p95 total never more than 5% worse at either load.

Run once. If a run has failed requests, report them.
