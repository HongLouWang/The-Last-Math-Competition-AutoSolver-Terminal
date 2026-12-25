"""Structured modal editor for *.fallbacks (list of RoleFallbackSpec)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static

from tlmc_terminal.types import CODING_AGENT_IDS


class FallbackChainModal(ModalScreen[None]):
    """Add, reorder, and delete RoleFallbackSpec entries ({cli, model, reasoning_level, effort})."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        field_path: str,
        initial: list[dict[str, Any]],
        *,
        on_apply: Callable[[list[dict[str, Any]]], None],
    ) -> None:
        super().__init__(id="fallback-chain-modal")
        self._field_path = field_path
        self._items: list[dict[str, Any]] = [dict(x) for x in initial if isinstance(x, dict)]
        self._on_apply = on_apply

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-card"):
            yield Static(f"Edit Fallback Chain: {self._field_path}", classes="section-title")
            yield Vertical(id="fb-list-host")
            with Horizontal(classes="row gap-1"):
                yield Select([(c, c) for c in CODING_AGENT_IDS], value="agy", id="fb-new-cli")
                yield Input(placeholder="model name", id="fb-new-model")
                yield Input(placeholder="reasoning (opt)", id="fb-new-reasoning")
                yield Input(placeholder="effort (opt)", id="fb-new-effort")
                yield Button("+ Add", id="fb-add-btn", variant="primary")
            with Horizontal(classes="row gap-1"):
                yield Button("Cancel", id="fb-cancel-btn")
                yield Button("Apply", id="fb-apply-btn", variant="primary")

    def on_mount(self) -> None:
        self.call_after_refresh(self._refresh_list)

    async def _refresh_list(self) -> None:
        host = self.query_one("#fb-list-host", Vertical)
        await host.remove_children()
        if not self._items:
            await host.mount(Static("No fallback entries.", classes="muted"))
            return
        for idx, item in enumerate(self._items):
            desc = f"{idx + 1}. {item.get('cli', '-')} / {item.get('model', '-')}"
            if item.get("reasoning_level"):
                desc += f" · reasoning={item['reasoning_level']}"
            if item.get("effort"):
                desc += f" · effort={item['effort']}"
            await host.mount(
                Horizontal(
                    Static(desc),
                    Button("↑", id=f"fb-up-{idx}"),
                    Button("↓", id=f"fb-dn-{idx}"),
                    Button("✕", id=f"fb-del-{idx}", variant="error"),
                    classes="row gap-1",
                )
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "fb-cancel-btn":
            self.dismiss(None)
        elif bid == "fb-apply-btn":
            self._on_apply(self._items)
            self.dismiss(None)
        elif bid == "fb-add-btn":
            cli = str(self.query_one("#fb-new-cli", Select).value or "agy")
            model = self.query_one("#fb-new-model", Input).value.strip()
            if not model:
                self.app.notify("Model name is required.", severity="error")
                return
            entry: dict[str, Any] = {"cli": cli, "model": model}
            reasoning = self.query_one("#fb-new-reasoning", Input).value.strip()
            effort = self.query_one("#fb-new-effort", Input).value.strip()
            if reasoning:
                entry["reasoning_level"] = reasoning
            if effort:
                entry["effort"] = effort
            self._items.append(entry)
            self.query_one("#fb-new-model", Input).value = ""
            self.query_one("#fb-new-reasoning", Input).value = ""
            self.query_one("#fb-new-effort", Input).value = ""
            self.call_after_refresh(self._refresh_list)
        elif bid.startswith("fb-up-"):
            i = int(bid.removeprefix("fb-up-"))
            if i > 0:
                self._items[i - 1], self._items[i] = self._items[i], self._items[i - 1]
                self.call_after_refresh(self._refresh_list)
        elif bid.startswith("fb-dn-"):
            i = int(bid.removeprefix("fb-dn-"))
            if i < len(self._items) - 1:
                self._items[i + 1], self._items[i] = self._items[i], self._items[i + 1]
                self.call_after_refresh(self._refresh_list)
        elif bid.startswith("fb-del-"):
            i = int(bid.removeprefix("fb-del-"))
            if 0 <= i < len(self._items):
                self._items.pop(i)
                self.call_after_refresh(self._refresh_list)
