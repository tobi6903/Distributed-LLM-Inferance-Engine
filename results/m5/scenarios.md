Simulated: 3 workers; 50% of output lengths unpredictable; 10 seeds of 200 requests.

### baseline, 3.0 requests/sec

| Policy | p95 first token (s) | p95 total (s) | p95 total against least connections |
|---|---|---|---|
| round-robin | 0.62 | 14.6 | +8% ± 6 |
| least-connections | 0.47 | 13.6 | +0% ± 0 |
| least-queue | 0.47 | 13.4 | -1% ± 2 |
| load-aware | 0.58 | 13.6 | +1% ± 3 |
| oracle | 0.55 | 13.2 | -3% ± 3 |

### one worker 3x slower, 2.0 requests/sec

| Policy | p95 first token (s) | p95 total (s) | p95 total against least connections |
|---|---|---|---|
| round-robin | 19.05 | 43.7 | +206% ± 151 |
| least-connections | 0.67 | 14.1 | +0% ± 0 |
| least-queue | 0.64 | 14.3 | +1% ± 6 |
| load-aware | 0.59 | 14.2 | +1% ± 6 |
| oracle | 0.84 | 13.7 | -3% ± 7 |

### small KV cache (2048 tokens), 3.0 requests/sec

| Policy | p95 first token (s) | p95 total (s) | p95 total against least connections |
|---|---|---|---|
| round-robin | 4.28 | 14.6 | +7% ± 9 |
| least-connections | 1.05 | 13.7 | +0% ± 0 |
| least-queue | 0.85 | 13.3 | -2% ± 4 |
| load-aware | 1.06 | 13.8 | +1% ± 4 |
| oracle | 0.82 | 13.4 | -2% ± 2 |

### batch limit 2, 1.5 requests/sec

| Policy | p95 first token (s) | p95 total (s) | p95 total against least connections |
|---|---|---|---|
| round-robin | 7.10 | 12.2 | +16% ± 10 |
| least-connections | 2.62 | 10.5 | +0% ± 0 |
| least-queue | 2.38 | 10.5 | +0% ± 1 |
| load-aware | 4.04 | 10.8 | +3% ± 3 |
| oracle | 3.00 | 10.5 | +0% ± 3 |

