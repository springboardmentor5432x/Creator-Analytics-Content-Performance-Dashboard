import logging
from urllib.parse import unquote_plus


_SENSITIVE_QUERY_PARAMS = {
    "access_token",
    "client_secret",
    "code",
    "code_verifier",
    "id_token",
    "oauth_token",
    "oauth_verifier",
    "refresh_token",
    "state",
    "token",
}


def _redact_request_target(target: str) -> str:
    path, separator, query = target.partition("?")
    if not separator:
        return target
    if path.rstrip("/").lower().endswith("/callback"):
        return path

    redacted_query = []
    for parameter in query.split("&"):
        name, equals, value = parameter.partition("=")
        if equals and unquote_plus(name).lower() in _SENSITIVE_QUERY_PARAMS:
            value = "REDACTED"
        redacted_query.append(f"{name}{equals}{value}")
    return f"{path}?{'&'.join(redacted_query)}"


class AccessLogRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) > 2 and isinstance(args[2], str):
            request_target = args[2]
            redacted_target = _redact_request_target(request_target)
            if redacted_target != request_target:
                record.args = (*args[:2], redacted_target, *args[3:])
        return True


def configure_access_log_redaction() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, AccessLogRedactionFilter) for item in logger.filters):
        logger.addFilter(AccessLogRedactionFilter())
