"""TOFU SHA-256 certificate trust modal for self-signed / bare-IP HTTPS endpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static

from tlmc_terminal.api.discovery import TlsUntrustedCertChallenge


@dataclass(frozen=True)
class TlsTrustDecision:
    action: Literal["pin", "custom_ca", "try_http", "cancel"]
    pin_sha256: str | None = None
    ca_bundle_path: str | None = None


class TlsTrustModal(ModalScreen[TlsTrustDecision]):
    """Interactive X.509 fingerprint confirmation preventing silent HTTP downgrade."""

    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, challenge: TlsUntrustedCertChallenge) -> None:
        super().__init__(id="tls-trust-modal")
        self._challenge = challenge

    def compose(self) -> ComposeResult:
        tr = getattr(self.app, "translator", None)

        def _t(key: str, fallback: str) -> str:
            return tr.t(key) if tr is not None else fallback

        ch = self._challenge
        cert = ch.cert_info
        title = (
            _t("tls.pinMismatchTitle", "WARNING: TLS Certificate Fingerprint Changed!")
            if ch.is_pin_mismatch
            else _t("tls.untrustedTitle", "Untrusted / Self-Signed HTTPS Certificate")
        )
        with Vertical(classes="modal-card"):
            yield Static(title, classes="section-title")
            yield Static(f"{_t('tls.endpoint', 'Endpoint')}: {ch.candidate_url}")
            yield Static(f"{_t('tls.subject', 'Subject')}:  {cert.subject}")
            yield Static(f"{_t('tls.issuer', 'Issuer')}:   {cert.issuer}")
            if cert.not_before or cert.not_after:
                yield Static(f"{_t('tls.validity', 'Validity')}: {cert.not_before or '?'} → {cert.not_after or '?'}")
            yield Static(f"SHA-256:  {cert.formatted_fingerprint or '(unavailable)'}")
            if ch.is_pin_mismatch and ch.previous_pin_sha256:
                yield Static(f"{_t('tls.previousPin', 'Previous')}: {ch.previous_pin_sha256.upper()}", classes="muted")
            yield Label(_t("tls.customCaLabel", "Optional Custom CA Bundle (.pem/.crt):"))
            yield Input(placeholder="/path/to/ca-bundle.crt", id="tls-ca-path-input")
            with Horizontal(classes="row gap-1"):
                if cert.sha256_hex:
                    yield Button(_t("tls.trustAndPin", "Trust & Pin SHA-256"), id="tls-pin-btn", variant="primary")
                yield Button(_t("tls.useCustomCa", "Use Custom CA"), id="tls-ca-btn", variant="default")
                if ch.remaining_candidates:
                    yield Button(_t("tls.tryHttp", "Try HTTP Instead"), id="tls-http-btn", variant="warning")
                yield Button(_t("common.cancel", "Cancel"), id="tls-cancel-btn", variant="default")

    def action_cancel(self) -> None:
        self.dismiss(TlsTrustDecision(action="cancel"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "tls-pin-btn":
            self.dismiss(TlsTrustDecision(action="pin", pin_sha256=self._challenge.cert_info.sha256_hex))
        elif bid == "tls-ca-btn":
            ca_path = self.query_one("#tls-ca-path-input", Input).value.strip()
            if ca_path:
                self.dismiss(TlsTrustDecision(action="custom_ca", ca_bundle_path=ca_path))
        elif bid == "tls-http-btn":
            self.dismiss(TlsTrustDecision(action="try_http"))
        elif bid == "tls-cancel-btn":
            self.dismiss(TlsTrustDecision(action="cancel"))
