Simulated: 3 workers, each with its own GPU; 10 seeds of 200 requests.

### 2.0 requests/sec, 0% of output lengths unpredictable

| Policy | Median first token (s) | p95 first token (s) | p95 total (s) | p99 total (s) | p95 total against least connections |
|---|---|---|---|---|---|
| round-robin | 0.16 | 0.43 | 12.8 | 15.5 | +8% ± 5 |
| least-connections | 0.16 | 0.44 | 11.9 | 13.8 | +0% ± 0 |
| least-queue | 0.16 | 0.43 | 12.0 | 13.9 | +1% ± 2 |
| load-aware | 0.16 | 0.45 | 11.9 | 13.8 | -0% ± 3 |
| oracle | 0.16 | 0.45 | 11.7 | 13.7 | -1% ± 2 |

### 3.0 requests/sec, 0% of output lengths unpredictable

| Policy | Median first token (s) | p95 first token (s) | p95 total (s) | p99 total (s) | p95 total against least connections |
|---|---|---|---|---|---|
| round-robin | 0.18 | 0.68 | 15.3 | 19.0 | +7% ± 4 |
| least-connections | 0.17 | 0.49 | 14.4 | 17.0 | +0% ± 0 |
| least-queue | 0.17 | 0.48 | 14.4 | 16.9 | +0% ± 1 |
| load-aware | 0.18 | 0.56 | 14.1 | 16.8 | -2% ± 3 |
| oracle | 0.19 | 0.69 | 14.0 | 16.5 | -3% ± 3 |

### 4.0 requests/sec, 0% of output lengths unpredictable

| Policy | Median first token (s) | p95 first token (s) | p95 total (s) | p99 total (s) | p95 total against least connections |
|---|---|---|---|---|---|
| round-robin | 0.27 | 4.12 | 18.5 | 22.7 | +9% ± 4 |
| least-connections | 0.26 | 1.60 | 17.1 | 20.2 | +0% ± 0 |
| least-queue | 0.26 | 1.56 | 17.1 | 20.1 | +0% ± 3 |
| load-aware | 0.26 | 1.96 | 16.9 | 20.1 | -1% ± 2 |
| oracle | 0.30 | 2.17 | 16.9 | 20.2 | -1% ± 4 |

### 2.0 requests/sec, 50% of output lengths unpredictable

| Policy | Median first token (s) | p95 first token (s) | p95 total (s) | p99 total (s) | p95 total against least connections |
|---|---|---|---|---|---|
| round-robin | 0.15 | 0.43 | 12.1 | 14.6 | +7% ± 4 |
| least-connections | 0.15 | 0.44 | 11.3 | 13.2 | +0% ± 0 |
| least-queue | 0.15 | 0.44 | 11.3 | 13.1 | -0% ± 0 |
| load-aware | 0.15 | 0.44 | 11.3 | 13.2 | -0% ± 3 |
| oracle | 0.16 | 0.45 | 11.0 | 13.0 | -2% ± 3 |

### 3.0 requests/sec, 50% of output lengths unpredictable

| Policy | Median first token (s) | p95 first token (s) | p95 total (s) | p99 total (s) | p95 total against least connections |
|---|---|---|---|---|---|
| round-robin | 0.17 | 0.62 | 14.6 | 17.3 | +8% ± 6 |
| least-connections | 0.17 | 0.47 | 13.6 | 15.9 | +0% ± 0 |
| least-queue | 0.17 | 0.47 | 13.4 | 15.8 | -1% ± 2 |
| load-aware | 0.17 | 0.58 | 13.6 | 16.1 | +1% ± 3 |
| oracle | 0.18 | 0.55 | 13.2 | 15.6 | -3% ± 3 |

### 4.0 requests/sec, 50% of output lengths unpredictable

| Policy | Median first token (s) | p95 first token (s) | p95 total (s) | p99 total (s) | p95 total against least connections |
|---|---|---|---|---|---|
| round-robin | 0.24 | 3.83 | 17.6 | 21.0 | +10% ± 9 |
| least-connections | 0.23 | 1.04 | 16.1 | 19.1 | +0% ± 0 |
| least-queue | 0.24 | 1.06 | 16.4 | 19.0 | +2% ± 3 |
| load-aware | 0.23 | 1.96 | 16.4 | 19.4 | +2% ± 4 |
| oracle | 0.26 | 1.36 | 16.0 | 18.9 | -1% ± 3 |

