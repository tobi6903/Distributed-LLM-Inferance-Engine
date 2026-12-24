import torch

from engine.sampling import SamplingParams, filter_logits, sample


def test_greedy_picks_largest():
    assert sample(torch.tensor([0.1, 3.0, 1.0]), SamplingParams()) == 1


def test_top_k_keeps_k_tokens():
    probs = filter_logits(torch.tensor([1.0, 4.0, 3.0, 2.0]), SamplingParams(temperature=1.0, top_k=2))
    assert (probs > 0).tolist() == [False, True, True, False]


def test_top_p_keeps_smallest_covering_set():
    logits = torch.tensor([0.5, 0.3, 0.15, 0.05]).log()
    probs = filter_logits(logits, SamplingParams(temperature=1.0, top_p=0.7))
    assert (probs > 0).tolist() == [True, True, False, False]
    assert torch.isclose(probs.sum(), torch.tensor(1.0))
