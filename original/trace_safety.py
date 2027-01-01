"""L-060A: fail-closed, content-free trace serialization policy.

Pure functions; no database, network, environment, or logging access.
Do not broaden the metadata allowlist without new security tests.
"""
from __future__ import annotations

import re
from uuid import UUID

MAX_ELAPSED_MS = 86_400_000
MAX_TOKENS = 10_000_000
_MODEL_RE = re.compile(r"[A-Za-z0-9._:/-]{1,160}\Z", re.ASCII)
_REGION_RE = re.compile(r"[a-z]{2}(?:-gov)?-[a-z]+-[0-9]{1,2}\Z", re.ASCII)
_STEP_RE = re.compile(r"[a-z][a-z0-9_.-]{0,63}\Z", re.ASCII)
_STATUS = frozenset({"started", "completed", "failed", "cancelled", "interrupted", "denied", "blocked"})
_USAGE = frozenset({"source", "input_tokens", "output_tokens", "total_tokens"})
_BILLING = frozenset({"model_id", "region", "service_tier", "cache_mode"})
# The agent emits fixed, developer-controlled reasons/codes; unknown strings
# must NOT be reflected into the database or an API response.
_SAFE_DIAGNOSTICS = frozenset({"code", "reason"})
_DIAGNOSTIC_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{0,47}\Z", re.ASCII)


class UnsafeTrace(ValueError):
    """Do not include rejected values in exception messages or logs."""
    def __init__(self) -> None:
        super().__init__("Trace metadata rejected")


def trace_uuid(value: object) -> UUID:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str) or len(value) != 36:
        raise UnsafeTrace()
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError):
        raise UnsafeTrace() from None
    if str(parsed) != value.lower():
        raise UnsafeTrace()
    return parsed


def trace_step(value: object) -> str:
    if not isinstance(value, str) or not _STEP_RE.fullmatch(value):
        raise UnsafeTrace()
    return value


def trace_status(value: object) -> str:
    if not isinstance(value, str) or value not in _STATUS:
        raise UnsafeTrace()
    return value


def trace_elapsed_ms(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_ELAPSED_MS:
        raise UnsafeTrace()
    return value


def _counter(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_TOKENS:
        raise UnsafeTrace()
    return value


def chat_model_details(value: object) -> dict[str, str | int]:
    """Allow only independently validated, provider-derived usage and identity.

    Extra fields are rejected, not silently preserved. `source` is an exact
    enum; no raw exception, request, provider event, or user text is accepted.
    """
    if not isinstance(value, dict) or not set(value).issubset(_USAGE | _BILLING):
        raise UnsafeTrace()
    if set(value) & _USAGE:
        if not {"source", "input_tokens", "output_tokens"}.issubset(value):
            raise UnsafeTrace()
        if value["source"] != "bedrock_reported":
            raise UnsafeTrace()
        inbound = _counter(value["input_tokens"])
        outbound = _counter(value["output_tokens"])
        if "total_tokens" in value and _counter(value["total_tokens"]) < inbound + outbound:
            raise UnsafeTrace()
    if set(value) & _BILLING:
        if not _BILLING.issubset(value):
            raise UnsafeTrace()
        mid, reg = value["model_id"], value["region"]
        if not isinstance(mid, str) or not _MODEL_RE.fullmatch(mid):
            raise UnsafeTrace()
        if not isinstance(reg, str) or not _REGION_RE.fullmatch(reg):
            raise UnsafeTrace()
        if value["service_tier"] != "standard" or value["cache_mode"] != "none":
            raise UnsafeTrace()
    return dict(value)


def agent_diagnostic_details(value: object, *, codes: frozenset[str], reasons: frozenset[str]) -> dict[str, str]:
    """For agent writes only: caller MUST supply literal reviewed enums.

    Rejecting unknown diagnostics avoids storing arbitrary customer content.
    No default list is provided because agent source enums are not yet audited.
    """
    if not isinstance(value, dict) or not set(value).issubset(_SAFE_DIAGNOSTICS):
        raise UnsafeTrace()
    if not isinstance(codes, frozenset) or not isinstance(reasons, frozenset):
        raise UnsafeTrace()
    result: dict[str, str] = {}
    for key, choices in (("code", codes), ("reason", reasons)):
        if key in value:
            field = value[key]
            if (not isinstance(field, str) or not _DIAGNOSTIC_CODE_RE.fullmatch(field)
                    or field not in choices):
                raise UnsafeTrace()
            result[key] = field
    return result
