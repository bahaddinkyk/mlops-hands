"""GPU / MIG kapasite planlama hesaplayicisi (G3).

LLM bellek ihtiyaci = agirliklar + KV cache + calisma payi
  agirliklar = parametre * bayt (FP16=2, INT8=1, INT4=0.5)
  KV cache   = 2 (K ve V) * katman * kv_head * head_dim * bayt * (eszamanli istek * baglam uzunlugu)

Kullanim:
  python src/gpu_capacity.py                         # hazir modeller icin tablo
  python src/gpu_capacity.py --params 7 --layers 32 --kv-heads 8 --head-dim 128 --ctx 4096 --conc 8
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass

BYTES = {"fp16": 2.0, "bf16": 2.0, "int8": 1.0, "int4": 0.5}

# NVIDIA MIG profilleri (GB). A100 80GB ve H100 80GB: en fazla 7 dilim.
MIG = {
    "A100-80GB": {"1g.10gb": 10, "2g.20gb": 20, "3g.40gb": 40, "4g.40gb": 40, "7g.80gb": 80},
    "H100-80GB": {"1g.10gb": 10, "1g.20gb": 20, "2g.20gb": 20, "3g.40gb": 40, "4g.40gb": 40, "7g.80gb": 80},
}


@dataclass
class Model:
    name: str
    params_b: float      # milyar parametre
    layers: int
    kv_heads: int
    head_dim: int


PRESETS = [
    Model("Qwen2.5-0.5B", 0.5, 24, 2, 64),
    Model("Llama-3.1-8B", 8.0, 32, 8, 128),
    Model("Mistral-7B", 7.2, 32, 8, 128),
    Model("Llama-3.1-70B", 70.0, 80, 8, 128),
]


def weights_gb(m: Model, dtype: str) -> float:
    return m.params_b * 1e9 * BYTES[dtype] / 1e9


def kv_cache_gb(m: Model, ctx: int, concurrency: int, kv_dtype: str = "fp16") -> float:
    per_token = 2 * m.layers * m.kv_heads * m.head_dim * BYTES[kv_dtype]
    return per_token * ctx * concurrency / 1e9


def total_gb(m: Model, dtype: str, ctx: int, concurrency: int, overhead: float = 0.10) -> float:
    """Calisma payi: CUDA context, aktivasyonlar, parcalanma (~%10)."""
    return (weights_gb(m, dtype) + kv_cache_gb(m, ctx, concurrency)) * (1 + overhead)


def smallest_mig(need_gb: float, gpu: str = "A100-80GB") -> str | None:
    fits = sorted((gb, name) for name, gb in MIG[gpu].items() if gb >= need_gb)
    return fits[0][1] if fits else None


def table(ctx: int = 4096, concurrency: int = 8) -> str:
    head = f"{'model':16} {'dtype':5} {'agirlik':>8} {'KV':>6} {'toplam':>7}  A100 MIG"
    lines = [f"baglam={ctx} token, eszamanli istek={concurrency}", head, "-" * len(head)]
    for m in PRESETS:
        for dt in ("fp16", "int8", "int4"):
            need = total_gb(m, dt, ctx, concurrency)
            mig = smallest_mig(need) or f"{need / 80:.1f}x tam GPU (tensor parallel)"
            lines.append(f"{m.name:16} {dt:5} {weights_gb(m, dt):8.1f} {kv_cache_gb(m, ctx, concurrency):6.1f}"
                         f" {need:7.1f}  {mig}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", type=float)
    ap.add_argument("--layers", type=int, default=32)
    ap.add_argument("--kv-heads", type=int, default=8)
    ap.add_argument("--head-dim", type=int, default=128)
    ap.add_argument("--dtype", default="fp16", choices=list(BYTES))
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--conc", type=int, default=8)
    a = ap.parse_args()
    if a.params is None:
        print(table(a.ctx, a.conc))
        return
    m = Model("ozel", a.params, a.layers, a.kv_heads, a.head_dim)
    need = total_gb(m, a.dtype, a.ctx, a.conc)
    print(f"gerekli ~{need:.1f} GB -> A100: {smallest_mig(need) or 'tek GPU yetmez'}, "
          f"H100: {smallest_mig(need, 'H100-80GB') or 'tek GPU yetmez'}")


if __name__ == "__main__":
    main()
