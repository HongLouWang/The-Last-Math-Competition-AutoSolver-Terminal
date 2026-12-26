"""Stage 2 (P1) tests: dual-mode topology import/export, review.independence, account detail readings, protected config unlock, and rework row ops."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app
from tests.test_tui_routing_and_github import _mock_base_shell


@pytest.mark.asyncio
async def test_stage2_routing_dual_mode_import_export_and_review_independence(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    imported_payloads: list[dict] = []
    config_patches: list[dict] = []

    with respx.mock(assert_all_called=False) as router:
        _mock_base_shell(router)
        router.get("https://10.0.0.8/api/v1/routing/capabilities").mock(
            return_value=httpx.Response(200, json={"agents": {}, "builtin_providers": [], "metered_presets": []})
        )
        router.get("https://10.0.0.8/api/v1/providers").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": "zai_sub", "display_name": "z.ai", "kind": "subscription", "is_builtin": True, "protocol": "zai_sub", "models": [], "accounts_count": 1, "profiles_count": 1}]},
            )
        )
        router.get("https://10.0.0.8/api/v1/accounts").mock(return_value=httpx.Response(200, json={"mode": "managed", "accounts": []}))
        router.get("https://10.0.0.8/api/v1/profiles").mock(return_value=httpx.Response(200, json={"items": []}))
        router.get("https://10.0.0.8/api/v1/roles").mock(return_value=httpx.Response(200, json={"items": []}))
        router.get("https://10.0.0.8/api/v1/config").mock(
            return_value=httpx.Response(200, json={"review": {"independence": "distinct_provider"}})
        )
        router.post("https://10.0.0.8/api/v1/routing/export").mock(
            return_value=httpx.Response(200, json={"bundle": {"providers": [], "profiles": [], "roles": []}})
        )

        def on_import(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            imported_payloads.append(body)
            return httpx.Response(200, json={"ok": True})

        def on_put_cfg(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            config_patches.append(body)
            return httpx.Response(200, json={"ok": True, "revision": 12})

        router.post("https://10.0.0.8/api/v1/routing/import").mock(side_effect=on_import)
        router.put("https://10.0.0.8/api/v1/config").mock(side_effect=on_put_cfg)

        async with app.run_test(size=(150, 50)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("7")
            await pilot.pause(0.2)

            # 1. Dual-mode Export to local .json file
            await pilot.click("#routing-export-btn")
            await pilot.pause(0.15)
            assert app.screen.id == "routing-export-modal"
            out_file = tmp_path / "exported_topology.json"
            app.screen.query_one("#routing-export-path-input").value = str(out_file)
            await pilot.click("#routing-export-save-btn")
            await pilot.pause(0.1)
            assert json.loads(out_file.read_text(encoding="utf-8")) == {"providers": [], "profiles": [], "roles": []}
            await pilot.click("#routing-export-close-btn")
            await pilot.pause(0.1)

            # 2. Dual-mode Import from local .json file
            await pilot.click("#routing-import-btn")
            await pilot.pause(0.15)
            assert app.screen.id == "routing-import-modal"
            app.screen.query_one("#routing-import-path-input").value = str(out_file)
            await pilot.click("#routing-import-load-file-btn")
            await pilot.pause(0.1)
            app.screen.query_one("#routing-import-overwrite").value = True
            submit_btn = app.screen.query_one("#routing-import-submit-btn")
            submit_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#routing-import-submit-btn")
            await pilot.pause(0.15)
            assert imported_payloads == [{"bundle": {"providers": [], "profiles": [], "roles": []}, "overwrite": True}]

            # 3. Update review.independence from Role Routing tab
            await pilot.click("#--content-tab-tab-roles")
            await pilot.pause(0.1)
            app.screen.query_one("#routing-review-indep-select").value = "distinct_model"
            await pilot.pause(0.15)
            assert config_patches == [{"patch": {"review.independence": "distinct_model"}}]


@pytest.mark.asyncio
async def test_stage2_config_protected_unlock_shows_all_fields_in_basic_mode(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    with respx.mock(assert_all_called=False) as router:
        _mock_base_shell(router)
        router.get("https://10.0.0.8/api/v1/config").mock(
            return_value=httpx.Response(
                200,
                json={
                    "max_parallel": 4,
                    "upstream_repo": "RSI-Labs/The-Last-Math-Competition",
                    "isolation": {"enabled": True, "blocked_urls": ["https://github.com/org/repo"]},
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/config/schema").mock(
            return_value=httpx.Response(200, json={"editable": ["max_parallel"], "protected": ["upstream_repo"], "settings_schema": {}})
        )
        router.get("https://10.0.0.8/api/v1/config/revisions").mock(return_value=httpx.Response(200, json={"items": []}))

        async with app.run_test(size=(140, 48)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("0")
            await pilot.pause(0.2)

            # Unlocking protected in Basic mode MUST make upstream_repo and isolation.blocked_urls directly visible
            unlock_btn = app.screen.query_one("#cfg-unlock-protected-btn")
            unlock_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#cfg-unlock-protected-btn")
            await pilot.pause(0.15)
            assert app.screen.query_one("#cfg-input-upstream_repo").value == "RSI-Labs/The-Last-Math-Competition"
            assert app.screen.query_one("#cfg-sl-isolation__blocked_urls") is not None
