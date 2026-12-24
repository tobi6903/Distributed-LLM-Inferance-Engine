Changes are cache-aware (slack 2) against least connections with the same caches, paired by seed, with 95% intervals. Negative is better.

| Opening | Openings | Req/s | Workers | Popularity | Median first token | p95 total | p95 total against ignoring load |
|---|---|---|---|---|---|---|---|
| 400 | 16 | 2.0 | 3 | skewed | -41% ± 6 | -7% ± 2 | -14% ± 6 |
| 400 | 16 | 3.0 | 3 | skewed | -37% ± 11 | -14% ± 2 | -14% ± 9 |
| 400 | 32 | 2.0 | 3 | skewed | -16% ± 6 | -7% ± 2 | -6% ± 4 |
| 400 | 32 | 3.0 | 3 | skewed | -27% ± 15 | -12% ± 2 | -5% ± 9 |
| 800 | 16 | 2.0 | 3 | skewed | -54% ± 5 | -21% ± 4 | -13% ± 8 |
| 800 | 16 | 3.0 | 3 | skewed | -61% ± 13 | -21% ± 3 | -9% ± 12 |
| 800 | 32 | 2.0 | 3 | skewed | -26% ± 11 | -19% ± 3 | -2% ± 6 |
| 800 | 32 | 3.0 | 3 | skewed | -50% ± 12 | -18% ± 3 | +3% ± 3 |
| 600 | 16 | 2.5 | 3 | equal | -44% ± 17 | -24% ± 3 | +6% ± 2 |
| 600 | 16 | 4.0 | 5 | skewed | -56% ± 2 | -21% ± 3 | -28% ± 11 |

- **H1 held:** better on both measures in 10 of 10 settings; at least 10% better on one in 10.
- **H2 FAILED:** worst case against ignoring load: +6%.
- **H3 held:** larger p95 gain with the longer opening in 4 of 4 pairs.
