"""DiagnosticAdapter protocol and concrete Offline vs. Live infrastructure connectors (v3 Sec 6.3)."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Protocol

import httpx


@dataclass(slots=True)
class DiagnosticEvidence:
    source: str
    pr_diff: str | None
    cluster_health: str
    notes: list[str]


class DiagnosticAdapter(Protocol):
    mode: str

    async def collect_context(
        self,
        service_name: str,
        pr_diff: str | None,
        metrics: dict[str, Any],
    ) -> DiagnosticEvidence: ...


class OfflineFaultInjectorAdapter:
    """Deterministic local/hackathon diagnostic adapter grounded in PR diff and metrics snapshot."""

    mode = "offline_fault_injector"

    async def collect_context(
        self,
        service_name: str,
        pr_diff: str | None,
        metrics: dict[str, Any],
    ) -> DiagnosticEvidence:
        notes = [f"service={service_name}"]
        if pr_diff:
            notes.append(f"pr_diff_present={len(pr_diff)} chars")
        if metrics:
            metric_summary = ", ".join(f"{k}={v}" for k, v in list(metrics.items())[:4])
            notes.append(f"metrics({metric_summary})")
        return DiagnosticEvidence(
            source=self.mode,
            pr_diff=pr_diff,
            cluster_health="simulated_fault_injector",
            notes=notes,
        )


class LiveConnectorAdapter:
    """Production read-only adapter querying GitHub PR API and kubectl pods when enabled/configured."""

    mode = "live_connector"

    def __init__(self, github_repo: str | None = None, github_token: str | None = None) -> None:
        self.github_repo = github_repo or os.getenv("INCIDENTBRAIN_GITHUB_REPO", "")
        self.github_token = github_token or os.getenv("GITHUB_TOKEN", "")
        self.kubectl_path = shutil.which("kubectl")

    def status_snapshot(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "github_pr_api": {
                "configured": bool(self.github_repo),
                "repo": self.github_repo or "unconfigured (set INCIDENTBRAIN_GITHUB_REPO)",
                "authenticated": bool(self.github_token),
            },
            "kubectl": {
                "available": bool(self.kubectl_path),
                "binary": self.kubectl_path,
            },
            "webhooks": [
                "POST /api/v1/webhooks/pagerduty",
                "POST /api/v1/webhooks/alertmanager",
                "POST /api/v1/webhooks/github",
                "POST /api/v1/incidents/replay-loghub",
            ],
        }

    async def fetch_recent_pr_diff(self, service_name: str) -> str | None:
        if not self.github_repo:
            return None
        headers = {"Accept": "application/vnd.github+json"}
        if self.github_token:
            headers["Authorization"] = f"Bearer {self.github_token}"
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(
                    f"https://api.github.com/repos/{self.github_repo}/pulls?state=closed&per_page=3",
                    headers=headers,
                )
                if resp.status_code < 400:
                    pulls = resp.json()
                    for pr in pulls:
                        title = pr.get("title", "")
                        if service_name.split("-")[0] in title.lower() or pulls:
                            return f"PR #{pr.get('number')}: {title} ({pr.get('html_url')})"
        except Exception:
            return None
        return None

    def read_kubectl_pod_status(self, service_name: str) -> str:
        if not self.kubectl_path:
            return "kubectl_not_installed"
        try:
            proc = subprocess.run(
                [self.kubectl_path, "get", "pods", "-l", f"app={service_name}", "--no-headers"],
                capture_output=True,
                text=True,
                timeout=2.5,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip().splitlines()[0][:200]
            return f"kubectl_rc={proc.returncode}"
        except Exception as exc:
            return f"kubectl_error:{exc}"

    async def collect_context(
        self,
        service_name: str,
        pr_diff: str | None,
        metrics: dict[str, Any],
    ) -> DiagnosticEvidence:
        live_pr = pr_diff or await self.fetch_recent_pr_diff(service_name)
        pod_status = self.read_kubectl_pod_status(service_name)
        notes = [f"service={service_name}", f"pod_status={pod_status}"]
        if live_pr:
            notes.append(f"pr_context={live_pr[:160]}")
        return DiagnosticEvidence(
            source=self.mode,
            pr_diff=live_pr,
            cluster_health=pod_status,
            notes=notes,
        )


def get_diagnostic_adapter(use_live: bool | None = None) -> DiagnosticAdapter:
    live_flag = (
        use_live
        if use_live is not None
        else os.getenv("INCIDENTBRAIN_LIVE_CONNECTORS", "false").lower() in ("1", "true", "yes")
    )
    return LiveConnectorAdapter() if live_flag else OfflineFaultInjectorAdapter()
