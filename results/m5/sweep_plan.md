# Ordinary against cache-aware routing, one factor at a time: written before the run (2026-12-26 10:25)

**Why:** to see what makes the gain shrink, after two real GPUs showed none.
**Base setting:** 3 workers, each keeping 4 openings; 16 openings of 600 tokens, popularity skew 1; 2.5 requests/sec
(scaled with the number of workers); full reading cost. Seeds 400-409, 300 requests.

## Predictions (p95 total time, cache-aware against least connections)
- **P1:** with room for 16 openings per worker, the gain is less than half the gain with 4.
- **P2:** with prompt reading 10 times faster, the change is within 3% of zero.
- **P3:** the gain is smaller with 2 workers than with 5.
- **P4:** the gain grows with opening length (150, 600, 1200 tokens).
- **P5:** in a GPU-like setting (2 workers, 16 openings kept, 32 openings, reading 10 times faster, router
  remembering 8), the change is within 3% of zero.

The GPU-like setting is only a sketch: decoding speed is still the Apple M1's.
