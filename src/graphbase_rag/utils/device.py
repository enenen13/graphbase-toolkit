"""Device + precision selection.

Used by training and scoring entry points to honour either the Hydra
``device`` group (``configs/device/{cpu,cuda}.yaml``) or environment-variable
overrides (``GBRAG_DEVICE``, ``GBRAG_PRECISION``).
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class DeviceSpec:
    type: str          # "cpu" | "cuda"
    precision: str     # "fp32" | "fp16" | "bf16"
    batch_size_multiplier: int = 1


def resolve(
    requested_type: str = "auto",
    requested_precision: str = "auto",
) -> DeviceSpec:
    """Return a usable :class:`DeviceSpec`, falling back to CPU if CUDA is missing.

    Resolution precedence: explicit args > env vars > sensible defaults.
    """
    type_ = os.getenv("GBRAG_DEVICE", requested_type)
    precision = os.getenv("GBRAG_PRECISION", requested_precision)

    if type_ in ("cuda", "auto"):
        try:
            import torch

            if torch.cuda.is_available():
                p = precision if precision != "auto" else _default_cuda_precision()
                mult = 4 if p in ("fp16", "bf16") else 2
                return DeviceSpec(type="cuda", precision=p, batch_size_multiplier=mult)
        except ImportError:
            pass
        if type_ == "cuda":
            raise RuntimeError("device=cuda requested but torch.cuda is not available")

    # CPU runs always use fp32 — fp16/bf16 on CPU is rarely beneficial and frequently
    # broken in op kernels. ``precision`` is intentionally not propagated.
    del precision
    return DeviceSpec(type="cpu", precision="fp32", batch_size_multiplier=1)


def _default_cuda_precision() -> str:
    # H100/H200/A100 have native bf16; older cards prefer fp16.
    try:
        import torch

        major = torch.cuda.get_device_capability(0)[0]
        return "bf16" if major >= 8 else "fp16"
    except Exception:
        return "fp16"


def torch_dtype(spec: DeviceSpec):
    """Return the :mod:`torch` dtype matching ``spec.precision``."""
    import torch

    return {
        "fp32": torch.float32,
        "fp16": torch.float16,
        "bf16": torch.bfloat16,
    }[spec.precision]
