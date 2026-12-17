"""Fault injector and seed loader for baseline (INC-01..INC-18) and live demo (INC-19..INC-20)."""

import json
from pathlib import Path
from typing import Any

APP_DATA_DIR = Path(__file__).parent
SEEDS_DIR = Path(__file__).resolve().parents[2] / "seeds"

DEMO_PAYLOADS_PATH = SEEDS_DIR / "demo_payloads.json" if (SEEDS_DIR / "demo_payloads.json").exists() else APP_DATA_DIR / "demo_payloads.json"
SEED_INCIDENTS_PATH = SEEDS_DIR / "incidents.json" if (SEEDS_DIR / "incidents.json").exists() else APP_DATA_DIR / "incidents.json"


def _load_seed_json(filename: str) -> list[dict[str, Any]]:
    path = SEEDS_DIR / filename
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def load_demo_payload(external_key: str) -> dict[str, Any]:
    """Load an incident payload by key across live demo triggers (INC-19..20) and seed incidents (INC-01..18)."""
    payloads = json.loads(DEMO_PAYLOADS_PATH.read_text(encoding="utf-8"))
    if external_key in payloads:
        return payloads[external_key]

    records = json.loads(SEED_INCIDENTS_PATH.read_text(encoding="utf-8"))
    for record in records:
        if record.get("external_key") == external_key:
            return record
    raise KeyError(f"Unknown incident key: {external_key}")


def load_seed_incidents() -> list[dict[str, Any]]:
    """Load pre-seeded baseline incidents (INC-01 through INC-18)."""
    records = json.loads(SEED_INCIDENTS_PATH.read_text(encoding="utf-8"))
    return [r for r in records if r.get("seed_type", "pre_seeded") == "pre_seeded"]


def load_all_eval_incidents() -> list[dict[str, Any]]:
    """Load all 20 benchmark incidents (INC-01..INC-18 baseline + INC-19..INC-20 live triggers)."""
    pre_seeded = load_seed_incidents()
    demo_payloads = json.loads(DEMO_PAYLOADS_PATH.read_text(encoding="utf-8"))
    merged = list(pre_seeded)
    seen = {r.get("external_key") for r in merged}
    for key in ("INC-19", "INC-20"):
        if key in demo_payloads and key not in seen:
            item = dict(demo_payloads[key])
            item.setdefault("external_key", key)
            merged.append(item)
    return merged


def load_world_facts() -> list[dict[str, Any]]:
    """Load pre-seeded world facts from backend/seeds/world_facts.json."""
    return _load_seed_json("world_facts.json")


def load_experiences() -> list[dict[str, Any]]:
    """Load pre-seeded episodic experiences from backend/seeds/experiences.json."""
    return _load_seed_json("experiences.json")


def load_observations() -> list[dict[str, Any]]:
    """Load pre-seeded observations from backend/seeds/observations.json."""
    return _load_seed_json("observations.json")


def load_mental_models() -> list[dict[str, Any]]:
    """Load pre-seeded mental models from backend/seeds/mental_models.json."""
    return _load_seed_json("mental_models.json")


def load_hindsight_retain_payloads() -> list[dict[str, Any]]:
    """Load pre-computed Hindsight retain() payloads."""
    return _load_seed_json("hindsight_retain_payloads.json")


def get_seed_manifest() -> dict[str, Any]:
    """Return inventory and counts of the eight backend/seeds files."""
    expected_files = [
        "incidents.json",
        "world_facts.json",
        "experiences.json",
        "observations.json",
        "mental_models.json",
        "hindsight_retain_payloads.json",
        "demo_payloads.json",
        "seed_incidentbrain.sql",
    ]
    files = {
        name: {
            "exists": (SEEDS_DIR / name).exists(),
            "bytes": (SEEDS_DIR / name).stat().st_size if (SEEDS_DIR / name).exists() else 0,
        }
        for name in expected_files
    }
    return {
        "seeds_dir": str(SEEDS_DIR),
        "files": files,
        "counts": {
            "pre_seeded_incidents": len(load_seed_incidents()),
            "world_facts": len(load_world_facts()),
            "experiences": len(load_experiences()),
            "observations": len(load_observations()),
            "mental_models": len(load_mental_models()),
            "retain_payloads": len(load_hindsight_retain_payloads()),
        },
        "provenance_sources": [
            "loghub:OpenStack",
            "loghub:HDFS",
            "loghub:BGL",
            "danluu:post-mortems",
        ],
    }
