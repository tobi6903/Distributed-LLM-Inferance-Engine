from bench.loadgen import Result, make_specs, percentile, summarize


def test_same_seed_gives_same_load():
    assert make_specs(20, 2.0, "mixed", 1) == make_specs(20, 2.0, "mixed", 1)
    assert make_specs(20, 2.0, "mixed", 1) != make_specs(20, 2.0, "mixed", 2)


def test_percentile_nearest_rank():
    values = list(range(1, 101))
    assert (percentile(values, 50), percentile(values, 95), percentile(values, 99)) == (50, 95, 99)
    assert percentile([], 50) is None


def test_summary_excludes_failures():
    results = [Result("short", "ok", ttft=1.0, total=3.0, tokens=5), Result("short", "http_429")]
    s = summarize(results, 10.0)
    assert s["completed"] == 1 and s["errors"] == {"http_429": 1}
    assert s["inter_token_s"]["p50"] == 0.5 and s["output_tokens_per_s"] == 0.5


def test_mixed_load_has_the_stated_share_of_long_requests():
    for seed in range(20):
        specs = make_specs(20, 1.0, "mixed", seed)
        assert sum(s.kind == "long" for s in specs) == 4
