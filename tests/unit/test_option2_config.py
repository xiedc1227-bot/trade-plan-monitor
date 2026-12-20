"""Option two must remain opt-in for existing local installations."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from trade_plan_monitor.config import (
    ApplicationConfiguration,
    NotificationConfiguration,
    NotificationDestination,
    load_application_config,
)


def test_legacy_yaml_preserves_settings_and_defaults_new_sections_off(tmp_path: Path) -> None:
    path = tmp_path / "app.yaml"
    path.write_text("web: {port: 9010}\nai: {model: fixture}\n", encoding="utf-8")
    config = load_application_config(path)

    assert config.web.port == 9010
    assert config.ai.model == "fixture"
    assert config.ai.prompt_version == "plan-extract-v12"
    assert config.cache.model_dump() == {
        "enabled": False,
        "max_entries_per_namespace": 64,
        "company_ttl_seconds": 86400,
        "financial_ttl_seconds": 86400,
        "news_ttl_seconds": 900,
    }
    assert config.research.model_dump() == {
        "enabled": False,
        "proposal_enabled": False,
        "ordinary_rules_enabled": False,
        "allow_supplement_import": True,
        "auto_fetch_company_data": False,
        "tushare_supplements": (),
        "supplement_scope": "",
        "max_concurrent_jobs": 1,
        "template_version": "cn-daily-plan-v1",
    }
    assert not config.charts.enhanced_enabled
    assert not config.notifications.external_enabled
    assert config.notifications.destinations == {}


def test_example_explicitly_declares_pilot_defaults() -> None:
    path = Path(__file__).parents[2] / "config" / "app.example.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    defaults = ApplicationConfiguration().model_dump(mode="json")
    for section in ("cache", "research", "charts", "notifications"):
        assert raw[section] == defaults[section]


@pytest.mark.parametrize(
    ("enabled", "proposals", "ordinary"),
    [(False, True, True), (True, False, True), (True, True, False), (True, True, True)],
)
def test_research_switch_dependencies_are_effective_on_load_and_copy(
    enabled: bool, proposals: bool, ordinary: bool,
) -> None:
    config = ApplicationConfiguration.model_validate({
        "cache": {"enabled": True, "news_ttl_seconds": 2},
        "research": {
            "enabled": enabled,
            "proposal_enabled": proposals,
            "ordinary_rules_enabled": ordinary,
            "auto_fetch_company_data": True,
        },
        "charts": {"enhanced_enabled": True},
    })
    assert config.cache.enabled and config.cache.news_ttl_seconds == 2
    assert config.charts.enhanced_enabled
    assert config.research.proposal_enabled is (enabled and proposals)
    assert config.research.ordinary_rules_enabled is (enabled and proposals and ordinary)
    assert config.research.auto_fetch_company_data is enabled
    disabled = config.research.model_copy(update={"enabled": False})
    assert not disabled.proposal_enabled and not disabled.ordinary_rules_enabled


@pytest.mark.parametrize("section", ["cache", "research", "charts", "notifications"])
def test_unknown_settings_are_rejected_even_when_disabled(section: str) -> None:
    with pytest.raises(ValidationError):
        ApplicationConfiguration.model_validate({section: {"typo": True}})


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("cache", "max_entries_per_namespace"),
        ("cache", "company_ttl_seconds"),
        ("cache", "financial_ttl_seconds"),
        ("cache", "news_ttl_seconds"),
        ("research", "max_concurrent_jobs"),
    ],
)
@pytest.mark.parametrize("invalid", [0, -1, True, 1.5, "64"])
def test_positive_integer_limits_are_strict(section: str, field: str, invalid: object) -> None:
    with pytest.raises(ValidationError) as error:
        ApplicationConfiguration.model_validate({section: {field: invalid}})
    assert error.value.errors()[0]["loc"] == (section, field)


def test_local_alias_resolves_only_the_configured_recipient(tmp_path: Path) -> None:
    path = tmp_path / "app.yaml"
    path.write_text(
        """\
notifications:
  external_enabled: true
  destinations:
    desk:
      destination_id: group-1
      destination_revision: 2
      credential_ref: notifications/desk-credential
""",
        encoding="utf-8",
    )
    config = load_application_config(path)
    target = config.notifications.resolve_destination("desk")
    assert target is not None
    assert target.destination_id == "group-1"
    assert target.destination_revision == 2
    assert target.credential_ref == "notifications/desk-credential"
    assert "desk-credential" not in repr(config)
    assert config.notifications.resolve_destination("unknown") is None
    disabled = config.notifications.model_copy(update={"external_enabled": False})
    assert disabled.resolve_destination("desk") is None
    assert ApplicationConfiguration.model_validate(config.model_dump()) == config
    assert config.model_copy(deep=True) == config
    assert hash(config) == hash(load_application_config(path))
    with pytest.raises(TypeError):
        config.notifications.destinations["other"] = target


def test_recipient_address_in_alias_is_not_echoed_in_error_locations() -> None:
    address = "private-group@example.invalid"
    settings = {"destinations": {address: {}}}
    for schema, fields in [
        (ApplicationConfiguration, {"notifications": settings}),
        (NotificationConfiguration, settings),
    ]:
        with pytest.raises(ValidationError) as error:
            schema.model_validate(fields)
        assert address not in str(error.value)
        assert address not in error.value.json()


@pytest.mark.parametrize(
    "invalid",
    [
        {"credential_ref": "https://example.invalid/hook-secret"},
        {"credential_ref": "../hook-secret"},
        {"credential_ref": "ai/provider/hook-secret"},
        {"url": "https://example.invalid/hook-secret"},
        {"destination_id": "hook-secret@example.invalid"},
        {"destination_revision": False},
        {"destination_revision": 0},
    ],
)
def test_no_direct_destinations_or_credentials_in_validation_errors(
    invalid: dict[str, object],
) -> None:
    target = {
        "destination_id": "group-1",
        "destination_revision": 1,
        "credential_ref": "notifications/desk",
        **invalid,
    }
    settings = {"destinations": {"a": target}}
    for schema, fields in [
        (ApplicationConfiguration, {"notifications": settings}),
        (NotificationConfiguration, settings),
        (NotificationDestination, target),
    ]:
        with pytest.raises(ValidationError) as error:
            schema.model_validate(fields)
        assert "hook-secret" not in str(error.value)
        assert "hook-secret" not in error.value.json()


@pytest.mark.parametrize("endpoints", [["news"],["income","income"],["income"]])
def test_optional_endpoint_grants_require_known_unique_names_and_scope(endpoints):
    with pytest.raises(ValueError):
        ApplicationConfiguration.model_validate({"research": {
            "tushare_supplements": endpoints,
            "supplement_scope": "" if endpoints == ["income"] else "fixture-v1",
        }})
