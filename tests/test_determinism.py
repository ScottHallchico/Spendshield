"""Determinism tests: identical seeds must produce identical workloads, episodes, and reports."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from scenarios import generate_scenario, generate_timeline
from timeloop import run_episode
import run_experiments


def test_generate_scenario_is_deterministic():
    w1 = generate_scenario("mixed", seed=42, scale=120)
    w2 = generate_scenario("mixed", seed=42, scale=120)
    assert [e.model_dump() for e in w1.events] == [e.model_dump() for e in w2.events]
    assert [i.model_dump() for i in w1.faulty_intents] == [i.model_dump() for i in w2.faulty_intents]


def test_generate_timeline_is_deterministic():
    t1 = generate_timeline("flash_plus_stealth", seed=101, ticks=16)
    t2 = generate_timeline("flash_plus_stealth", seed=101, ticks=16)
    assert len(t1.events_by_tick) == len(t2.events_by_tick) == 16
    for tick in range(16):
        assert [e.model_dump() for e in t1.events_by_tick[tick]] == [
            e.model_dump() for e in t2.events_by_tick[tick]
        ]
    assert t1.baseline_newcomer_counts == t2.baseline_newcomer_counts


def test_run_episode_is_deterministic():
    e1 = run_episode("mixed", "full_pipeline", seed=7, ticks=12)
    e2 = run_episode("mixed", "full_pipeline", seed=7, ticks=12)
    d1 = asdict(e1)
    d2 = asdict(e2)
    for k in ("decision_latency_p50_ms", "decision_latency_p95_ms"):
        d1.pop(k, None)
        d2.pop(k, None)
    assert d1 == d2


def test_run_experiments_produces_byte_identical_summary(tmp_path: Path):
    d1 = tmp_path / "run1"
    d2 = tmp_path / "run2"
    orig_runs = run_experiments.RUNS_PER_SCENARIO
    orig_ticks = run_experiments.EPISODE_TICKS
    try:
        run_experiments.RUNS_PER_SCENARIO = 2
        run_experiments.EPISODE_TICKS = 10
        run_experiments.main(out_dir=d1)
        run_experiments.main(out_dir=d2)
    finally:
        run_experiments.RUNS_PER_SCENARIO = orig_runs
        run_experiments.EPISODE_TICKS = orig_ticks

    assert (d1 / "summary.json").read_bytes() == (d2 / "summary.json").read_bytes()
    assert (d1 / "runs.csv").read_bytes() == (d2 / "runs.csv").read_bytes()
