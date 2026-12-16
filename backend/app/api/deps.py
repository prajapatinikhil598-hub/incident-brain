"""Multi-tenant X-Org-ID validation dependencies for FastAPI routes."""

from fastapi import Header, HTTPException

from app.config import get_settings


def resolve_org_id(x_org_id: str | None = Header(default=None, alias="X-Org-ID")) -> str:
    """Resolve and validate the caller's X-Org-ID header."""
    settings = get_settings()
    if x_org_id is None:
        return settings.default_org_id
    cleaned = x_org_id.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="X-Org-ID header cannot be empty")
    return cleaned


def assert_bank_in_org(bank_id: str, org_id: str) -> None:
    """Reject cross-tenant bank traversal attempts with HTTP 403 Forbidden."""
    expected_prefix = f"org:{org_id}:"
    if not bank_id.startswith(expected_prefix):
        raise HTTPException(
            status_code=403,
            detail=f"Cross-tenant bank access forbidden for org '{org_id}' on bank '{bank_id}'",
        )
