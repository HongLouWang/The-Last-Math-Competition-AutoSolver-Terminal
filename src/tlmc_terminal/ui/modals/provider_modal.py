"""ProviderCreateEditModal and 6-rate ModelPricingModal for AI & Routing."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static, Switch

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import (
    PROVIDER_PROTOCOLS,
    format_nullable_rate,
    parse_nullable_rate,
)

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class ProviderCreateEditModal(ModalScreen[None]):
    """Create or edit a metered API provider (with optional preset selector on create)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        *,
        provider: dict[str, Any] | None = None,
        presets: list[dict[str, Any]] | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="provider-modal")
        self._provider = provider
        self._presets = list(presets or [])
        self._on_saved = on_saved
        self._preset_models: list[dict[str, Any]] = []
        self._is_edit = provider is not None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        p = self._provider or {}
        title = tr.t("routing.editProvider") if self._is_edit else tr.t("routing.addProvider")
        with Vertical(classes="modal-card"):
            yield Static(title, classes="section-title")
            if not self._is_edit and self._presets:
                opts = [("Custom", "")] + [
                    (
                        f"{pr.get('display_name') or pr.get('preset_id') or pr.get('id')} ({pr.get('protocol') or 'openai_chat'})",
                        str(pr.get("preset_id") or pr.get("id")),
                    )
                    for pr in self._presets
                ]
                yield Label(tr.t("routing.providerPreset"))
                yield Select(opts, value="", id="prov-preset-select")

            yield Label(tr.t("routing.providerId"))
            yield Input(
                value=str(p.get("id") or ""),
                placeholder="e.g. deepseek",
                id="prov-id-input",
                disabled=self._is_edit,
            )
            yield Label(tr.t("routing.providerDisplayName"))
            yield Input(
                value=str(p.get("display_name") or ""),
                placeholder="e.g. DeepSeek API",
                id="prov-name-input",
            )
            yield Label(tr.t("routing.providerProtocol"))
            cur_proto = str(p.get("protocol") or "openai_chat")
            if cur_proto not in PROVIDER_PROTOCOLS:
                cur_proto = "openai_chat"
            yield Select(
                [(proto, proto) for proto in PROVIDER_PROTOCOLS],
                value=cur_proto,
                id="prov-protocol-select",
            )
            yield Label(tr.t("routing.providerBaseUrl"))
            yield Input(
                value=str(p.get("base_url") or ""),
                placeholder="https://api.deepseek.com/v1",
                id="prov-base-url-input",
            )
            yield Label(tr.t("routing.providerHeaders"))
            headers_str = json.dumps(p.get("custom_headers") or {})
            yield Input(value=headers_str, placeholder="{}", id="prov-headers-input")
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.providerEnabled"))
                yield Switch(value=bool(p.get("enabled", True)), id="prov-enabled-switch")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="prov-cancel-btn")
                yield Button(tr.t("common.save"), id="prov-save-btn", variant="primary")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id != "prov-preset-select":
            return
        pid = "" if event.value is Select.BLANK else str(event.value)
        preset = next(
            (pr for pr in self._presets if str(pr.get("preset_id") or pr.get("id")) == pid),
            None,
        )
        if preset is None:
            self._preset_models = []
            self.query_one("#prov-id-input", Input).value = ""
            self.query_one("#prov-name-input", Input).value = ""
            self.query_one("#prov-base-url-input", Input).value = ""
            self.query_one("#prov-headers-input", Input).value = "{}"
            return
        self.query_one("#prov-id-input", Input).value = str(preset.get("id") or pid)
        self.query_one("#prov-name-input", Input).value = str(preset.get("display_name") or "")
        proto = str(preset.get("protocol") or "openai_chat")
        if proto in PROVIDER_PROTOCOLS:
            self.query_one("#prov-protocol-select", Select).value = proto
        self.query_one("#prov-base-url-input", Input).value = str(preset.get("base_url") or "")
        self.query_one("#prov-headers-input", Input).value = json.dumps(preset.get("custom_headers") or {})
        self._preset_models = [{**dict(m), "source": str(m.get("source") or "preset")} for m in (preset.get("models") or [])]

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prov-cancel-btn":
            self.dismiss(None)
        elif event.button.id == "prov-save-btn":
            self._submit()

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        pid = self.query_one("#prov-id-input", Input).value.strip()
        display_name = self.query_one("#prov-name-input", Input).value.strip()
        proto_val = self.query_one("#prov-protocol-select", Select).value
        protocol = "openai_chat" if proto_val is Select.BLANK else str(proto_val)
        base_url = self.query_one("#prov-base-url-input", Input).value.strip()
        raw_headers = self.query_one("#prov-headers-input", Input).value.strip() or "{}"
        enabled = self.query_one("#prov-enabled-switch", Switch).value

        if not pid or not display_name or not base_url:
            self.app.notify("Provider ID, Display Name, and Base URL are required.", severity="error")
            return
        try:
            parsed_headers = json.loads(raw_headers)
            if not isinstance(parsed_headers, dict):
                raise ValueError("Custom headers must be a JSON object")
            custom_headers = {str(k): str(v) for k, v in parsed_headers.items()}
        except ValueError as exc:
            self.app.notify(f"Invalid custom headers JSON: {exc}", severity="error")
            return

        try:
            if self._is_edit:
                await client.api_json(
                    "PUT",
                    f"providers/{quote(pid, safe='')}",
                    {
                        "display_name": display_name,
                        "protocol": protocol,
                        "base_url": base_url,
                        "custom_headers": custom_headers,
                        "enabled": enabled,
                    },
                )
            else:
                payload: dict[str, Any] = {
                    "id": pid,
                    "display_name": display_name,
                    "protocol": protocol,
                    "base_url": base_url,
                    "custom_headers": custom_headers,
                    "enabled": enabled,
                }
                if self._preset_models:
                    payload["models"] = self._preset_models
                await client.api_json("POST", "providers", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")


class ModelPricingModal(ModalScreen[None]):
    """Upsert a provider model and its 6 nullable USD/1M-token rates (0 = Free, blank = Fallback)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        provider_id: str,
        *,
        provider_kind: str = "metered_api",
        model: dict[str, Any] | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="model-pricing-modal")
        self._provider_id = provider_id
        self._provider_kind = provider_kind
        self._model = model
        self._on_saved = on_saved
        self._is_edit = model is not None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        m = self._model or {}
        title = tr.t("routing.editModel") if self._is_edit else tr.t("routing.addModel")
        is_metered = self._provider_kind != "subscription"
        rate_cls = "row gap-1" if is_metered else "row gap-1 hidden"
        with Vertical(classes="modal-card"):
            yield Static(f"{title} ({self._provider_id})", classes="section-title")
            if is_metered:
                yield Static(tr.t("routing.priceHint"), classes="muted")
            yield Label(tr.t("routing.modelId"))
            yield Input(
                value=str(m.get("model_id") or ""),
                placeholder="e.g. deepseek-reasoner or openai/gpt-4.1",
                id="mp-model-id",
                disabled=self._is_edit,
            )
            yield Label(tr.t("routing.modelDisplayName"))
            yield Input(value=str(m.get("display_name") or ""), id="mp-display-name")
            with Horizontal(classes=rate_cls):
                yield Label(tr.t("routing.priceInput"))
                yield Input(value=format_nullable_rate(m.get("input_per_1m_usd")), placeholder="blank=Fallback", id="mp-input-rate")
                yield Label(tr.t("routing.priceOutput"))
                yield Input(value=format_nullable_rate(m.get("output_per_1m_usd")), placeholder="blank=Fallback", id="mp-output-rate")
            with Horizontal(classes=rate_cls):
                yield Label(tr.t("routing.priceCacheHit"))
                yield Input(value=format_nullable_rate(m.get("cache_hit_per_1m_usd")), placeholder="blank=Fallback", id="mp-cache-hit-rate")
                yield Label(tr.t("routing.priceCacheMiss"))
                yield Input(value=format_nullable_rate(m.get("cache_miss_per_1m_usd")), placeholder="blank=Fallback", id="mp-cache-miss-rate")
            with Horizontal(classes=rate_cls):
                yield Label(tr.t("routing.priceCacheWrite30m"))
                yield Input(value=format_nullable_rate(m.get("cache_write_30m_per_1m_usd")), placeholder="blank=Fallback", id="mp-cache-w30m-rate")
                yield Label(tr.t("routing.priceCacheWrite12h"))
                yield Input(value=format_nullable_rate(m.get("cache_write_12h_per_1m_usd")), placeholder="blank=Fallback", id="mp-cache-w12h-rate")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="mp-cancel-btn")
                yield Button(tr.t("common.save"), id="mp-save-btn", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "mp-cancel-btn":
            self.dismiss(None)
        elif event.button.id == "mp-save-btn":
            self._submit()

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        model_id = self.query_one("#mp-model-id", Input).value.strip()
        if not model_id:
            self.app.notify("Model ID is required.", severity="error")
            return
        display_name = self.query_one("#mp-display-name", Input).value.strip() or None
        try:
            payload: dict[str, Any] = {
                "model_id": model_id,
                "display_name": display_name,
                "input_per_1m_usd": parse_nullable_rate(self.query_one("#mp-input-rate", Input).value),
                "output_per_1m_usd": parse_nullable_rate(self.query_one("#mp-output-rate", Input).value),
                "cache_hit_per_1m_usd": parse_nullable_rate(self.query_one("#mp-cache-hit-rate", Input).value),
                "cache_miss_per_1m_usd": parse_nullable_rate(self.query_one("#mp-cache-miss-rate", Input).value),
                "cache_write_30m_per_1m_usd": parse_nullable_rate(self.query_one("#mp-cache-w30m-rate", Input).value),
                "cache_write_12h_per_1m_usd": parse_nullable_rate(self.query_one("#mp-cache-w12h-rate", Input).value),
                "source": str((self._model or {}).get("source") or "manual"),
            }
        except ValueError as exc:
            self.app.notify(f"Invalid pricing rate: {exc}", severity="error")
            return

        try:
            await client.api_json("PUT", f"providers/{quote(self._provider_id, safe='')}/models", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
