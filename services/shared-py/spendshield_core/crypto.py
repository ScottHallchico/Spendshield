"""Canonical JSON hashing and KMS-compatible signing for decision logs."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any


def canonical_json(payload: Any) -> str:
    """Serialize any JSON-serializable object deterministically."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(data: str | bytes) -> str:
    """Compute SHA-256 hex digest."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


class Signer:
    """Deterministic HMAC-SHA256 signer (local equivalent of AWS KMS / GCP KMS asymmetric/HMAC sign)."""

    def __init__(self, secret: str | None = None, key_id: str = "local-kms-dev-key") -> None:
        env_secret = os.getenv("SPENDSHIELD_SIGNING_SECRET", "spendshield-dev-kms-secret-v1")
        self._secret = (secret or env_secret).encode("utf-8")
        self.key_id = key_id

    def sign(self, message: str) -> str:
        """Sign a hash/message and return hex signature."""
        return hmac.new(self._secret, message.encode("utf-8"), hashlib.sha256).hexdigest()

    def verify(self, message: str, signature: str) -> bool:
        """Constant-time verify signature."""
        expected = self.sign(message)
        return hmac.compare_digest(expected, signature)
