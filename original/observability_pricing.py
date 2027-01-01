"""Conservative per-call token-cost estimate; intentionally disabled without per-span identity.

Rates are operator supplied and must be checked against the AWS Price List for
exact model, inference profile/region, tier, and billing mode. No API calls.
"""
from __future__ import annotations

import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_PRICE_LIMIT = Decimal('1000')  # dollars per 1M tokens; reject gross mistakes
_USD_QUANTUM = Decimal('0.00000001')


def _rate(raw: str | None) -> Decimal | None:
    if not raw or len(raw) > 32:
        return None
    try:
        value = Decimal(raw)
    except (InvalidOperation, ValueError):
        return None
    if not value.is_finite() or not Decimal('0') < value <= _PRICE_LIMIT:
        return None
    return value


def estimate_model_cost(usage: dict[str, object] | None, stored: object) -> str | None:
    """Only estimate when immutable span metadata matches an explicit pricing profile.

    Returns decimal USD *string* to avoid float rounding. No identity, no cost.
    """
    if not usage or usage.get('source') != 'bedrock_reported' or not isinstance(stored, dict):
        return None
    model = stored.get('model_id')
    region = stored.get('region')
    tier = stored.get('service_tier')
    if not all(isinstance(v, str) and v for v in (model, region, tier)):
        return None
    if tier != 'standard' or stored.get('cache_mode') != 'none':
        return None
    if os.getenv('ENTERPRISE_AI_OBS_PRICE_VERIFIED') != '1':
        return None
    if (model != os.getenv('ENTERPRISE_AI_OBS_PRICE_MODEL_ID') or
            region != os.getenv('ENTERPRISE_AI_OBS_PRICE_REGION') or
            tier != os.getenv('ENTERPRISE_AI_OBS_PRICE_TIER')):
        return None
    a, b = _rate(os.getenv('ENTERPRISE_AI_OBS_PRICE_INPUT_PER_MILLION')), _rate(os.getenv('ENTERPRISE_AI_OBS_PRICE_OUTPUT_PER_MILLION'))
    if a is None or b is None:
        return None
    input_tokens, output_tokens = usage.get('input_tokens'), usage.get('output_tokens')
    if any(type(n) is not int or n < 0 or n > 10_000_000 for n in (input_tokens, output_tokens)):
        return None
    total = (Decimal(input_tokens) * a + Decimal(output_tokens) * b) / Decimal(1_000_000)
    return str(total.quantize(_USD_QUANTUM, rounding=ROUND_HALF_UP))
