"""The preview is the only outbound content, and each approved generation gets one attempt."""

import asyncio
import json
from contextlib import contextmanager
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest

from trade_plan_monitor.ai.composition import compose_configured_ai_providers
from trade_plan_monitor.ai.models import AIProviderProfile, SecretReference
from trade_plan_monitor.ai.provider import (
    AIProviderError,
    AIProviderErrorCode,
    AIProviderOperation,
    GenerationProvider,
    PlanExtractionRequest,
)
from trade_plan_monitor.ai.secrets import InMemorySecretStore, SecretWrite
from trade_plan_monitor.config import AIConfiguration, ResearchConfiguration
from trade_plan_monitor.research import cn_prompt
from trade_plan_monitor.research.model_binding import (
    capabilities,
    freeze_request,
    generate,
    is_available,
    model_binding_hash,
    preview_hash,
)
from trade_plan_monitor.state.research_repository import canonical_json

SECRET = "local-credential-do-not-send-in-body"
OPERATIONS = ("RESEARCH_REPORT", "PLAN_PROPOSAL", "EXTRACT_PLAN")
PROMPT = "请只返回 JSON。"
EVIDENCE = '{"evidence_id":"close","quote":"12.50"}'


@pytest.fixture(autouse=True)
def check_public_logs(caplog):
    caplog.set_level("DEBUG")
    yield
    for marker in (PROMPT, EVIDENCE, SECRET, "sensitive", "private text"):
        assert marker not in caplog.text


class AuditedStore(InMemorySecretStore):
    reads = 0

    def _materialize(self, reference):
        self.reads += 1
        return super()._materialize(reference)


def completion(content='{"decision":"HOLD"}', finish="stop", **extra):
    return httpx.Response(
        200,
        json={
            "model": "fixture",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content, **extra},
                    "finish_reason": finish,
                }
            ],
            "usage": {"prompt_tokens": 6, "completion_tokens": 4, "total_tokens": 10},
        },
    )


@contextmanager
def configured(*, handler=None, **values):
    requests = []
    store = AuditedStore()

    def capture(request):
        requests.append(request)
        return completion() if handler is None else handler()

    client = httpx.AsyncClient(transport=httpx.MockTransport(capture))
    try:
        settings = AIConfiguration(api_key=SECRET, **values)
        bindings = compose_configured_ai_providers(
            settings=settings, client=client, secret_store=store
        )
        store.replace(bindings[0].config.secret_ref, SecretWrite(value=SECRET))
        yield bindings, store, requests
    finally:
        asyncio.run(client.aclose())


@pytest.mark.parametrize("operation", OPERATIONS[:2])
@pytest.mark.parametrize("profile", list(AIProviderProfile))
def test_exact_preview_identity_and_credentials_resolved_only_at_dispatch(profile, operation):
    with configured(profile=profile) as (bindings, store, requests):
        binding = bindings[0]
        assert isinstance(binding.provider, GenerationProvider)
        frozen = freeze_request(binding, PROMPT, EVIDENCE, operation)
        identity = model_binding_hash(binding, operation)
        digest = preview_hash(identity, frozen)
        assert digest != preview_hash(identity, frozen, ("news",))
        assert digest != preview_hash(identity + "1", frozen)
        assert digest != preview_hash(identity, {**frozen, "model": "other"})
        assert len(identity) == len(digest) == 64
        assert frozen["messages"] == [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": EVIDENCE},
        ]
        if profile is AIProviderProfile.DEEPSEEK:
            assert frozen["response_format"] == {"type": "json_object"}
            assert frozen["thinking"] == {"type": "disabled"}
            assert frozen["max_tokens"] == binding.config.max_output_tokens
            assert "max_completion_tokens" not in frozen
        else:
            assert frozen["max_completion_tokens"] == binding.config.max_output_tokens
            assert not {"response_format", "thinking", "max_tokens"}.intersection(frozen)
        assert is_available(binding)
        assert requests == [] and store.reads == 0
        store.replace(binding.config.secret_ref, SecretWrite(value="rotated"))
        request_id = uuid4()
        restored = json.loads(canonical_json(frozen))
        result = asyncio.run(generate(binding, request_id, restored, operation))
        assert result.request_id == request_id
        assert result.attempts == store.reads == len(requests) == 1
        assert result.usage.total_tokens == 10
        assert result.content == '{"decision":"HOLD"}'
        assert requests[0].headers["Authorization"] == "Bearer rotated"
        assert requests[0].content == canonical_json(frozen).encode()
        assert SECRET.encode() not in requests[0].content
        assert b"rotated" not in requests[0].content


@pytest.mark.parametrize("operation", OPERATIONS)
def test_binding_depends_on_settings_at_fixed_provider_id_without_exposing_secrets(operation):
    with configured() as (bindings, store, requests):
        binding = bindings[0]
        config = binding.config
        base = model_binding_hash(binding, operation)
        changed = [
            {"model": "different"},
            {"base_url": "https://example.invalid/another"},
            {"temperature": 0.1},
            {"max_input_chars": 2000},
            {"max_output_tokens": 1024},
            {"timeout_seconds": 60},
            {"prompt_version": "plan-extract-v14"},
        ]
        for update in changed:
            current = replace(binding, config=config.model_copy(update=update))
            assert current.config.provider_id == config.provider_id
            assert model_binding_hash(current, operation) != base
        with_clause = replace(binding, accept_ai_clause_treatments=True)
        assert model_binding_hash(with_clause, operation) != base
        other_ref = {"secret_ref": SecretReference(key="ai/provider/other")}
        new_ref = replace(binding, config=config.model_copy(update=other_ref))
        assert model_binding_hash(new_ref, operation) == base
        assert store.reads == 0 and requests == []


def test_report_binding_tracks_current_prompt_and_schema(monkeypatch):
    with configured() as (bindings, _, _):
        binding = bindings[0]
        initial = model_binding_hash(binding)
        for field in ("REPORT_PROMPT_VERSION", "REPORT_SCHEMA_VERSION", "_SYSTEM"):
            with monkeypatch.context() as patch:
                patch.setattr(cn_prompt, field, "new-version")
                assert model_binding_hash(binding) != initial


def test_capabilities_for_primary_and_alternative_with_import_gated_by_service():
    with configured(
        additional_models=[{"display_name": "Other", "model": "other"}],
        prompt_version="plan-extract-v14",
        accept_ai_clause_treatments=True,
    ) as (bindings, store, requests):
        flags = ResearchConfiguration(enabled=True, proposal_enabled=True)
        rows = capabilities(bindings, flags)
        assert len(rows) == 6
        assert len({row["modelBindingHash"] for row in rows}) == 6
        assert [row["operation"] for row in rows] == [*OPERATIONS, *OPERATIONS]
        assert all(row["available"] and not row["reasonCodes"] for row in rows)
        assert [row["canImport"] for row in rows] == [False, False, True] * 2
        assert all(row["maxInputChars"] == 100_000 for row in rows)
        assert SECRET not in str(rows) and "ai/provider/" not in str(rows)
        disabled = capabilities(bindings, ResearchConfiguration(enabled=False))
        assert all(
            not row["canImport"] and "RESEARCH_DISABLED" in row["reasonCodes"] for row in disabled
        )
        assert disabled[2]["available"] and not disabled[0]["available"]
        assert not requests and not store.reads


def test_missing_secret_and_v12_cannot_import_or_dispatch():
    with configured() as (bindings, store, requests):
        config = bindings[0].config
        missing = config.model_copy(update={"secret_ref": SecretReference(key="ai/provider/gone")})
        unavailable = replace(bindings[0], config=missing)
        rows = capabilities([unavailable], ResearchConfiguration(enabled=True))
        assert not any(row["available"] or row["canImport"] for row in rows)
        assert set(rows[2]["reasonCodes"]) == {
            "MODEL_UNAVAILABLE",
            "EXTRACTION_V14_REQUIRED",
            "CLAUSE_TREATMENTS_DISABLED",
            "PROPOSAL_DISABLED",
        }
        assert store.reads == 0
        body = freeze_request(bindings[0], PROMPT, EVIDENCE)
        with pytest.raises(AIProviderError) as error:
            asyncio.run(generate(unavailable, uuid4(), body))
        assert error.value.code is AIProviderErrorCode.CONFIGURATION
        assert error.value.attempts == len(requests) == 0


@pytest.mark.parametrize("operation", OPERATIONS[:2])
@pytest.mark.parametrize(
    ("handler", "code"),
    [
        (lambda: completion(finish="length"), "INVALID_RESPONSE"),
        (lambda: completion(finish="content_filter"), "INVALID_RESPONSE"),
        (lambda: completion(content=""), "INVALID_RESPONSE"),
        (lambda: completion(content="  "), "INVALID_RESPONSE"),
        (lambda: completion(content='{"truncated":'), "INVALID_RESPONSE"),
        (lambda: completion(content='{"x":0,"x":1}'), "INVALID_RESPONSE"),
        (lambda: completion(content='{"x":NaN}'), "INVALID_RESPONSE"),
        (lambda: completion(content="[]"), "INVALID_RESPONSE"),
        (lambda: completion(refusal="private text"), "INVALID_RESPONSE"),
        (lambda: completion(tool_calls=[{"name": "x"}]), "INVALID_RESPONSE"),
        (lambda: httpx.Response(429), "RATE_LIMITED"),
        (lambda: httpx.Response(503), "TRANSIENT"),
        (lambda: httpx.Response(401), "AUTHENTICATION"),
        (lambda: httpx.Response(400, text="private text"), "REJECTED"),
        (lambda: httpx.Response(302, headers={"location": "/redirect"}), "UNSAFE_REDIRECT"),
        (lambda: httpx.Response(200, content=b"x" * 1048577), "RESPONSE_TOO_LARGE"),
    ],
)
def test_empty_truncated_invalid_and_retryable_failures_have_one_attempt(operation, handler, code):
    with configured(handler=handler, max_retries=2) as (bindings, _, requests):
        binding = bindings[0]
        body = freeze_request(binding, PROMPT, EVIDENCE, operation)
        with pytest.raises(AIProviderError) as error:
            asyncio.run(generate(binding, uuid4(), body, operation))
        assert error.value.code == code
        assert error.value.operation == AIProviderOperation[operation]
        assert error.value.attempts == len(requests) == 1
        assert all(value not in str(error.value) for value in (SECRET, EVIDENCE, "private text"))


def test_ambiguous_read_timeout_never_retries():
    def timeout():
        raise httpx.ReadTimeout("sensitive")

    with configured(handler=timeout, max_retries=2) as (bindings, _, requests):
        binding = bindings[0]
        body = freeze_request(binding, PROMPT, EVIDENCE)
        with pytest.raises(AIProviderError) as error:
            asyncio.run(generate(binding, uuid4(), body))
        assert error.value.code is AIProviderErrorCode.TIMEOUT
        assert error.value.attempts == len(requests) == 1
        assert "sensitive" not in str(error.value)


def test_no_dispatch_for_invalid_or_changed_body():
    with configured(max_input_chars=len(PROMPT + EVIDENCE)) as (bindings, store, requests):
        binding = bindings[0]
        body = freeze_request(binding, PROMPT, EVIDENCE)
        with pytest.raises(ValueError, match="max_input_chars"):
            freeze_request(binding, PROMPT, EVIDENCE + "x")
        with pytest.raises(ValueError):
            freeze_request(binding, PROMPT, "  ")
        with pytest.raises(ValueError):
            freeze_request(binding, PROMPT, EVIDENCE, "EXTRACT_PLAN")
        for patch in [
            {"model": "another"},
            {"stream": True},
            {"tools": []},
            {"temperature": 0.1},
            {"messages": list(reversed(body["messages"]))},
        ]:
            with pytest.raises(AIProviderError) as error:
                asyncio.run(generate(binding, uuid4(), {**body, **patch}))
            assert error.value.code is AIProviderErrorCode.CONFIGURATION
            assert error.value.attempts == 0
        assert requests == [] and store.reads == 0


@pytest.mark.parametrize("profile", list(AIProviderProfile))
def test_connections_and_extraction_keep_original_single_user_message(profile):
    with configured(profile=profile) as (bindings, _, requests):
        binding = bindings[0]
        asyncio.run(binding.provider.test_connection(binding.config))
        asyncio.run(
            binding.provider.extract_plan(
                PlanExtractionRequest(request_id=uuid4(), config=binding.config, prompt=PROMPT)
            )
        )
        check, extract = [json.loads(item.content) for item in requests]
        assert check["messages"] == [{"role": "user", "content": "Reply with OK."}]
        assert extract["messages"] == [{"role": "user", "content": PROMPT}]
        assert "response_format" not in check
        deepseek = profile is AIProviderProfile.DEEPSEEK
        assert ("response_format" in extract) is deepseek
        limit = "max_tokens" if deepseek else "max_completion_tokens"
        assert check[limit] == 1 and extract[limit] == binding.config.max_output_tokens
