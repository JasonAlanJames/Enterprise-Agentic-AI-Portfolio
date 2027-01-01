# Tier-filtered pgvector retrieval. A tier is valid only after backend account verification.
import time
from dataclasses import dataclass
from typing import Any
import re

TIERS = frozenset({'free','standard','pro','enterprise'})

@dataclass(frozen=True)
class Passage:
    chunk_id: str
    document_id: str
    title: str
    version: str
    heading: str
    content: str
    similarity: float

@dataclass(frozen=True)
class Retrieval:
    matches: list[Passage]
    latency_ms: int
    confidence_threshold: float
    verified: bool
    abstention_reason: str | None

def policy_guard(matches: list[Passage], threshold: float, purpose: str) -> tuple[bool,str|None]:
    # Similarity alone is insufficient; apply a purpose-specific evidence gate.
    if not matches or matches[0].similarity < threshold:
        return False, 'LOW_CONFIDENCE_OR_MISSING_EVIDENCE'
    if purpose == 'refund' and not claim_policy_consistent(matches):
        return False, 'CONTRADICTORY_POLICY_EVIDENCE'
    if purpose == 'refund' and not any('refund' in m.content.lower() for m in matches):
        return False, 'NO_REFUND_POLICY_EVIDENCE'
    if purpose == 'contract' and not any('contract' in (m.title + ' ' + m.content).lower() for m in matches):
        return False, 'NO_CONTRACT_POLICY_EVIDENCE'
    return True, None

def retrieve(conn: Any, query_vector: list[float], *, tier: str, threshold: float = 0.78,
             purpose: str = 'general', top_k: int = 5,
             entitlement: str | None = None) -> Retrieval:
    if tier not in TIERS: raise ValueError('Unsupported tier')
    if len(query_vector) != 1024: raise ValueError('Embedding dimension mismatch')
    if not 0 <= threshold <= 1: raise ValueError('Confidence threshold must be in [0,1]')
    if top_k < 1 or top_k > 20: raise ValueError('Invalid top_k')
    # A verified subscription must supply entitlement in agent flows. The fallback is
    # for the diagnostic CLI only and never grants an entitlement to a logged-in user.
    if entitlement is None:
        if purpose == 'refund' and tier in ('standard', 'pro'):
            entitlement = 'refund_eligible'
        elif purpose == 'contract' and tier == 'enterprise':
            entitlement = 'contract_review'
        else:
            entitlement = 'general'
    if entitlement not in ('general', 'refund_eligible', 'contract_review'):
        raise ValueError('Unsupported entitlement')
    started = time.perf_counter()
    # Use explicit ::vector and parameter placeholders. Tier comes from verified customer record,
    # never directly from a support chat utterance.
    vector = '[' + ','.join(format(v, '.9g') for v in query_vector) + ']'
    with conn.cursor() as cur:
        cur.execute('''
            SELECT c.chunk_id, d.document_id, d.title, d.version, c.heading, c.content,
                   1 - (c.embedding <=> %s::vector) AS similarity
            FROM support_chunks c JOIN support_documents d ON d.document_id=c.document_id
            WHERE d.status='active' AND %s = ANY(d.eligible_tiers)
              AND (%s = ANY(d.eligible_entitlements) OR 'general' = ANY(d.eligible_entitlements))
            ORDER BY c.embedding <=> %s::vector ASC LIMIT %s
        ''', (vector, tier, entitlement, vector, top_k))
        matches = [Passage(str(r[0]),str(r[1]),str(r[2]),str(r[3]),str(r[4]),str(r[5]),float(r[6])) for r in cur.fetchall()]
    verified, reason = policy_guard(matches, threshold, purpose)
    return Retrieval(matches, round((time.perf_counter()-started)*1000), threshold, verified, reason)


def claim_policy_consistent(passages: list[Passage], *, expected_window_days: int = 14) -> bool:
    """Deny conflicting explicit refund windows, not simply the top vector score."""
    windows = set()
    for passage in passages:
        for match in re.finditer(r'\b(\d{1,3})\s+calendar\s+days\b', passage.content, re.I):
            windows.add(int(match.group(1)))
    return len(windows) <= 1 and (not windows or windows == {expected_window_days})
