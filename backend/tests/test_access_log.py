import logging

from app.access_log import AccessLogRedactionFilter


def _access_record(request_target: str) -> logging.LogRecord:
    return logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg='%s - "%s %s HTTP/%s" %d',
        args=("127.0.0.1:12345", "GET", request_target, "1.1", 200),
        exc_info=None,
    )


def test_access_log_redacts_oauth_callback_query():
    record = _access_record(
        "/api/integrations/youtube/callback?state=secret-state&code=secret-code"
    )

    AccessLogRedactionFilter().filter(record)

    assert record.getMessage().endswith("GET /api/integrations/youtube/callback HTTP/1.1\" 200")
    assert "secret-state" not in record.getMessage()
    assert "secret-code" not in record.getMessage()


def test_access_log_redacts_sensitive_query_values_and_keeps_safe_values():
    record = _access_record(
        "/api/items?days=7&access_token=secret-token"
    )

    AccessLogRedactionFilter().filter(record)

    message = record.getMessage()
    assert "days=7" in message
    assert "access_token=REDACTED" in message
    assert "secret-token" not in message
