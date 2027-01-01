"""L-055: shared, deny-by-default Chat/Voice tool-intent authorization boundary.

This module never executes a tool. In particular, a chat-session bearer secret does
not establish customer identity for Day2B's demo refund executor. Both modalities
must use the same gate before any future guarded executor is connected.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Callable
from uuid import UUID
import re


class Modality(str, Enum):
    CHAT = "chat"
    VOICE = "voice"


class DecisionCode(str, Enum):
    NO_TOOL_INTENT = "NO_TOOL_INTENT"
    NOT_AUTHORIZED = "TOOL_NOT_AUTHORIZED"
    INVALID_REQUEST = "INVALID_TOOL_REQUEST"
    SESSION_DENIED = "SESSION_ACCESS_DENIED"


@dataclass(frozen=True)
class ToolDecision:
    code: DecisionCode
    tool_name: str | None = None
    # No arbitrary model text, tool arguments or customer identifiers here.
    allowed: bool = False


# The classifier does not authorize any action and is intentionally conservative.
# A future tool dispatcher must perform independent server-side verification.
_REFUND = re.compile(
    r"\b(?:please\s+refund\b|refund\s+(?:my|the)\b|"
    r"(?:issue|process|simulate|request)\s+(?:a\s+|my\s+)?"
    r"(?:mock\s+|simulated\s+)?refund\b|"
    r"i\s+(?:want|would\s+like)\s+(?:a\s+)?refund\b)", re.I,
)
_NEGATED = re.compile(
    r"\b(?:do\s+not|don't|never|without)\s+"
    r"(?:(?:issue|process|create)\s+(?:a\s+)?)?refund\b", re.I,
)


def classify_tool_intent(text: str) -> str | None:
    if not isinstance(text, str) or not 1 <= len(text) <= 3000:
        return None
    if _NEGATED.search(text):
        return None
    return "demo_refund" if _REFUND.search(text) else None


class GuardedToolGateway:
    """Accepts server-origin requests only; browser/provider events are not authority.

    `verify_session` must validate the *current* session against the existing
    SqlChatStore. It is called on each evaluation, not just WebSocket handshake.
    The demo refund tool stays denied for both modalities until customer identity
    is independently bound to an authorized caller through a reviewed service.
    """

    def __init__(self, verify_session: Callable[[UUID, str], None]):
        self._verify_session = verify_session

    def evaluate(self, *, modality: Modality, conversation_id: UUID,
                 session_token: str, finalized_text: str) -> ToolDecision:
        if (type(modality) is not Modality or type(conversation_id) is not UUID
                or not isinstance(session_token, str) or not session_token
                or not isinstance(finalized_text, str)
                or not 1 <= len(finalized_text) <= 3000
                or any(ord(c) < 32 and c not in "\t\n" for c in finalized_text)):
            return ToolDecision(DecisionCode.INVALID_REQUEST)
        try:
            self._verify_session(conversation_id, session_token)
        except Exception:
            # Never log or return credentials, database errors, or customer identity.
            return ToolDecision(DecisionCode.SESSION_DENIED)
        intent = classify_tool_intent(finalized_text)
        if not intent:
            return ToolDecision(DecisionCode.NO_TOOL_INTENT)
        return ToolDecision(DecisionCode.NOT_AUTHORIZED, tool_name=intent)
