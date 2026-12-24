# Confirmation study: written before it was run (2026-12-24 16:04)

**Under test:** cache-aware routing with slack 2 (chosen in the pilot, not tuned again).
**Reference:** least connections with the same prefix caches.
**Seeds:** 100-109. The pilot used 0-9. 300 requests per run, mixed lengths, 4 cached openings per worker.

## Settings (none used in the pilot)
- 3 workers: openings of 400 and 800 tokens x 16 and 32 distinct openings x 2.0 and 3.0 requests/sec (8 settings)
- 3 workers, all openings equally popular: 600 tokens, 16 openings, 2.5 requests/sec
- 5 workers: 600 tokens, 16 openings, 4.0 requests/sec

## Predictions
- **H1:** slack 2 is better than the reference on median time to first token AND on p95 total time in every setting,
  and at least 10% better on one of the two in at least 8 of the 10.
- **H2:** slack 2's p95 total time is never more than 2% worse than always following the cache ("ignore load").
- **H3:** the p95 total gain over the reference is larger with 800-token openings than with 400, in all 4 matching pairs.

A prediction that fails is reported as failed.
