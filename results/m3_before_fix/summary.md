Mean ± standard deviation over 5 seeds, 30 requests each, mixed lengths.

### 0.25 requests/sec

| Method | Median first token (s) | p95 first token (s) | p95 total (s) | Median between tokens (ms) | Output tokens/s | Failed |
|---|---|---|---|---|---|---|
| one-at-a-time | 1.53 ± 0.96 | 13.47 ± 5.87 | 15.8 ± 4.9 | 41 ± 3 | 12.0 ± 1.9 | 0 |
| static | 9.02 ± 1.49 | 15.26 ± 4.67 | 27.0 ± 5.4 | 108 ± 30 | 11.3 ± 1.9 | 0 |
| dynamic | 1.30 ± 0.58 | 11.44 ± 3.85 | 15.7 ± 4.5 | 51 ± 6 | 12.0 ± 1.9 | 0 |
| continuous | 0.39 ± 0.07 | 1.14 ± 0.27 | 19.7 ± 6.5 | 75 ± 19 | 12.1 ± 2.1 | 0 |

### 0.5 requests/sec

| Method | Median first token (s) | p95 first token (s) | p95 total (s) | Median between tokens (ms) | Output tokens/s | Failed |
|---|---|---|---|---|---|---|
| one-at-a-time | 8.27 ± 4.53 | 24.40 ± 10.83 | 25.6 ± 10.8 | 41 ± 2 | 18.5 ± 0.8 | 0 |
| static | 9.95 ± 4.29 | 21.21 ± 8.08 | 37.7 ± 13.1 | 205 ± 33 | 17.2 ± 1.8 | 0 |
| dynamic | 4.54 ± 1.99 | 17.01 ± 10.01 | 26.9 ± 13.7 | 83 ± 39 | 19.1 ± 0.9 | 0 |
| continuous | 0.36 ± 0.11 | 1.15 ± 0.32 | 35.5 ± 12.5 | 169 ± 68 | 18.7 ± 1.1 | 0 |

### 1.0 requests/sec

| Method | Median first token (s) | p95 first token (s) | p95 total (s) | Median between tokens (ms) | Output tokens/s | Failed |
|---|---|---|---|---|---|---|
| one-at-a-time | 19.24 ± 8.22 | 47.43 ± 15.00 | 48.8 ± 14.9 | 42 ± 4 | 20.2 ± 1.4 | 0 |
| static | 24.52 ± 18.33 | 43.95 ± 14.29 | 59.2 ± 28.3 | 225 ± 49 | 18.9 ± 3.3 | 0 |
| dynamic | 14.97 ± 9.69 | 34.23 ± 12.40 | 48.6 ± 16.1 | 200 ± 59 | 21.3 ± 2.5 | 0 |
| continuous | 2.01 ± 3.18 | 11.77 ± 8.46 | 57.0 ± 13.4 | 306 ± 71 | 21.6 ± 2.3 | 0 |
