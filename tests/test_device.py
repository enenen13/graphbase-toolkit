from __future__ import annotations

import os

import pytest

from graphbase_rag.utils.device import DeviceSpec, resolve, torch_dtype


def test_cpu_request_returns_cpu_fp32() -> None:
    spec = resolve(requested_type="cpu", requested_precision="fp32")
    assert spec.type == "cpu"
    assert spec.precision == "fp32"
    assert spec.batch_size_multiplier == 1


def test_auto_falls_back_to_cpu_when_no_cuda(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GBRAG_DEVICE", raising=False)
    monkeypatch.delenv("GBRAG_PRECISION", raising=False)
    # We don't assume a GPU is present in CI; auto must succeed regardless.
    spec = resolve(requested_type="auto", requested_precision="auto")
    assert spec.type in {"cpu", "cuda"}
    if spec.type == "cpu":
        assert spec.precision == "fp32"


def test_env_var_override_for_device(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GBRAG_DEVICE", "cpu")
    spec = resolve(requested_type="auto", requested_precision="fp32")
    assert spec.type == "cpu"


def test_cuda_request_without_cuda_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GBRAG_DEVICE", raising=False)

    try:
        import torch

        if torch.cuda.is_available():
            pytest.skip("test only meaningful when CUDA is unavailable")
    except ImportError:
        pass  # No torch ⇒ resolve(cuda) should still raise.
    with pytest.raises(RuntimeError):
        resolve(requested_type="cuda")


def test_torch_dtype_maps_correctly() -> None:
    torch = pytest.importorskip("torch")

    assert torch_dtype(DeviceSpec("cpu", "fp32")) is torch.float32
    assert torch_dtype(DeviceSpec("cuda", "fp16")) is torch.float16
    assert torch_dtype(DeviceSpec("cuda", "bf16")) is torch.bfloat16
