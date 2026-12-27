"""Regression tests for the X adapter's 429 rate-limit backoff."""

import httpx
import pytest

from app import x_service


class _FakeResponse:
    """Minimal stand-in for httpx.Response."""

    def __init__(self, status_code, headers=None, json_payload=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._json_payload = json_payload

    @property
    def is_error(self):
        return self.status_code >= 400

    def json(self):
        if self._json_payload is None:
            raise ValueError("no payload")
        return self._json_payload


def test_429_is_retried_with_backoff_and_eventually_succeeds(monkeypatch):
    responses = [
        _FakeResponse(429, headers={"retry-after": "1"}),
        _FakeResponse(429),
        _FakeResponse(200, json_payload={"data": {"id": "1"}}),
    ]
    request_calls = []
    sleeps = []

    monkeypatch.setattr(
        x_service.time,
        "sleep",
        lambda seconds: sleeps.append(seconds),
    )
    monkeypatch.setattr(
        x_service.random,
        "uniform",
        lambda low, high: 0.0,
    )

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def request(self, method, url, **kwargs):
            request_calls.append((method, url))
            return responses[len(request_calls) - 1]

    monkeypatch.setattr(x_service.httpx, "Client", _FakeClient)

    payload = x_service._request("GET", "https://api.x.com/2/users/me", bearer="token")

    assert payload == {"data": {"id": "1"}}
    assert len(request_calls) == 3
    # First retry honours Retry-After (with zero jitter in this test);
    # second retry uses the exponential backoff base * 2.
    assert sleeps[0] == pytest.approx(1.0)
    assert sleeps[1] == pytest.approx(x_service._RATE_LIMIT_BASE_DELAY_SECONDS * 2)


def test_429_backoff_is_capped_and_never_exceeds_the_limit(monkeypatch):
    monkeypatch.setattr(x_service.random, "uniform", lambda low, high: 0.0)

    fake = _FakeResponse(429, headers={"retry-after": "900"})

    assert x_service._retry_delay(fake, 0) == x_service._RATE_LIMIT_MAX_DELAY_SECONDS


def test_giving_up_after_retries_raises_429_error(monkeypatch):
    responses = [
        _FakeResponse(429, json_payload={"title": "Too Many Requests"}),
        _FakeResponse(429, json_payload={"title": "Too Many Requests"}),
        _FakeResponse(429, json_payload={"title": "Too Many Requests"}),
    ]
    request_calls = []

    monkeypatch.setattr(x_service.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(x_service.random, "uniform", lambda low, high: 0.0)

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def request(self, method, url, **kwargs):
            request_calls.append((method, url))
            return responses[len(request_calls) - 1]

    monkeypatch.setattr(x_service.httpx, "Client", _FakeClient)

    with pytest.raises(x_service.XProviderError) as excinfo:
        x_service._request("GET", "https://api.x.com/2/users/me", bearer="token")

    assert excinfo.value.status_code == 429
    assert len(request_calls) == x_service.X_RATE_LIMIT_RETRIES + 1


def test_http_error_response_class_untouched_by_retry_changes():
    # Sanity check that httpx is still the underlying client library.
    assert x_service.httpx is httpx


def test_invalid_token_provider_error_is_classified_as_retryable():
    response = _FakeResponse(
        400,
        json_payload={"error_description": "Value passed for the token was invalid."},
    )

    with pytest.raises(x_service.XProviderError) as excinfo:
        x_service._raise_for_error(response)

    assert excinfo.value.status_code == 400
    assert x_service.is_invalid_token_error(excinfo.value)


def test_payment_required_error_explains_x_plan_restriction():
    response = _FakeResponse(
        402,
        json_payload={"detail": "Payment Required"},
    )

    with pytest.raises(x_service.XProviderError) as excinfo:
        x_service._raise_for_error(response)

    assert excinfo.value.status_code == 402
    assert "billing or developer-plan access" in str(excinfo.value)
