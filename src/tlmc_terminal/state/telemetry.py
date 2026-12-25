"""Shared global TelemetryStore polling /api/v1/status (10s) and /healthz (30s)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from tlmc_terminal.api.client import TlmcApiClient
from tlmc_terminal.state.resource import ResourceController, ResourceSnapshot
from tlmc_terminal.types import HealthPayload, PauseLevel, StatusPayload


class TelemetryStore:
    """Single deduplicated source of global status, healthz, and Pause control."""

    def __init__(self, client: TlmcApiClient, *, auto_poll: bool = True) -> None:
        self._client = client
        self.auto_poll = auto_poll
        self._listeners: list[Callable[[], None]] = []
        self.status_ctrl: ResourceController[StatusPayload] = ResourceController(
            fetcher=lambda: self._client.api_json("GET", "status"),
            on_change=lambda _: self._notify(),
        )
        self.health_ctrl: ResourceController[HealthPayload] = ResourceController(
            fetcher=self._client.fetch_healthz,
            on_change=lambda _: self._notify(),
        )

    @property
    def status(self) -> ResourceSnapshot[StatusPayload]:
        return self.status_ctrl.snapshot

    @property
    def health(self) -> ResourceSnapshot[HealthPayload]:
        return self.health_ctrl.snapshot

    @property
    def is_degraded(self) -> bool:
        return self.status.is_stale_error or self.health.is_stale_error

    @property
    def last_updated_at(self) -> float | None:
        return self.status.last_updated_at or self.health.last_updated_at

    def subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _unsub() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _unsub

    def _notify(self) -> None:
        for fn in list(self._listeners):
            try:
                fn()
            except Exception:
                pass

    async def refresh_all(self) -> None:
        await asyncio.gather(self.status_ctrl.reload(), self.health_ctrl.reload())

    async def set_pause(self, level: PauseLevel) -> None:
        await self._client.api_json("POST", "pause", {"level": level})
        await self.status_ctrl.reload()
