"""Band AI Desktop (v0.6.3+) room bridge via `band.exe` CLI + HTTP/local fallback."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

_ROLE_HANDLE_MAP = {
    "@TriageScout": "triagescout",
    "@CodebaseForensics": "codebaseforensics",
    "@RunbookCommander": "runbookcommander",
}


class BandDesktopBridge:
    """Publishes Contract B @mention handoffs to Band AI Desktop with instant fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def resolve_handle(self, actor: str) -> str:
        short = _ROLE_HANDLE_MAP.get(actor, actor.lstrip("@").lower())
        return f"{self.settings.band_agent_owner}/{short}"

    async def _send_cli_message(self, sender_handle: str, room_id: str, message: str) -> None:
        band_path = Path(self.settings.band_cli_path)
        if not band_path.exists():
            return
        try:
            proc = await asyncio.create_subprocess_exec(
                str(band_path),
                "send",
                "--as",
                sender_handle,
                room_id,
                message,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=float(self.settings.band_desktop_timeout_seconds),
            )
            if proc.returncode != 0:
                logger.warning("Band CLI send exited %s: %s", proc.returncode, stderr.decode(errors="ignore"))
        except Exception as exc:
            logger.warning("Band CLI dispatch skipped (%s); local mesh remains authoritative", exc)

    async def publish_handoff(
        self,
        incident_id: str,
        actor: str,
        next_agent: str,
        summary: str,
    ) -> dict[str, Any]:
        room_label = f"#war-room-{incident_id[:8]}"
        sender_handle = self.resolve_handle(actor)
        target_handle = self.resolve_handle(next_agent)
        owner_handle = f"@{self.settings.band_agent_owner}"
        actor_label = actor.lstrip("@")
        next_label = next_agent.lstrip("@")
        # Plain labels prevent Band from auto-waking ACP agents on every UI handoff;
        # manual @AgentName mentions in Band Desktop still trigger live agent replies.
        cli_message = f"{owner_handle} [{room_label}] {actor_label} -> {next_label}: {summary}"

        # 1. Live Band Desktop CLI dispatch (non-blocking background task)
        band_path = Path(self.settings.band_cli_path)
        if (
            self.settings.band_cli_live_dispatch
            and self.settings.band_war_room_id
            and band_path.exists()
        ):
            asyncio.create_task(
                self._send_cli_message(
                    sender_handle=sender_handle,
                    room_id=self.settings.band_war_room_id,
                    message=cli_message,
                )
            )
            return {
                "transport": "band_cli_daemon",
                "room": self.settings.band_war_room_id,
                "room_label": room_label,
                "sender": sender_handle,
                "target": target_handle,
                "max_turns": self.settings.band_max_agent_turns,
            }

        # 2. Optional HTTP bridge fallback
        payload = {
            "room": room_label,
            "actor": actor,
            "next_agent": next_agent,
            "message": f"{summary}\nNext: {next_agent}",
            "max_turns": self.settings.band_max_agent_turns,
        }
        if self.settings.band_ai_url:
            try:
                async with httpx.AsyncClient(timeout=0.5) as client:
                    resp = await client.post(
                        f"{self.settings.band_ai_url.rstrip('/')}/api/rooms/messages",
                        json=payload,
                    )
                    if resp.status_code < 400:
                        return {
                            "transport": "band_desktop_http",
                            "room": room_label,
                            "status_code": resp.status_code,
                        }
            except Exception:
                if not self.settings.band_ai_fallback_simulator:
                    raise

        return {"transport": "local_simulator", "room": room_label}
