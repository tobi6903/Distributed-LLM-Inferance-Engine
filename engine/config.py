import json
from dataclasses import dataclass, fields
from pathlib import Path

DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "qwen2.5-0.5b-instruct"


@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int
    hidden_size: int
    intermediate_size: int
    num_hidden_layers: int
    num_attention_heads: int
    num_key_value_heads: int
    rms_norm_eps: float
    rope_theta: float
    max_position_embeddings: int

    @property
    def head_dim(self) -> int:
        return self.hidden_size // self.num_attention_heads

    @classmethod
    def load(cls, model_dir: Path) -> "ModelConfig":
        raw = json.loads((Path(model_dir) / "config.json").read_text())
        return cls(**{f.name: raw[f.name] for f in fields(cls)})
