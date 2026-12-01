"""Modular extension interfaces for Phase 2 WitnessMesh and Slow-Path LLM."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4

from pydantic import BaseModel, Field

from .schemas import DecisionRecord


class WitnessAnchorReceipt(BaseModel):
    anchor_id: str = Field(default_factory=lambda: f"wm-{uuid4().hex[:12]}")
    merkle_root: str
    anchored_clouds: list[str]
    ts: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    mode: str = "stub"


class WitnessMeshHook(Protocol):
    """Cross-cloud tamper-evident checkpoint anchoring interface."""

    def anchor_decision(self, record: DecisionRecord) -> WitnessAnchorReceipt:
        ...


class StubWitnessMeshHook:
    """Default local no-op/stub WitnessMesh hook (Phase 0/1)."""

    def anchor_decision(self, record: DecisionRecord) -> WitnessAnchorReceipt:
        return WitnessAnchorReceipt(
            merkle_root=record.record_hash,
            anchored_clouds=["local-stub"],
            mode="stub",
        )


class LLMExplanation(BaseModel):
    summary: str
    recommended_follow_up: str
    mode: str = "deterministic-template"


class SlowPathLLMHook(Protocol):
    """Off-hot-path LLM reasoning interface (never receives raw request payloads)."""

    def explain_decision(self, record: DecisionRecord) -> LLMExplanation:
        ...


class StubSlowPathLLMHook:
    """Cost-free deterministic template explanation fallback."""

    def explain_decision(self, record: DecisionRecord) -> LLMExplanation:
        intent = record.intent
        gate = record.gate_result
        if not gate.passed:
            summary = (
                f"Blocked {intent.agent} action '{intent.action}' at invariant gate: "
                + "; ".join(gate.reasons or gate.violated_invariants)
            )
            follow_up = "Inspect agent telemetry/parameters if this block repeats."
        elif record.replay_result and not record.replay_result.passed:
            summary = (
                f"Rejected {intent.agent} action '{intent.action}' after counterfactual replay: "
                + "; ".join(record.replay_result.reasons)
            )
            follow_up = "Keep current routing weights and monitor next cycle."
        else:
            summary = (
                f"Action '{intent.action}' by {intent.agent} reached stage '{record.commit_stage.value}' "
                f"({record.outcome})."
            )
            follow_up = "Continue standard telemetry monitoring."
        return LLMExplanation(summary=summary, recommended_follow_up=follow_up)
