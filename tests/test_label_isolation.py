"""Label-isolation tests: decision code must NEVER read ground-truth RequestFeature.label."""

from __future__ import annotations

import ast
import random
from pathlib import Path

from scenarios import generate_timeline
from timeloop import run_episode

_ROOT = Path(__file__).resolve().parents[1]

# Only schema definition, explicit label-stripping view, and offline redteam generator may mention `.label`
_ALLOWED_LABEL_FILES = {
    (_ROOT / "services/shared-py/spendshield_core/schemas.py").resolve(),
    (_ROOT / "services/shared-py/spendshield_core/views.py").resolve(),
    (_ROOT / "services/agents/spendshield_agents/redteam.py").resolve(),
}


def test_no_decision_module_reads_label_attribute():
    """Static AST check: fail if any service decision module accesses `.label` or `['label']`."""
    violations: list[str] = []
    services_dir = _ROOT / "services"

    for py_file in sorted(services_dir.rglob("*.py")):
        resolved = py_file.resolve()
        if resolved in _ALLOWED_LABEL_FILES:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "label":
                violations.append(f"{py_file.relative_to(_ROOT)}:{node.lineno}: attribute `.label`")
            elif isinstance(node, ast.Subscript):
                sl = node.slice
                if isinstance(sl, ast.Constant) and sl.value == "label":
                    violations.append(f"{py_file.relative_to(_ROOT)}:{node.lineno}: subscript ['label']")

    assert not violations, "Decision code must never inspect RequestFeature.label:\n" + "\n".join(violations)


def test_decisions_are_invariant_to_label_permutation():
    """Dynamic invariance check: shuffling/flipping all ground-truth labels must leave decision_trace identical."""
    wl_true = generate_timeline("mixed", seed=42, ticks=16)
    ep_true = run_episode("mixed", "full_pipeline", seed=42, ticks=16, workload=wl_true)

    rng = random.Random(999)
    wl_perm = generate_timeline("mixed", seed=42, ticks=16)
    for tick_idx, events in enumerate(wl_perm.events_by_tick):
        flipped = [
            ev.model_copy(update={"label": rng.choice(["legit", "attack", None])})
            for ev in events
        ]
        wl_perm.events_by_tick[tick_idx] = flipped

    ep_perm = run_episode("mixed", "full_pipeline", seed=42, ticks=16, workload=wl_perm)

    assert ep_true.decision_trace == ep_perm.decision_trace
