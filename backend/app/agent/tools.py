"""Deterministic Python Read-Only Allowlist and Blast-Radius Gate (TIER-0 / TIER-1 / TIER-2)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BlastRadiusDecision:
    """Deterministic classification of a proposed remediation or diagnostic command."""

    command_name: str
    blast_radius: str  # "TIER-0" | "TIER-1" | "TIER-2"
    requires_hitl: bool
    reason: str


READ_ONLY_ALLOWLIST: frozenset[str] = frozenset(
    {
        "get_pr_diff",
        "check_redis_pool",
        "read_service_logs",
        "inspect_k8s_events",
        "check_dns_metrics",
    }
)

REVERSIBLE_MUTATIONS: frozenset[str] = frozenset(
    {
        "rollback_config",
        "flush_stale_keys",
        "restart_pod",
        "scale_deployment",
        "raise_ingress_timeout",
    }
)


def classify_command(command_name: str) -> BlastRadiusDecision:
    """Classify a command deterministically in Python; never trust LLM self-classification."""
    normalized = command_name.strip().lower().split()[0] if command_name.strip() else ""

    if normalized in READ_ONLY_ALLOWLIST:
        return BlastRadiusDecision(
            command_name=normalized,
            blast_radius="TIER-0",
            requires_hitl=False,
            reason="Verified read-only diagnostic in Python allowlist.",
        )

    if normalized in REVERSIBLE_MUTATIONS:
        return BlastRadiusDecision(
            command_name=normalized,
            blast_radius="TIER-1",
            requires_hitl=True,
            reason="Reversible state mutation; requires engineer HITL approval.",
        )

    return BlastRadiusDecision(
        command_name=normalized or "unknown_command",
        blast_radius="TIER-2",
        requires_hitl=True,
        reason="Unlisted or high-risk mutation; locked behind strict HITL gate.",
    )
