"""Generic async stale-while-revalidate (SWR) ResourceController."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from tlmc_terminal.api.client import ApiError

T = TypeVar("T")
_TRANSIENT_STATUSES = frozenset({0, 502, 503, 504})


@dataclass(frozen=True)
class ResourceSnapshot(Generic[T]):
    """Immutable view of a fetched resource supporting stale-snapshot retention."""

    data: T | None = None
    error: ApiError | None = None
    initial_loading: bool = True
    is_refreshing: bool = False
    is_stale_error: bool = False
    last_updated_at: float | None = None


class ResourceController(Generic[T]):
    """Deduplicated async resource loader with 503/504 stale-snapshot preservation."""

    def __init__(
        self,
        fetcher: Callable[[], Awaitable[T]],
        on_change: Callable[[ResourceSnapshot[T]], None] | None = None,
    ) -> None:
        self._fetcher = fetcher
        self._on_change = on_change
        self._snapshot: ResourceSnapshot[T] = ResourceSnapshot()
        self._in_flight: asyncio.Task[ResourceSnapshot[T]] | None = None

    @property
    def snapshot(self) -> ResourceSnapshot[T]:
        return self._snapshot

    def set_fetcher(self, fetcher: Callable[[], Awaitable[T]], *, reset_data: bool = False) -> None:
        self._fetcher = fetcher
        if reset_data:
            self._emit(ResourceSnapshot(data=None, error=None, initial_loading=True))

    def _emit(self, snap: ResourceSnapshot[T]) -> None:
        self._snapshot = snap
        if self._on_change is not None:
            self._on_change(snap)

    async def reload(self) -> ResourceSnapshot[T]:
        if self._in_flight is not None and not self._in_flight.done():
            return await self._in_flight
        self._in_flight = asyncio.create_task(self._run_fetch())
        try:
            return await self._in_flight
        finally:
            self._in_flight = None

    async def _run_fetch(self) -> ResourceSnapshot[T]:
        prev = self._snapshot
        has_data = prev.data is not None
        self._emit(
            ResourceSnapshot(
                data=prev.data,
                error=prev.error if has_data else None,
                initial_loading=not has_data,
                is_refreshing=has_data,
                is_stale_error=prev.is_stale_error,
                last_updated_at=prev.last_updated_at,
            )
        )
        try:
            fresh = await self._fetcher()
        except ApiError as exc:
            if has_data and exc.status in _TRANSIENT_STATUSES:
                snap = ResourceSnapshot(
                    data=prev.data,
                    error=exc,
                    initial_loading=False,
                    is_refreshing=False,
                    is_stale_error=True,
                    last_updated_at=prev.last_updated_at,
                )
            else:
                snap = ResourceSnapshot(
                    data=prev.data if exc.status != 401 else None,
                    error=exc,
                    initial_loading=False,
                    is_refreshing=False,
                    is_stale_error=has_data and exc.status != 401,
                    last_updated_at=prev.last_updated_at,
                )
            self._emit(snap)
            return snap
        except Exception as exc:
            err = ApiError(0, "unexpected_error", str(exc))
            snap = ResourceSnapshot(
                data=prev.data,
                error=err,
                initial_loading=False,
                is_refreshing=False,
                is_stale_error=has_data,
                last_updated_at=prev.last_updated_at,
            )
            self._emit(snap)
            return snap

        snap = ResourceSnapshot(
            data=fresh,
            error=None,
            initial_loading=False,
            is_refreshing=False,
            is_stale_error=False,
            last_updated_at=time.time(),
        )
        self._emit(snap)
        return snap
