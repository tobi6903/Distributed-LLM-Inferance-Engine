# Routing on two real GPUs: written before any GPU run (2026-12-24 22:58)

**Question:** do the simulated routing gains appear on real hardware?
**Setup:** 2 workers, each on its own NVIDIA GPU (Kaggle T4 x2), one gateway, same machine. Prefix cache on.
**Workload:** 200 requests, mixed lengths, after one of 32 openings of about 600 tokens (popularity skew 1.0).
**Load:** first one worker's capacity C (requests/sec) is measured with 40 requests sent at once. Arrival rates are
then 0.6 and 0.85 x 2 x C. These fractions are fixed here.
**Runs:** 5 seeds, a fresh cluster for every run, the three policies taking turns.
**Policies:** least-connections (reference), cache-aware (slack 2), cache-aware-adaptive.

## Predictions (mean of paired changes against the reference)
- **G1:** cache-aware has lower median first-token time at both loads.
- **G2:** cache-aware is never more than 5% worse in p95 total time.
- **G3:** cache-aware is at least 5% better in p95 total time at the higher load.
- **G4:** the adaptive limit is never more than 5% worse than the fixed limit in p95 total time.

A run with failed requests is reported, not hidden. These GPUs may read a 600-token opening so fast that
caching matters little, so any of these may fail. This tests two workers, not the three that were simulated.

**Correction, added after the run:** the openings were about 800 tokens, not 600 as estimated above. The test code did not change.
