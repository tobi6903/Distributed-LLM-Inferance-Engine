# Adaptive load limit: written before the test was run (2026-12-24 16:19)

**Rule:** limit = 2 / (opening's share of the last 100 requests x workers), kept between 2 and 8.
**Chosen on:** 18 settings with seeds 0-9 ([adaptive_develop.md](adaptive_develop.md)). Not changed after this.
**Test:** seeds 200-209, 300 requests; 3 workers with openings of 300 and 700 tokens x 12 and 48 openings x
popularity skew 0, 0.7 and 1.3 at 2.5 requests/sec; plus 5 workers at 4.0 requests/sec (skew 0 and 1.3).

## Predictions (p95 total time)
- **H4:** never more than 2% worse than the fixed limit of 2, in any setting.
- **H5:** never more than 2% worse than ignoring load, in any setting.
- **H6:** at least 3% better than the fixed limit in every setting with equally popular openings.
