"""L-056: bounded Bedrock chat and voice context from *already authorized* history.

This module never queries the DB, accepts credentials, handles tools, or logs text.
The caller MUST use SqlChatStore.history(verified_session), which reauthorizes.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

MAX_TURNS = 12
MAX_HISTORY_CHARS = 4200
MAX_TURN_CHARS = 900


def messages_for_inference(
    history: Iterable[dict[str, str]],
    current: str,
    *,
    allowed: Callable[[str], bool] | None = None,
) -> list[dict[str, object]]:
    """Return recent history plus one current user turn; never duplicate it.

    Prior turns remain untrusted user/assistant data, never system/tool roles.
    No credentials or identifiers are accepted by this function.
    """
    if type(current) is not str or not current.strip() or len(current) > 3000:
        raise ValueError('Invalid current message')
    if allowed is not None and not allowed(current):
        raise ValueError('Disallowed current message')

    candidates: list[tuple[str, str, str]] = []
    for item in history:
        if type(item) is not dict:
            continue
        role, text = item.get('role'), item.get('text')
        mode = item.get('mode')
        if role not in ('user', 'assistant') or type(text) is not str:
            continue
        text = text.strip()
        if not text or len(text) > MAX_TURN_CHARS:
            continue
        if any(ord(c) < 32 and c not in '\n\t' for c in text):
            continue
        if allowed is not None and not allowed(text):
            continue
        candidates.append((role, text, 'voice' if mode == 'voice' else 'chat'))

    # Chat request_start and voice transcript persistence happen before inference;
    # remove the latest matching persisted current user turn exactly once.
    if candidates and candidates[-1][:2] == ('user', current.strip()):
        candidates.pop()

    selected: list[tuple[str, str, str]] = []
    size = 0
    for role, text, mode in reversed(candidates):
        if len(selected) >= MAX_TURNS or size + len(text) > MAX_HISTORY_CHARS:
            break
        selected.append((role, text, mode))
        size += len(text)
    selected.reverse()
    # Bedrock Converse requires alternating user/assistant roles. Merge adjacent
    # same-role messages (e.g. two user utterances or rejected assistant turns).
    compact: list[tuple[str, str]] = []
    for role, text, mode in selected:
        # Modality is authenticated DB metadata, not something inferred from text.
        # The model receives a server-authored label only for stored Voice turns.
        if mode == 'voice':
            kind = 'user transcript' if role == 'user' else 'assistant spoken reply'
            text = f'[Verified Voice {kind}]\n{text}'

        if compact and compact[-1][0] == role:
            old_role, old_text = compact[-1]
            compact[-1] = (old_role, (old_text + '\n' + text)[-MAX_HISTORY_CHARS:])
        else:
            compact.append((role, text))
    # A Bedrock Converse history cannot begin with an orphan assistant turn.
    while compact and compact[0][0] == 'assistant':
        compact.pop(0)
    if compact and compact[-1][0] == 'user':
        # Consecutive user messages can be represented as a single final turn.
        old_role, old_text = compact[-1]
        compact[-1] = (old_role, old_text + '\n' + current.strip())
    else:
        compact.append(('user', current.strip()))
    return [{'role': role, 'content': [{'text': text}]} for role, text in compact]
