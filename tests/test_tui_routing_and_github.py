from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


def _mock_base_shell(router: respx.MockRouter) -> None:
    router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
    router.get("https://10.0.0.8/healthz").mock(
        return_value=httpx.Response(
            200,
            json={"status": "ok", "service": "tlmc-autosolver-dashboard-server", "timestamp_utc": "2026-12-26T10:00:00Z"},
        )
    )
    router.get("https://10.0.0.8/api/v1/status").mock(
        return_value=httpx.Response(
            200,
            json={
                "effective_pause": "none",
                "config_pause": "none",
                "redis_pause": "none",
                "dry_run": True,
                "problems": {},
                "tasks": {},
                "running": [],
            },
        )
    )
    router.get("https://10.0.0.8/api/v1/quota").mock(
        return_value=httpx.Response(200, json={"mode": "managed", "slots": {}, "accounts": []})
    )
    router.get("https://10.0.0.8/api/v1/events").mock(
        return_value=httpx.Response(200, json={"items": [], "next_after_id": 0})
    )
    router.get("https://10.0.0.8/api/v1/config").mock(
        return_value=httpx.Response(200, json={"review": {"independence": "distinct_provider"}})
    )


@pytest.mark.asyncio
async def test_routing_view_four_tabs_and_modals(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    created_providers: list[dict] = []
    upserted_models: list[dict] = []
    deleted_model_queries: list[str] = []
    created_accounts: list[dict] = []
    created_profiles: list[dict] = []
    updated_roles: list[dict] = []

    providers_state = [
        {
            "id": "zai_sub",
            "display_name": "z.ai Coding Plan",
            "kind": "subscription",
            "is_builtin": True,
            "protocol": "cli_native",
            "base_url": None,
            "custom_headers": {},
            "enabled": True,
            "models": [],
            "accounts_count": 0,
            "profiles_count": 0,
        },
        {
            "id": "deepseek",
            "display_name": "DeepSeek",
            "kind": "metered_api",
            "is_builtin": False,
            "protocol": "openai_chat",
            "base_url": "https://api.deepseek.com/v1",
            "custom_headers": {},
            "enabled": True,
            "models": [
                {
                    "provider_id": "deepseek",
                    "model_id": "openai/gpt-4.1",
                    "display_name": "GPT 4.1",
                    "input_per_1m_usd": 2.0,
                    "output_per_1m_usd": 8.0,
                    "cache_hit_per_1m_usd": 0.5,
                    "cache_miss_per_1m_usd": None,
                    "cache_write_30m_per_1m_usd": 0.0,
                    "cache_write_12h_per_1m_usd": None,
                    "source": "manual",
                }
            ],
            "accounts_count": 0,
            "profiles_count": 0,
        },
    ]

    with respx.mock(assert_all_called=False) as router:
        _mock_base_shell(router)
        router.get("https://10.0.0.8/api/v1/routing/capabilities").mock(
            return_value=httpx.Response(
                200,
                json={
                    "agents": {},
                    "builtin_providers": [],
                    "metered_presets": [
                        {
                            "preset_id": "deepseek",
                            "id": "deepseek",
                            "display_name": "DeepSeek API",
                            "protocol": "openai_chat",
                            "base_url": "https://api.deepseek.com/v1",
                            "models": [],
                        }
                    ],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/providers").mock(
            return_value=httpx.Response(200, json={"items": providers_state})
        )
        router.get("https://10.0.0.8/api/v1/accounts").mock(
            return_value=httpx.Response(200, json={"mode": "managed", "accounts": []})
        )
        router.get("https://10.0.0.8/api/v1/profiles").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "name": "prover_glm5",
                            "coding_agent": "zcode",
                            "provider_id": "zai_sub",
                            "provider_kind": "subscription",
                            "model_id": "glm-5",
                            "thinking_effort": "high",
                            "description": None,
                            "allowed_accounts": [],
                            "referenced_by_roles": ["prover"],
                        }
                    ]
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/roles").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "role": "prover",
                            "enabled": True,
                            "follow_role": None,
                            "steps": ["prover_glm5"],
                            "effective_steps": ["prover_glm5"],
                            "selection_policy": "earliest_reset_balanced",
                            "weekly_min": 0.05,
                            "five_hour_min": 0.05,
                            "timeout_hours": 2.0,
                            "extra_options": {},
                            "available_slots": 2,
                        }
                    ]
                },
            )
        )

        def on_create_provider(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            created_providers.append(body)
            return httpx.Response(200, json={"provider": body})

        def on_upsert_model(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            upserted_models.append(body)
            return httpx.Response(200, json={"model": body})

        def on_delete_model(request: httpx.Request) -> httpx.Response:
            deleted_model_queries.append(str(request.url))
            return httpx.Response(200, json={"deleted": {"provider_id": "deepseek", "model_id": "openai/gpt-4.1"}})

        def on_create_account(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            created_accounts.append(body)
            return httpx.Response(200, json={"account": body})

        def on_create_profile(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            created_profiles.append(body)
            return httpx.Response(200, json={"profile": body})

        def on_update_role(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            updated_roles.append(body)
            return httpx.Response(200, json={"role": body})

        router.post("https://10.0.0.8/api/v1/providers").mock(side_effect=on_create_provider)
        router.put("https://10.0.0.8/api/v1/providers/zai_sub/models").mock(side_effect=on_upsert_model)
        router.put("https://10.0.0.8/api/v1/providers/deepseek/models").mock(side_effect=on_upsert_model)
        router.delete("https://10.0.0.8/api/v1/providers/deepseek/models").mock(side_effect=on_delete_model)
        router.post("https://10.0.0.8/api/v1/accounts").mock(side_effect=on_create_account)
        router.post("https://10.0.0.8/api/v1/profiles").mock(side_effect=on_create_profile)
        router.put("https://10.0.0.8/api/v1/roles/prover").mock(side_effect=on_update_role)

        async with app.run_test(size=(150, 50)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("7")
            await pilot.pause(0.2)
            assert app.screen.query_one("#routing-view") is not None

            # 1. Create provider via ProviderCreateEditModal
            await pilot.click("#btn-add-provider")
            await pilot.pause(0.15)
            assert app.screen.id == "provider-modal"
            app.screen.query_one("#prov-id-input").value = "deepseek_alt"
            app.screen.query_one("#prov-name-input").value = "DeepSeek Alt"
            app.screen.query_one("#prov-base-url-input").value = "https://api.deepseek.com/v1"
            await pilot.click("#prov-save-btn")
            await pilot.pause(0.15)
            assert len(created_providers) == 1
            assert created_providers[0]["id"] == "deepseek_alt"

            # 2. Upsert 6-rate model pricing preserving explicit 0.0 vs blank None
            routing_view = app.screen.query_one("#routing-view")
            routing_view._selected_provider_id = "deepseek"
            routing_view._render_selected_provider_models()
            await pilot.pause(0.05)

            await pilot.click("#btn-add-model")
            await pilot.pause(0.15)
            assert app.screen.id == "model-pricing-modal"
            app.screen.query_one("#mp-model-id").value = "deepseek-reasoner"
            app.screen.query_one("#mp-input-rate").value = "0.55"
            app.screen.query_one("#mp-output-rate").value = "2.19"
            app.screen.query_one("#mp-cache-hit-rate").value = "0.14"
            app.screen.query_one("#mp-cache-miss-rate").value = ""
            app.screen.query_one("#mp-cache-w30m-rate").value = "0"
            app.screen.query_one("#mp-cache-w12h-rate").value = ""
            await pilot.click("#mp-save-btn")
            await pilot.pause(0.15)
            assert len(upserted_models) == 1
            assert upserted_models[0]["model_id"] == "deepseek-reasoner"
            assert upserted_models[0]["cache_write_30m_per_1m_usd"] == 0.0
            assert upserted_models[0]["cache_miss_per_1m_usd"] is None
            assert upserted_models[0]["cache_write_12h_per_1m_usd"] is None

            # Verify slash-safe model delete uses query parameter
            del_btn = app.screen.query_one("#btn-delete-model")
            del_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#btn-delete-model")
            await pilot.pause(0.15)
            assert app.screen.id == "confirm-modal"
            await pilot.click("#confirm-accept-btn")
            await pilot.pause(0.15)
            assert len(deleted_model_queries) == 1
            assert "model_id=openai%2Fgpt-4.1" in deleted_model_queries[0]

            # 3. Switch to Accounts tab and create a zai_sub coding_plan_key account
            await pilot.click("#--content-tab-tab-accounts")
            await pilot.pause(0.15)
            add_acct = app.screen.query_one("#btn-add-account")
            add_acct.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#btn-add-account")
            await pilot.pause(0.15)
            assert app.screen.id == "account-form-modal"
            app.screen.query_one("#acct-name-input").value = "zai-cp-1"
            app.screen.query_one("#acct-provider-select").value = "zai_sub"
            await pilot.pause(0.05)
            app.screen.query_one("#acct-auth-method-select").value = "coding_plan_key"
            app.screen.query_one("#acct-secret-input").value = "sk-zai-secret"
            app.screen.query_one("#acct-daily-budget-input").value = "12.5"
            save_acct = app.screen.query_one("#acct-save-btn")
            save_acct.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#acct-save-btn")
            await pilot.pause(0.15)
            assert len(created_accounts) == 1
            assert created_accounts[0]["name"] == "zai-cp-1"
            assert created_accounts[0]["provider_id"] == "zai_sub"
            assert created_accounts[0]["auth_method"] == "coding_plan_key"
            assert created_accounts[0]["coding_plan_key"] == "sk-zai-secret"
            assert created_accounts[0]["daily_budget_usd"] == 12.5

            # 4. Switch to Profiles tab and create a profile
            await pilot.click("#--content-tab-tab-profiles")
            await pilot.pause(0.15)
            add_prof = app.screen.query_one("#btn-add-profile")
            add_prof.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#btn-add-profile")
            await pilot.pause(0.15)
            assert app.screen.id == "profile-edit-modal"
            app.screen.query_one("#prof-name-input").value = "prover_deepseek"
            app.screen.query_one("#prof-agent-select").value = "zcode"
            app.screen.query_one("#prof-provider-select").value = "deepseek"
            app.screen.query_one("#prof-model-input").value = "deepseek-reasoner"
            app.screen.query_one("#prof-effort-select").value = "high"
            save_prof = app.screen.query_one("#prof-save-btn")
            save_prof.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#prof-save-btn")
            await pilot.pause(0.15)
            assert len(created_profiles) == 1
            assert created_profiles[0]["name"] == "prover_deepseek"
            assert created_profiles[0]["provider_id"] == "deepseek"
            assert created_profiles[0]["thinking_effort"] == "high"

            # 5. Switch to Role Routing tab and update prover steps
            await pilot.click("#--content-tab-tab-roles")
            await pilot.pause(0.15)
            edit_role = app.screen.query_one("#btn-edit-role")
            edit_role.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#btn-edit-role")
            await pilot.pause(0.15)
            assert app.screen.id == "role-route-modal"
            app.screen.query_one("#role-timeout-input").value = "3.5"
            save_role = app.screen.query_one("#role-save-btn")
            save_role.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#role-save-btn")
            await pilot.pause(0.15)
            assert len(updated_roles) == 1
            assert updated_roles[0]["timeout_hours"] == 3.5
            assert updated_roles[0]["steps"] == ["prover_glm5"]


@pytest.mark.asyncio
async def test_github_view_create_and_test_pat(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    created_gh: list[dict] = []
    tested_gh: list[dict] = []

    with respx.mock(assert_all_called=False) as router:
        _mock_base_shell(router)
        router.get("https://10.0.0.8/api/v1/github-accounts").mock(
            return_value=httpx.Response(
                200,
                json={
                    "upstream_repo": "RSI-Labs/The-Last-Math-Competition",
                    "items": [
                        {
                            "id": "gh1",
                            "name": "gh-main",
                            "github_id": "alice",
                            "fork_repo": "alice/The-Last-Math-Competition",
                            "can_sync": True,
                            "can_submit": True,
                            "priority": 100,
                            "max_concurrent": 8,
                            "active_leases": 0,
                            "min_remaining_ratio": 0.05,
                            "status": "active",
                            "rate_limit_remaining": 4950,
                            "rate_limit_limit": 5000,
                        }
                    ],
                },
            )
        )

        def on_create_gh(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            created_gh.append(body)
            return httpx.Response(200, json={"github_account": body})

        def on_test_gh(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            tested_gh.append(body)
            return httpx.Response(200, json={"ok": True, "rate_limit_remaining": 4999, "rate_limit_limit": 5000})

        router.post("https://10.0.0.8/api/v1/github-accounts").mock(side_effect=on_create_gh)
        router.post("https://10.0.0.8/api/v1/github-accounts/test").mock(side_effect=on_test_gh)

        async with app.run_test(size=(140, 44)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("g")
            await pilot.pause(0.2)
            assert app.screen.query_one("#github-view") is not None

            await pilot.click("#gh-add-btn")
            await pilot.pause(0.15)
            assert app.screen.id == "github-account-modal"
            app.screen.query_one("#gh-name-input").value = "gh-submit-2"
            app.screen.query_one("#gh-id-input").value = "bob"
            app.screen.query_one("#gh-token-input").value = "ghp_test_token"
            app.screen.query_one("#gh-can-sync-switch").value = True
            app.screen.query_one("#gh-can-submit-switch").value = True

            # Missing fork_repo when can_submit=True should block submit
            gh_save = app.screen.query_one("#gh-save-btn")
            gh_save.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#gh-save-btn")
            await pilot.pause(0.1)
            assert len(created_gh) == 0

            # Providing fork_repo allows submit
            app.screen.query_one("#gh-fork-input").value = "bob/The-Last-Math-Competition"
            gh_save.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#gh-save-btn")
            await pilot.pause(0.15)
            assert len(created_gh) == 1
            assert created_gh[0]["name"] == "gh-submit-2"
            assert created_gh[0]["fork_repo"] == "bob/The-Last-Math-Competition"

            # Trigger Test PAT from GitHubView toolbar
            await pilot.click("#gh-test-btn")
            await pilot.pause(0.15)
            assert len(tested_gh) == 1
            assert tested_gh[0] == {"name": "gh-main"}
