"""Dynamic realistic dataset replay loader reading raw Loghub (BGL/OpenStack/HDFS) and danluu/post-mortems files."""

from __future__ import annotations

import itertools
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
LOGHUB_DIR = REPO_ROOT / "data_sources" / "loghub"
POSTMORTEMS_DIR = REPO_ROOT / "data_sources" / "post-mortems"

DATASET_FILES: dict[str, dict[str, Any]] = {
    "bgl": {
        "path": LOGHUB_DIR / "BGL" / "BGL_2k.log",
        "service_name": "compute-node-kernel",
        "severity": "SEV-1",
        "title_prefix": "Loghub BGL RAS Fatal / Hardware Event",
        "keywords": ("FATAL", "ERROR", "core.", "double-hummer", "failed"),
    },
    "openstack": {
        "path": LOGHUB_DIR / "OpenStack" / "OpenStack_2k.log",
        "service_name": "nova-compute-api",
        "severity": "SEV-1",
        "title_prefix": "Loghub OpenStack Nova Control-Plane Anomaly",
        "keywords": ("ERROR", "WARNING", "timeout", "failed", "spawning", "500"),
    },
    "hdfs": {
        "path": LOGHUB_DIR / "HDFS" / "HDFS_2k.log",
        "service_name": "hdfs-datanode-cluster",
        "severity": "SEV-2",
        "title_prefix": "Loghub HDFS Block Replication Warning",
        "keywords": ("WARN", "ERROR", "Exception", "timeout", "failed"),
    },
}


def available_realistic_sources() -> dict[str, Any]:
    datasets = {}
    for key, cfg in DATASET_FILES.items():
        path: Path = cfg["path"]
        datasets[key] = {
            "exists": path.exists(),
            "path": str(path),
            "bytes": path.stat().st_size if path.exists() else 0,
            "service_name": cfg["service_name"],
        }
    pm_count = len(list(POSTMORTEMS_DIR.glob("*.md"))) if POSTMORTEMS_DIR.exists() else 0
    return {"loghub_datasets": datasets, "postmortem_docs_count": pm_count}


def build_loghub_replay_payload(dataset: str = "bgl", line_offset: int = 0, window: int = 6) -> dict[str, Any]:
    """Stream real anomalous lines from downloaded Loghub files into an IncidentBrain ingest payload."""
    key = dataset.lower().strip()
    if key not in DATASET_FILES:
        raise KeyError(f"Unsupported Loghub dataset '{dataset}'. Choose from: {list(DATASET_FILES)}")

    cfg = DATASET_FILES[key]
    path: Path = cfg["path"]
    if not path.exists():
        raise FileNotFoundError(f"Loghub dataset file missing: {path}")

    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    anomalies = [
        line for line in lines
        if any(kw.lower() in line.lower() for kw in cfg["keywords"])
    ] or lines

    start = line_offset % max(1, len(anomalies))
    sliced = list(itertools.islice(anomalies, start, start + max(1, window)))
    if len(sliced) < window and anomalies:
        sliced = (sliced + anomalies)[:window]

    sample_line = sliced[0] if sliced else "No lines matched"
    ext_key = f"LH-{key.upper()}-{uuid.uuid4().hex[:6].upper()}"
    return {
        "external_key": ext_key,
        "service_name": cfg["service_name"],
        "severity": cfg["severity"],
        "title": f"{cfg['title_prefix']} ({ext_key})",
        "symptom_summary": f"Live streamed telemetry from {path.name} offset={start}: {sample_line[:140]}",
        "raw_logs": "\n".join(sliced),
        "recent_pr_diff": None,
        "metrics_snapshot": {
            "source_dataset": f"loghub/{key}",
            "file": path.name,
            "line_offset": start,
            "matched_anomaly_lines": len(anomalies),
            "window_size": len(sliced),
        },
        "source_type": "loghub_replay",
    }
