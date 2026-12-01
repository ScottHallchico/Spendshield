"""Append-only, hash-chained, KMS-signed Decision Log with optional WitnessMesh hook."""

from __future__ import annotations

from spendshield_core.crypto import Signer, canonical_json, sha256_hex
from spendshield_core.hooks import StubWitnessMeshHook, WitnessMeshHook
from spendshield_core.schemas import (
    CommitStage,
    DecisionRecord,
    GateResult,
    Intent,
    ReplayResult,
)


GENESIS_HASH = "0" * 64


class DecisionLog:
    """Append-only tamper-evident audit ledger for every agent intent & safety outcome."""

    def __init__(
        self,
        signer: Signer | None = None,
        witness_hook: WitnessMeshHook | None = None,
    ) -> None:
        self.signer = signer or Signer()
        self.witness_hook = witness_hook or StubWitnessMeshHook()
        self._records: list[DecisionRecord] = []

    @staticmethod
    def _compute_record_hash(
        sequence: int,
        prev_hash: str,
        intent: Intent,
        gate_result: GateResult,
        replay_result: ReplayResult | None,
        commit_stage: CommitStage,
        outcome: str,
    ) -> str:
        payload = {
            "sequence": sequence,
            "prev_hash": prev_hash,
            "intent": intent.model_dump(mode="json"),
            "gate_result": gate_result.model_dump(mode="json"),
            "replay_result": replay_result.model_dump(mode="json") if replay_result else None,
            "commit_stage": commit_stage.value,
            "outcome": outcome,
        }
        return sha256_hex(canonical_json(payload))

    def append(
        self,
        intent: Intent,
        gate_result: GateResult,
        replay_result: ReplayResult | None,
        commit_stage: CommitStage,
        outcome: str,
    ) -> DecisionRecord:
        seq = len(self._records) + 1
        prev_hash = self._records[-1].record_hash if self._records else GENESIS_HASH
        rec_hash = self._compute_record_hash(
            seq, prev_hash, intent, gate_result, replay_result, commit_stage, outcome
        )
        sig = self.signer.sign(rec_hash)

        record = DecisionRecord(
            sequence=seq,
            intent=intent,
            gate_result=gate_result,
            replay_result=replay_result,
            commit_stage=commit_stage,
            outcome=outcome,
            prev_hash=prev_hash,
            record_hash=rec_hash,
            signature=sig,
            signer_key_id=self.signer.key_id,
        )
        anchor = self.witness_hook.anchor_decision(record)
        record.witness_anchor_id = anchor.anchor_id
        self._records.append(record)
        return record

    def list_records(self, limit: int = 100) -> list[DecisionRecord]:
        return self._records[-limit:]

    def verify_chain(self) -> tuple[bool, str]:
        """Verify hash chain continuity and cryptographic signatures across all records."""
        expected_prev = GENESIS_HASH
        for idx, rec in enumerate(self._records, start=1):
            if rec.sequence != idx:
                return False, f"Sequence mismatch at index {idx}"
            if rec.prev_hash != expected_prev:
                return False, f"Broken hash chain at sequence {idx}"
            recomputed = self._compute_record_hash(
                rec.sequence,
                rec.prev_hash,
                rec.intent,
                rec.gate_result,
                rec.replay_result,
                rec.commit_stage,
                rec.outcome,
            )
            if recomputed != rec.record_hash:
                return False, f"Tampered payload hash at sequence {idx}"
            if not self.signer.verify(rec.record_hash, rec.signature):
                return False, f"Invalid signature at sequence {idx}"
            expected_prev = rec.record_hash
        return True, f"Verified {len(self._records)} signed records"
