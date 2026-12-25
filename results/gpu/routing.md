2 workers, Tesla T4, one worker finishes 2.61 requests/sec. Changes are paired by seed, 95% intervals.

| Load | Policy | Median first token (s) | p95 total (s) | Prompt tokens reused | Failed | First token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|---|
| 0.6 | least-connections | 0.11 | 8.9 | 49% | 0 | +0% ± 0 | +0% ± 0 |
| 0.6 | cache-aware | 0.11 | 9.0 | 61% | 0 | -2% ± 5 | +0% ± 2 |
| 0.6 | cache-aware-adaptive | 0.11 | 9.0 | 63% | 0 | -3% ± 4 | +1% ± 4 |
| 0.85 | least-connections | 0.13 | 10.3 | 49% | 0 | +0% ± 0 | +0% ± 0 |
| 0.85 | cache-aware | 0.13 | 10.2 | 60% | 0 | -2% ± 8 | -1% ± 3 |
| 0.85 | cache-aware-adaptive | 0.13 | 10.4 | 63% | 0 | +0% ± 7 | +0% ± 2 |

- **G1 held:** first-token change at each load: ['-2%', '-2%'].
- **G2 held:** worst p95 total change: +0%.
- **G3 FAILED:** p95 total change at the higher load: -1%.
- **G4 held:** adaptive against fixed, worst p95 total: +1%.
