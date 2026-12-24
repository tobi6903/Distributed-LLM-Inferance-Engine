Simulated: 3 workers, each keeping 4 openings; 10 seeds of 300 requests; mixed lengths after the opening. Changes are against cache + least connections, paired by seed.

### 200-token openings, 8 of them, 1.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 0.28 | 0.59 | 12.8 | +39% ± 6 | +5% ± 2 |
| cache, round robin | 64% | 0.20 | 0.49 | 13.4 | -3% ± 3 | +9% ± 5 |
| cache, least connections (reference) | 64% | 0.20 | 0.49 | 12.2 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 89% | 0.16 | 0.46 | 12.2 | -20% ± 4 | -0% ± 2 |
| cache-aware, slack 2 | 94% | 0.16 | 0.45 | 12.2 | -21% ± 3 | +0% ± 2 |
| cache-aware, slack 4 | 96% | 0.16 | 0.46 | 12.7 | -19% ± 4 | +4% ± 3 |
| cache-aware, slack 8 | 97% | 0.17 | 0.48 | 13.6 | -17% ± 4 | +11% ± 5 |
| cache-aware, ignore load | 97% | 0.17 | 0.72 | 14.1 | -16% ± 3 | +15% ± 8 |

### 200-token openings, 8 of them, 2.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 0.32 | 0.77 | 18.3 | +24% ± 11 | +14% ± 4 |
| cache, round robin | 64% | 0.24 | 1.01 | 17.6 | -8% ± 8 | +10% ± 3 |
| cache, least connections (reference) | 64% | 0.26 | 0.58 | 16.1 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 85% | 0.20 | 0.53 | 15.6 | -23% ± 6 | -3% ± 3 |
| cache-aware, slack 2 | 92% | 0.19 | 0.50 | 15.6 | -26% ± 6 | -3% ± 2 |
| cache-aware, slack 4 | 94% | 0.19 | 0.52 | 15.8 | -25% ± 6 | -2% ± 4 |
| cache-aware, slack 8 | 96% | 0.20 | 0.76 | 17.4 | -23% ± 8 | +8% ± 6 |
| cache-aware, ignore load | 97% | 0.23 | 6.18 | 20.2 | -9% ± 19 | +25% ± 17 |

### 200-token openings, 64 of them, 1.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 0.28 | 0.59 | 12.8 | +4% ± 1 | +2% ± 1 |
| cache, round robin | 23% | 0.27 | 0.55 | 13.9 | +1% ± 1 | +10% ± 5 |
| cache, least connections (reference) | 23% | 0.27 | 0.56 | 12.6 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 42% | 0.24 | 0.54 | 12.6 | -13% ± 8 | -0% ± 2 |
| cache-aware, slack 2 | 46% | 0.23 | 0.54 | 12.7 | -16% ± 6 | +1% ± 2 |
| cache-aware, slack 4 | 49% | 0.23 | 0.54 | 12.9 | -17% ± 6 | +2% ± 3 |
| cache-aware, slack 8 | 49% | 0.23 | 0.54 | 13.0 | -17% ± 5 | +3% ± 2 |
| cache-aware, ignore load | 49% | 0.23 | 0.54 | 13.0 | -17% ± 5 | +3% ± 2 |

### 200-token openings, 64 of them, 2.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 0.32 | 0.77 | 18.3 | +5% ± 1 | +5% ± 2 |
| cache, round robin | 23% | 0.30 | 1.27 | 18.9 | -0% ± 1 | +8% ± 3 |
| cache, least connections (reference) | 23% | 0.30 | 0.70 | 17.5 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 40% | 0.29 | 0.66 | 17.0 | -3% ± 2 | -3% ± 2 |
| cache-aware, slack 2 | 44% | 0.29 | 0.64 | 16.8 | -4% ± 2 | -4% ± 2 |
| cache-aware, slack 4 | 48% | 0.29 | 0.70 | 17.0 | -5% ± 2 | -2% ± 4 |
| cache-aware, slack 8 | 49% | 0.29 | 0.81 | 17.2 | -5% ± 2 | -1% ± 4 |
| cache-aware, ignore load | 49% | 0.29 | 0.87 | 17.3 | -5% ± 2 | -1% ± 5 |

### 1000-token openings, 8 of them, 1.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 0.94 | 2.69 | 33.9 | +174% ± 34 | +68% ± 17 |
| cache, round robin | 64% | 0.32 | 1.44 | 23.1 | -6% ± 11 | +16% ± 6 |
| cache, least connections (reference) | 64% | 0.34 | 1.11 | 20.0 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 87% | 0.20 | 0.86 | 18.0 | -41% ± 7 | -10% ± 4 |
| cache-aware, slack 2 | 92% | 0.19 | 0.78 | 17.6 | -43% ± 7 | -12% ± 5 |
| cache-aware, slack 4 | 95% | 0.19 | 0.68 | 18.4 | -43% ± 8 | -7% ± 6 |
| cache-aware, slack 8 | 97% | 0.21 | 0.70 | 20.6 | -39% ± 9 | +4% ± 8 |
| cache-aware, ignore load | 97% | 0.23 | 4.18 | 23.6 | -32% ± 11 | +18% ± 14 |

### 1000-token openings, 8 of them, 2.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 15.74 | 44.27 | 69.8 | +786% ± 635 | +72% ± 14 |
| cache, round robin | 64% | 3.32 | 17.73 | 42.0 | +7% ± 28 | +3% ± 6 |
| cache, least connections (reference) | 64% | 2.87 | 12.98 | 40.9 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 84% | 1.00 | 6.17 | 32.3 | -61% ± 15 | -21% ± 3 |
| cache-aware, slack 2 | 90% | 0.76 | 4.80 | 30.2 | -70% ± 11 | -26% ± 4 |
| cache-aware, slack 4 | 94% | 0.50 | 4.39 | 29.5 | -76% ± 10 | -28% ± 3 |
| cache-aware, slack 8 | 95% | 0.68 | 5.79 | 30.5 | -72% ± 9 | -25% ± 4 |
| cache-aware, ignore load | 97% | 0.68 | 22.17 | 38.9 | -69% ± 17 | -6% ± 16 |

### 1000-token openings, 64 of them, 1.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 0.94 | 2.69 | 33.9 | +13% ± 9 | +24% ± 7 |
| cache, round robin | 24% | 0.82 | 2.59 | 31.4 | -1% ± 1 | +15% ± 5 |
| cache, least connections (reference) | 23% | 0.83 | 1.92 | 27.3 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 41% | 0.78 | 1.50 | 23.8 | -6% ± 3 | -13% ± 3 |
| cache-aware, slack 2 | 44% | 0.76 | 1.43 | 23.4 | -8% ± 3 | -14% ± 4 |
| cache-aware, slack 4 | 48% | 0.73 | 1.48 | 23.3 | -12% ± 8 | -14% ± 4 |
| cache-aware, slack 8 | 49% | 0.72 | 1.48 | 24.0 | -14% ± 8 | -12% ± 5 |
| cache-aware, ignore load | 49% | 0.72 | 1.48 | 24.0 | -14% ± 8 | -12% ± 5 |

### 1000-token openings, 64 of them, 2.5 requests/sec

| Routing | Hit rate | Median first token (s) | p95 first token (s) | p95 total (s) | Median first token vs reference | p95 total vs reference |
|---|---|---|---|---|---|---|
| no prefix cache, least connections | 0% | 15.74 | 44.27 | 69.8 | +87% ± 59 | +21% ± 4 |
| cache, round robin | 24% | 10.78 | 36.27 | 59.2 | +28% ± 66 | +2% ± 4 |
| cache, least connections (reference) | 23% | 9.96 | 33.56 | 57.9 | +0% ± 0 | +0% ± 0 |
| cache-aware, slack 1 | 41% | 6.87 | 23.37 | 50.4 | -37% ± 17 | -13% ± 3 |
| cache-aware, slack 2 | 44% | 5.63 | 21.55 | 49.2 | -47% ± 15 | -15% ± 4 |
| cache-aware, slack 4 | 48% | 5.67 | 21.31 | 46.9 | -47% ± 19 | -19% ± 6 |
| cache-aware, slack 8 | 49% | 5.20 | 21.45 | 46.5 | -48% ± 22 | -20% ± 5 |
| cache-aware, ignore load | 49% | 5.53 | 20.90 | 46.7 | -43% ± 29 | -19% ± 6 |
