"""Optional Band AI Desktop (v0.6.3+) room bridge with instant local mesh fallback."""

from __future__ import annotations

from typing import Any
import httpx

from app.config import get_settings


class BandDesktopBridge:
    """Publishes @mention handoffs to Band AI Desktop (#war-room-{id}) if reachable."""

    def __init__(self) -> None:
        self.settings = get_settings()

    async def publish_handoff(
        self,
        incident_id: str,
        actor: str,
        next_agent: str,
        summary: str,
    ) -> dict[str, Any]:
        room = f"#war-room-{incident_id[:8]}"
        payload = {
            "room": room,
            "actor": actor,
            "next_agent": next_agent,
            "message": f"{summary}\nNext: {next_agent}",
            "max_turns": 4,
        }
        if not self.settings.band_ai_url:
            return {"transport": "local_simulator", "room": room}

        try:
            async with httpx.AsyncClient(timeout=0.5) as client:
                resp = await client.post(
                    f"{self.settings.band_ai_url.rstrip('/')}/api/rooms/messages",
                    json=payload,
                )
                if resp.status_code < 400:
                    return {"transport": "band_desktop", "room": room, "status_code": resp.status_code}
        except Exception:
            if not self.settings.band_ai_fallback_simulator:
                raise
        return {"transport": "local_simulator", "room": room}
