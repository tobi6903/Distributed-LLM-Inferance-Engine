Cache-aware (limit 2) against least connections with the same caches, paired by seed, 95% intervals. Negative is faster.

| Changed | Value | Hits, ordinary | Hits, cache-aware | Median first token | p95 total |
|---|---|---|---|---|---|
| openings kept per worker | 2 | 24% | 49% | -39% ± 20 | -17% ± 3 |
| openings kept per worker | 4 | 44% | 70% | -40% ± 11 | -18% ± 1 |
| openings kept per worker | 8 | 68% | 89% | -41% ± 7 | -13% ± 3 |
| openings kept per worker | 16 | 85% | 90% | -3% ± 3 | -2% ± 2 |
| prompt reading cost | 1 | 44% | 70% | -40% ± 11 | -18% ± 1 |
| prompt reading cost | 0.3 | 43% | 72% | -27% ± 2 | -5% ± 2 |
| prompt reading cost | 0.1 | 42% | 73% | -8% ± 1 | -1% ± 1 |
| workers | 2 | 44% | 61% | -38% ± 18 | -14% ± 2 |
| workers | 3 | 44% | 70% | -40% ± 11 | -18% ± 1 |
| workers | 5 | 43% | 83% | -55% ± 3 | -23% ± 2 |
| requests/sec (3 workers) | 1.5 | 43% | 76% | -59% ± 2 | -7% ± 2 |
| requests/sec (3 workers) | 2.5 | 44% | 70% | -40% ± 11 | -18% ± 1 |
| requests/sec (3 workers) | 3.5 | 43% | 71% | -49% ± 12 | -19% ± 3 |
| opening length, tokens | 150 | 42% | 74% | -21% ± 2 | -2% ± 2 |
| opening length, tokens | 600 | 44% | 70% | -40% ± 11 | -18% ± 1 |
| opening length, tokens | 1200 | 43% | 73% | -63% ± 12 | -25% ± 2 |
| number of openings | 4 | 96% | 96% | +2% ± 2 | +2% ± 2 |
| number of openings | 16 | 44% | 70% | -40% ± 11 | -18% ± 1 |
| number of openings | 64 | 22% | 43% | -36% ± 20 | -14% ± 2 |
| popularity skew | 0 | 24% | 61% | -46% ± 19 | -24% ± 2 |
| popularity skew | 1 | 44% | 70% | -40% ± 11 | -18% ± 1 |
| popularity skew | 2 | 80% | 90% | -10% ± 5 | -5% ± 2 |
| GPU-like setting | - | 70% | 77% | -0% ± 2 | +0% ± 1 |

- **P1 held:** 16 kept -2%, 4 kept -18%.
- **P2 held:** -1%.
- **P3 held:** 2 workers -14%, 5 workers -23%.
- **P4 held:** -2% / -18% / -25%.
- **P5 held:** +0%.
