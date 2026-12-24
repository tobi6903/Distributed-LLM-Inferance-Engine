"""Stores the layers' matrices in 8 or 4 bits to save memory.

Weights are expanded back to 16/32-bit just before each multiply, because
Apple's GPU has no fast integer matrix multiply here. So this saves memory, not
time. The embedding table, which is also the output layer, is left alone.
"""
import torch
import torch.nn.functional as F
from torch import nn

GROUP = 64  # 4-bit: one scale per 64 neighbouring weights


class QuantLinear(nn.Module):
    def __init__(self, linear: nn.Linear, bits: int):
        super().__init__()
        if bits not in (4, 8):
            raise ValueError("bits must be 4 or 8")
        self.bits, self.bias = bits, linear.bias
        w = linear.weight.detach().float()
        self.shape, self.dtype = w.shape, linear.weight.dtype
        if bits == 8:  # one scale per output
            scale = w.abs().amax(1, keepdim=True).clamp_min(1e-8) / 127
            packed = (w / scale).round().to(torch.int8)
        else:
            groups = w.reshape(w.shape[0], -1, GROUP)
            scale = groups.abs().amax(2, keepdim=True).clamp_min(1e-8) / 7
            values = ((groups / scale).round() + 8).to(torch.uint8).reshape(w.shape[0], -1)
            packed = values[:, 0::2] | (values[:, 1::2] << 4)  # two weights per byte
        self.register_buffer("packed", packed)
        self.register_buffer("scale", scale.to(self.dtype))

    def weight(self) -> torch.Tensor:
        if self.bits == 8:
            return self.packed.to(self.dtype) * self.scale
        # The second "& 15" matters: on Apple's GPU, >> on unsigned bytes copies the top bit down.
        values = torch.stack([self.packed & 15, (self.packed >> 4) & 15], dim=-1)
        values = values.reshape(self.shape[0], -1, GROUP).to(self.dtype) - 8
        return (values * self.scale).reshape(self.shape)

    def forward(self, x):
        return F.linear(x, self.weight(), self.bias)


def quantize(model: nn.Module, bits: int) -> nn.Module:
    """Replace every linear layer of `model`, in place."""
    for name, child in model.named_children():
        if isinstance(child, nn.Linear):
            setattr(model, name, QuantLinear(child, bits))
        else:
            quantize(child, bits)
    return model


def weight_bytes(model: nn.Module) -> int:
    return sum(t.numel() * t.element_size() for t in [*model.parameters(), *model.buffers()])
