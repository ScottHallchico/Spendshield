"""Red-team sandbox agent: generates synthetic DoW/flash patterns and tunes thresholds safely."""

from __future__ import annotations

import random

from spendshield_core.schemas import RequestFeature


class RedTeamSandboxAgent:
    """Sandbox-only adversary that generates hard DoW patterns (never touches prod routing)."""

    name = "redteam"

    def __init__(self, seed: int = 1337) -> None:
        self._rng = random.Random(seed)

    def generate_adversarial_batch(
        self,
        legit_count: int = 60,
        attack_count: int = 140,
        stealth_mode: bool = False,
    ) -> list[RequestFeature]:
        events: list[RequestFeature] = []
        for _ in range(legit_count):
            events.append(
                RequestFeature(
                    tenant=self._rng.choice(["tenant-a", "tenant-b"]),
                    endpoint=self._rng.choice(["/api/compute", "/api/report", "/health"]),
                    token_age_sec=self._rng.uniform(3600, 86400 * 10),
                    payload_size_bucket=self._rng.choice(["small", "medium"]),
                    rate_bucket="normal",
                    requests_per_min=self._rng.uniform(10, 55),
                    unique_endpoints_ratio=self._rng.uniform(0.45, 0.95),
                    error_ratio_recent=self._rng.uniform(0.0, 0.03),
                    is_authenticated=True,
                    label="legit",
                )
            )

        for _ in range(attack_count):
            if stealth_mode:
                # Low-and-slow amplification targeting expensive /api/report with xl payloads
                events.append(
                    RequestFeature(
                        tenant="tenant-stealth-bot",
                        endpoint="/api/report",
                        token_age_sec=self._rng.uniform(120, 900),
                        payload_size_bucket="xl",
                        rate_bucket="elevated",
                        requests_per_min=self._rng.uniform(110, 175),
                        unique_endpoints_ratio=0.12,
                        error_ratio_recent=self._rng.uniform(0.05, 0.15),
                        is_authenticated=True,
                        label="attack",
                    )
                )
            else:
                events.append(
                    RequestFeature(
                        tenant="tenant-dow-bot",
                        endpoint="/api/report",
                        token_age_sec=self._rng.uniform(5, 180),
                        payload_size_bucket=self._rng.choice(["large", "xl"]),
                        rate_bucket="extreme",
                        requests_per_min=self._rng.uniform(380, 900),
                        unique_endpoints_ratio=0.05,
                        error_ratio_recent=self._rng.uniform(0.15, 0.45),
                        is_authenticated=self._rng.choice([True, False]),
                        label="attack",
                    )
                )
        self._rng.shuffle(events)
        return events
