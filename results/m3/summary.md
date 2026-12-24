Mean ± standard deviation over 5 seeds, 30 requests each, mixed lengths.

### 0.5 requests/sec

| Method | Median first token (s) | p95 first token (s) | p95 total (s) | Median between tokens (ms) | Output tokens/s | Failed |
|---|---|---|---|---|---|---|
| one-at-a-time | 7.60 ± 3.88 | 20.46 ± 9.16 | 21.5 ± 9.2 | 40 ± 0 | 19.4 ± 1.2 | 0 |
| static | 7.29 ± 1.21 | 12.18 ± 0.73 | 19.5 ± 2.5 | 59 ± 8 | 21.5 ± 2.9 | 0 |
| dynamic | 3.16 ± 1.04 | 10.40 ± 2.12 | 15.2 ± 3.8 | 48 ± 3 | 22.3 ± 2.8 | 0 |
| continuous | 0.31 ± 0.03 | 0.79 ± 0.17 | 12.2 ± 1.9 | 49 ± 1 | 24.0 ± 4.1 | 0 |

### 1.0 requests/sec

| Method | Median first token (s) | p95 first token (s) | p95 total (s) | Median between tokens (ms) | Output tokens/s | Failed |
|---|---|---|---|---|---|---|
| one-at-a-time | 15.24 ± 4.39 | 36.35 ± 8.93 | 37.7 ± 9.0 | 40 ± 0 | 23.2 ± 0.3 | 0 |
| static | 6.84 ± 1.99 | 13.63 ± 2.28 | 19.3 ± 3.2 | 66 ± 7 | 34.0 ± 3.0 | 0 |
| dynamic | 6.17 ± 1.06 | 13.43 ± 2.76 | 18.6 ± 3.1 | 58 ± 6 | 34.7 ± 2.6 | 0 |
| continuous | 0.18 ± 0.01 | 0.53 ± 0.06 | 12.9 ± 2.2 | 57 ± 5 | 41.2 ± 4.8 | 0 |

### 2.0 requests/sec

| Method | Median first token (s) | p95 first token (s) | p95 total (s) | Median between tokens (ms) | Output tokens/s | Failed |
|---|---|---|---|---|---|---|
| one-at-a-time | 21.39 ± 6.18 | 51.05 ± 7.26 | 52.2 ± 7.2 | 40 ± 0 | 23.7 ± 0.2 | 0 |
| static | 9.45 ± 4.09 | 19.80 ± 3.44 | 23.9 ± 4.2 | 64 ± 6 | 39.3 ± 2.7 | 0 |
| dynamic | 10.78 ± 3.12 | 19.67 ± 3.56 | 26.3 ± 3.9 | 60 ± 7 | 38.7 ± 3.5 | 0 |
| continuous | 0.31 ± 0.10 | 1.39 ± 0.69 | 17.9 ± 2.8 | 89 ± 5 | 57.5 ± 4.0 | 0 |
