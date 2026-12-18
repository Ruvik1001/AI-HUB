"""Memory Estimator — weights + KV + overhead; conservative when uncertain; learn from observations."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path

from ai_hub_local_runtime.profiler.budget import estimate_context_kv_mb
from ai_hub_local_runtime.scheduler.types import MemoryEstimate, ModelCandidate

# Quantization → bytes per parameter (approx, public GGUF conventions)
_QUANT_BYTES: dict[str, float] = {
    "f32": 4.0,
    "fp32": 4.0,
    "f16": 2.0,
    "fp16": 2.0,
    "bf16": 2.0,
    "q8_0": 1.0,
    "q6_k": 0.75,
    "q5_k_m": 0.65,
    "q5_0": 0.625,
    "q4_k_m": 0.55,
    "q4_0": 0.5,
    "q3_k_m": 0.4,
    "q2_k": 0.3,
}


@dataclass
class ObservationKey:
    model_id: str
    version: str
    quantization: str
    runtime: str
    context_tokens: int

    def key(self) -> str:
        return f"{self.model_id}|{self.version}|{self.quantization}|{self.runtime}|{self.context_tokens}"


class MemoryEstimator:
    """Estimate peak RAM/VRAM; correct with local observations when available."""

    def __init__(self, store_path: Path | None = None) -> None:
        self._store_path = store_path
        self._lock = threading.Lock()
        # key -> list of observed peak_ram_mb / predicted_ram_mb ratios
        self._observations: dict[str, list[float]] = {}
        if store_path and store_path.is_file():
            try:
                raw = json.loads(store_path.read_text(encoding="utf-8"))
                self._observations = {str(k): [float(x) for x in v] for k, v in (raw or {}).items()}
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                self._observations = {}

    def estimate(
        self,
        candidate: ModelCandidate,
        *,
        context_tokens: int,
        batch_size: int = 1,
        parallel_requests: int = 1,
        runtime: str = "llamacpp",
        gpu_offload_layers: int = 0,
        safety_margin: float = 1.15,
    ) -> MemoryEstimate:
        sources: list[str] = []
        conservative = False

        weights_mb = self._weights_mb(candidate)
        if candidate.ram_mb_estimate is not None:
            # Prefer catalog measured/declared when higher (more conservative)
            weights_mb = max(weights_mb, int(candidate.ram_mb_estimate * 0.7))
            sources.append("catalog_ram_estimate")
        else:
            sources.append("formula_weights")
            if candidate.parameter_count is None and candidate.size_bytes <= 0:
                conservative = True

        # KV scales with context; architecture factor (transformer default)
        arch = (candidate.architecture or "transformer").lower()
        kv_bytes_per_token = 32.0
        if "mamba" in arch or "ssm" in arch:
            kv_bytes_per_token = 8.0
        ctx = min(context_tokens, candidate.context_window or context_tokens or 1)
        kv_mb = estimate_context_kv_mb(context_tokens=ctx, bytes_per_token=kv_bytes_per_token)
        kv_mb = int(kv_mb * max(1, batch_size) * max(1, parallel_requests))
        sources.append("kv_formula")

        runtime_overhead_mb = 512 if runtime in {"llamacpp", "llama.cpp"} else 384
        if runtime == "ollama":
            runtime_overhead_mb = 640
        if runtime == "fixture":
            runtime_overhead_mb = 64

        work_buffers_mb = max(128, int(0.05 * weights_mb) + 64 * parallel_requests)

        # GPU offload: fraction of weights on VRAM when layers requested
        offload_vram_mb = 0
        if gpu_offload_layers > 0 and candidate.vram_mb_estimate is not None:
            offload_vram_mb = int(candidate.vram_mb_estimate)
            sources.append("catalog_vram")
        elif gpu_offload_layers > 0:
            # Unknown layer count → assume up to 50% weights on GPU (conservative RAM still holds rest)
            offload_vram_mb = int(weights_mb * 0.5)
            conservative = True
            sources.append("offload_assumed_50pct")

        ram_for_weights = max(0, weights_mb - int(offload_vram_mb * 0.9))
        total_ram = int((ram_for_weights + kv_mb + runtime_overhead_mb + work_buffers_mb) * safety_margin)
        total_vram = int((offload_vram_mb + int(kv_mb * 0.3 if offload_vram_mb else 0)) * safety_margin)

        obs_key = ObservationKey(
            model_id=candidate.model_id,
            version=candidate.version,
            quantization=(candidate.quantization or "unknown").lower(),
            runtime=runtime,
            context_tokens=ctx,
        )
        corr = self._correction(obs_key.key())
        if corr != 1.0:
            total_ram = int(total_ram * corr)
            total_vram = int(total_vram * corr)
            sources.append(f"observation_correction:{corr:.3f}")

        if conservative:
            total_ram = int(total_ram * 1.1)
            sources.append("uncertainty_pad_10pct")

        return MemoryEstimate(
            weights_mb=weights_mb,
            kv_cache_mb=kv_mb,
            runtime_overhead_mb=runtime_overhead_mb,
            work_buffers_mb=work_buffers_mb,
            offload_vram_mb=offload_vram_mb,
            total_ram_mb=total_ram,
            total_vram_mb=total_vram,
            conservative=conservative,
            formula="weights+kv*batch*parallel+runtime+buffers)*margin*obs",
            sources=sources,
            observed_correction=corr,
        )

    def record_observation(
        self,
        candidate: ModelCandidate,
        *,
        context_tokens: int,
        runtime: str,
        predicted_ram_mb: int,
        observed_peak_ram_mb: int,
    ) -> None:
        if predicted_ram_mb <= 0 or observed_peak_ram_mb <= 0:
            return
        key = ObservationKey(
            model_id=candidate.model_id,
            version=candidate.version,
            quantization=(candidate.quantization or "unknown").lower(),
            runtime=runtime,
            context_tokens=min(context_tokens, candidate.context_window or context_tokens),
        ).key()
        ratio = observed_peak_ram_mb / predicted_ram_mb
        # Clamp absurd ratios
        ratio = max(0.5, min(2.5, ratio))
        with self._lock:
            hist = self._observations.setdefault(key, [])
            hist.append(ratio)
            self._observations[key] = hist[-32:]
            self._persist()

    def _correction(self, key: str) -> float:
        with self._lock:
            hist = self._observations.get(key) or []
        if not hist:
            return 1.0
        # Use high percentile for conservative scheduling
        ordered = sorted(hist)
        idx = int(0.8 * (len(ordered) - 1))
        return float(ordered[idx])

    def _persist(self) -> None:
        if not self._store_path:
            return
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            self._store_path.write_text(json.dumps(self._observations, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _weights_mb(self, candidate: ModelCandidate) -> int:
        if candidate.size_bytes > 0:
            # On-disk GGUF ≈ weights; add 10% map overhead
            return max(1, int(candidate.size_bytes * 1.10 / (1024 * 1024)))
        if candidate.parameter_count and candidate.parameter_count > 0:
            q = (candidate.quantization or "q4_k_m").lower()
            bpp = _QUANT_BYTES.get(q, 0.55)
            return max(1, int(candidate.parameter_count * bpp / (1024 * 1024)))
        if candidate.ram_mb_estimate:
            return int(candidate.ram_mb_estimate)
        # Unknown — refuse-ish high conservative stub for filtering
        return 8192
