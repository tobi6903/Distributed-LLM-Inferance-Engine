`adaptive base 2 cap 8`, p95 total time and median first token, paired by seed, 95% intervals. Negative is better.

| Opening | Openings | Req/s | Workers | Skew | p95 vs fixed | p95 vs ignore load | First token vs fixed |
|---|---|---|---|---|---|---|---|
| 300 | 12 | 2.5 | 3 | 0.0 | +3% ± 4 | -1% ± 4 | -13% ± 5 |
| 300 | 12 | 2.5 | 3 | 0.7 | +2% ± 3 | -13% ± 9 | -9% ± 4 |
| 300 | 12 | 2.5 | 3 | 1.3 | +1% ± 2 | -26% ± 7 | -3% ± 3 |
| 300 | 48 | 2.5 | 3 | 0.0 | -1% ± 2 | +0% ± 0 | -0% ± 1 |
| 300 | 48 | 2.5 | 3 | 0.7 | -1% ± 1 | -0% ± 1 | -1% ± 1 |
| 300 | 48 | 2.5 | 3 | 1.3 | -0% ± 2 | -13% ± 7 | -6% ± 4 |
| 700 | 12 | 2.5 | 3 | 0.0 | -7% ± 3 | -2% ± 4 | -32% ± 10 |
| 700 | 12 | 2.5 | 3 | 0.7 | -3% ± 3 | -11% ± 10 | -23% ± 11 |
| 700 | 12 | 2.5 | 3 | 1.3 | -2% ± 2 | -29% ± 9 | -7% ± 5 |
| 700 | 48 | 2.5 | 3 | 0.0 | +0% ± 2 | +0% ± 0 | -1% ± 15 |
| 700 | 48 | 2.5 | 3 | 0.7 | -3% ± 3 | +1% ± 2 | -2% ± 10 |
| 700 | 48 | 2.5 | 3 | 1.3 | -3% ± 2 | -6% ± 4 | -11% ± 7 |
| 700 | 12 | 4.0 | 5 | 0.0 | +0% ± 3 | -23% ± 8 | -4% ± 2 |
| 700 | 12 | 4.0 | 5 | 1.3 | -0% ± 3 | -53% ± 10 | -3% ± 2 |

- **H4 FAILED:** worst case against the fixed limit: +3%.
- **H5 held:** worst case against ignoring load: +1%.
- **H6 FAILED:** at least 3% better than the fixed limit with equal demand in 1 of 5 settings.
