"""Bundled skill references must stay synced with configs/ on the active v4_1 route."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = ROOT / ".agents" / "skills" / "p-accept" / "references"
CONFIGS = ROOT / "configs"

LEGACY_CALIBRATORS = {
    "calibration_weights.json",
    "calibration_weights_v25_pairwise_sol.json",
    "calibration_weights_rigorous_borda.json",
    "calibration_weights_v4_ruler_lw.json",
    "calibration_weights_v4_ruler_pw.json",
}


def test_skill_references_match_configs() -> None:
    paired = sorted(path.name for path in REFERENCES.iterdir() if (CONFIGS / path.name).is_file())
    assert {"calibration_weights_v41_lw.json", "calibration_weights_v41_pw.json", "venues.yaml"} <= set(paired)
    assert not (LEGACY_CALIBRATORS & {path.name for path in REFERENCES.iterdir()})

    stale = [name for name in paired if (REFERENCES / name).read_bytes() != (CONFIGS / name).read_bytes()]
    assert stale == []
