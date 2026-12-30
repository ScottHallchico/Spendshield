"""Arrival-rate workload trace loaders (Azure Functions 2019, generic minute CSV, synthetic diurnal fallback)."""

from __future__ import annotations

import csv
import math
import random
from pathlib import Path
from typing import Any


def synthetic_diurnal(
    seed: int = 42,
    ticks: int = 36,
    base: int = 45,
    amplitude: int = 15,
) -> tuple[list[int], dict[str, Any]]:
    """Deterministic diurnal arrival-rate fallback used when no external trace CSV is supplied."""
    rng = random.Random(seed ^ 0xD1001A)
    counts: list[int] = []
    for t in range(ticks):
        wave = math.sin(2.0 * math.pi * (t / max(1, ticks)))
        jitter = rng.randint(-3, 3)
        counts.append(max(12, int(round(base + amplitude * wave + jitter))))
    return counts, {
        "source": "synthetic_diurnal_fallback",
        "trace_path": None,
        "ticks": ticks,
        "note": "No external trace file supplied; arrival pattern synthesized from deterministic diurnal curve.",
    }


def _scale_series(raw: list[float], ticks: int, target_mean: float) -> list[int]:
    if not raw:
        return [int(target_mean)] * ticks
    mean_raw = sum(raw) / len(raw)
    factor = (target_mean / mean_raw) if mean_raw > 1e-9 else 1.0
    out = [max(10, int(round(raw[i % len(raw)] * factor))) for i in range(ticks)]
    return out


def load_azure_2019(
    path: str | Path,
    *,
    ticks: int = 36,
    target_mean: float = 45.0,
) -> tuple[list[int], dict[str, Any]]:
    """Load Azure Functions 2019 per-minute invocation CSV (columns: HashOwner,HashApp,HashFunction,Trigger,1..1440)."""
    p = Path(path)
    minute_totals: list[float] | None = None
    with p.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        minute_cols = [idx for idx, col in enumerate(header) if col.strip().isdigit()]
        if not minute_cols:
            raise ValueError(f"Expected numeric minute columns (1..1440) in Azure trace {p}")
        minute_totals = [0.0] * len(minute_cols)
        for row in reader:
            for j, col_idx in enumerate(minute_cols):
                if col_idx < len(row) and row[col_idx]:
                    minute_totals[j] += float(row[col_idx])

    counts = _scale_series(minute_totals or [], ticks, target_mean)
    return counts, {
        "source": "azure_functions_2019",
        "trace_path": str(p),
        "ticks": ticks,
        "note": "Arrival counts from Azure Functions 2019 trace; identity histories and attack labels are synthesized.",
    }


def load_minute_counts(
    path: str | Path,
    *,
    ticks: int = 36,
    target_mean: float = 45.0,
) -> tuple[list[int], dict[str, Any]]:
    """Load generic minute,count CSV (e.g., Huawei serverless trace extract)."""
    p = Path(path)
    raw: list[float] = []
    with p.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            val = row.get("count") or row.get("invocations") or row.get("requests")
            if val is not None and val != "":
                raw.append(float(val))
    counts = _scale_series(raw, ticks, target_mean)
    return counts, {
        "source": "minute_counts_csv",
        "trace_path": str(p),
        "ticks": ticks,
        "note": "Arrival counts from generic minute,count CSV; identity histories and attack labels are synthesized.",
    }


def load_workload_arrival(
    trace_path: str | Path | None,
    *,
    seed: int = 42,
    ticks: int = 36,
    target_mean: float = 45.0,
) -> tuple[list[int], dict[str, Any]]:
    """Auto-detect Azure 2019 vs generic minute,count CSV, or fall back to synthetic diurnal."""
    if not trace_path:
        return synthetic_diurnal(seed=seed, ticks=ticks, base=int(target_mean))
    p = Path(trace_path)
    if not p.exists():
        return synthetic_diurnal(seed=seed, ticks=ticks, base=int(target_mean))
    with p.open("r", encoding="utf-8") as f:
        first_line = f.readline()
    if "HashFunction" in first_line or "HashOwner" in first_line:
        return load_azure_2019(p, ticks=ticks, target_mean=target_mean)
    return load_minute_counts(p, ticks=ticks, target_mean=target_mean)
