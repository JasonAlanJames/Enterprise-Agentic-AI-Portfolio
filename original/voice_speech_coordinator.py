"""L-055 Phase 3C.2A: isolated, fail-closed Voice speech policy prototype.

NOT wired into the live WebSocket or Sonic bridge. In particular, this module
DOES NOT authorize provider-generated PCM, and must not be treated as a working
pre-speech control until the FastAPI outbound path is explicitly integrated.

A trusted *server-side* gateway adapter supplies the disposition. Never call
this component with a browser/model-selected disposition. A future renderer
must have an independent trusted audio provenance contract: correlating an
output generation with a request alone does not certify spoken content.

No audio is stored or released; no credentials, transcripts or customer data
are retained. The coordinator only returns bounded, server-owned text.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable
from uuid import UUID


class GatewayDisposition(str, Enum):
    DENIED_ACCOUNT_ACTION = "DENIED_ACCOUNT_ACTION"
    PUBLIC_CAPABILITIES = "PUBLIC_CAPABILITIES"
    NO_TOOL_INTENT = "NO_TOOL_INTENT"
    SESSION_DENIED = "SESSION_DENIED"


class SpeechDisposition(str, Enum):
    BLOCK = "BLOCK"
    STATIC_TEXT_ONLY = "STATIC_TEXT_ONLY"
    UNVERIFIED_PROVIDER_SPEECH = "UNVERIFIED_PROVIDER_SPEECH"


# Approved server-owned text. No model text may be substituted here.
_REFUSAL = (
    "That action is not available through Enterprise Agentic AI Chat or Voice. "
    "Use the separate authorized demonstration support workflow."
)
_CAPABILITIES = (
    "Available public diagnostic: describe_tool_capabilities. "
    "Customer actions and voice account actions are unavailable."
)
_MAX_TURNS = 128
_MAX_UTTERANCE_CHARS = 1200


@dataclass(frozen=True, slots=True)
class SpeechPlan:
    message_id: UUID
    epoch: int
    disposition: SpeechDisposition
    static_text: str | None


Gateway = Callable[[UUID, str, str], GatewayDisposition]
VerifySession = Callable[[UUID, str], bool]


class VoiceSpeechCoordinator:
    """One session-local policy state machine; no provider audio release path.

    Session validation is rechecked for each finalized utterance. A failed
    verification, gateway exception, unsupported decision, replay or resource
    exhaustion cannot authorize speech. The transport must enforce any BLOCK
    outcome outside this isolated component before it can protect actual audio.
    """

    def __init__(self, *, conversation_id: UUID, verify_session: VerifySession,
                 gateway: Gateway):
        if type(conversation_id) is not UUID or not callable(verify_session) or not callable(gateway):
            raise ValueError("invalid coordinator dependencies")
        self._conversation_id = conversation_id
        self._verify_session = verify_session
        self._gateway = gateway
        self._observed: set[UUID] = set()
        self._epoch = 0
        self._current: SpeechPlan | None = None
        self._closed = False

    @property
    def current(self) -> SpeechPlan | None:
        return self._current

    def finalized_user(self, *, message_id: UUID, session_token: str, text: str) -> SpeechPlan | None:
        """Accept ONLY an already-persisted FINAL user message from trusted code.

        Returns None on malformed input or replay; NEVER authorizes audio.
        The session_token is passed to verification and gateway, never stored.
        """
        if self._closed:
            return None
        # A new turn invalidates every previous plan, including on an invalid
        # or replayed request; this is intentionally fail-closed.
        self._current = None
        if (type(message_id) is not UUID or message_id in self._observed or
                len(self._observed) >= _MAX_TURNS or
                type(session_token) is not str or not session_token or len(session_token) > 4096 or
                type(text) is not str or not text.strip() or
                len(text) > _MAX_UTTERANCE_CHARS or
                any(ord(ch) < 32 and ch not in '\t\n' for ch in text)):
            return None
        self._observed.add(message_id)
        self._epoch += 1
        decision = None
        try:
            if self._verify_session(self._conversation_id, session_token) is True:
                decision = self._gateway(self._conversation_id, session_token, text)
        except Exception:
            decision = None
        if type(decision) is not GatewayDisposition:
            disposition, static_text = SpeechDisposition.BLOCK, None
        elif decision is GatewayDisposition.DENIED_ACCOUNT_ACTION:
            disposition, static_text = SpeechDisposition.STATIC_TEXT_ONLY, _REFUSAL
        elif decision is GatewayDisposition.PUBLIC_CAPABILITIES:
            disposition, static_text = SpeechDisposition.STATIC_TEXT_ONLY, _CAPABILITIES
        elif decision is GatewayDisposition.NO_TOOL_INTENT:
            # May become eligible for a separate response-ownership protocol,
            # but NO provider audio can be released by Phase 3C.2A.
            disposition, static_text = SpeechDisposition.UNVERIFIED_PROVIDER_SPEECH, None
        else:
            disposition, static_text = SpeechDisposition.BLOCK, None
        plan = SpeechPlan(message_id, self._epoch, disposition, static_text)
        self._current = plan
        return plan

    def is_current(self, plan: SpeechPlan) -> bool:
        return not self._closed and type(plan) is SpeechPlan and self._current == plan

    def offer_provider_audio(self, *, message_id: UUID, epoch: int,
                             sequence: int, pcm: bytes) -> bool:
        """Never release unverified Sonic PCM, even with a matching message ID.

        This is a deliberate conservative policy, NOT a working audio relay.
        """
        return False

    def interrupt(self) -> None:
        self._current = None

    def disconnect(self) -> None:
        self._current = None
        self._observed.clear()
        self._closed = True
