"""L-055 Phase 3D.2: minimal shared, deny-by-default read-only tool boundary.

This is a server-side service, not an HTTP/WebSocket endpoint. It does not
accept authority from a model, browser, or Sonic provider event. No customer
identity verification or account-changing executor is implemented here.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Mapping
from uuid import UUID

from .guarded_tool_gateway import DecisionCode, GuardedToolGateway, Modality, ToolDecision


class ExecutionCode(str, Enum):
    OK = "OK"
    INVALID_REQUEST = "INVALID_TOOL_REQUEST"
    SESSION_DENIED = "SESSION_ACCESS_DENIED"
    NOT_AUTHORIZED = "TOOL_NOT_AUTHORIZED"
    DUPLICATE_REQUEST = "DUPLICATE_TOOL_REQUEST"


# This is a public, deterministic diagnostic only. No customer, billing, or
# repository access; model-provided names cannot register handlers.
_READ_ONLY_TOOL = "describe_tool_capabilities"
_CAPABILITIES = (
    "public_tool_descriptions_only",
    "customer_actions_unavailable",
    "voice_actions_unavailable",
)


@dataclass(frozen=True)
class ExecutionRequest:
    modality: Modality
    conversation_id: UUID
    session_token: str
    request_id: UUID
    finalized_text: str
    tool_name: str
    arguments: Mapping[str, object]


@dataclass(frozen=True)
class ExecutionResult:
    code: ExecutionCode
    capabilities: tuple[str, ...] = ()


class GuardedToolExecution:
    """Shared service callable by a trusted server orchestrator only.

    Revalidates the conversation on every call through the *same* gateway used
    by Chat and Voice. Duplicate detection is per instance and deliberately
    NOT a durable financial idempotency guarantee. Only a pure read-only
    diagnostic is executable, making process restarts/eviction side-effect-free.
    """

    def __init__(self, gateway: GuardedToolGateway):
        if type(gateway) is not GuardedToolGateway:
            raise TypeError("GuardedToolGateway required")
        self._gateway = gateway
        self._seen: set[tuple[UUID, UUID]] = set()

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        if (type(request) is not ExecutionRequest
                or type(request.modality) is not Modality
                or type(request.conversation_id) is not UUID
                or type(request.request_id) is not UUID
                or not isinstance(request.session_token, str) or not request.session_token
                or not isinstance(request.finalized_text, str)
                or not isinstance(request.tool_name, str)
                or type(request.arguments) is not dict
                or request.arguments):
            return ExecutionResult(ExecutionCode.INVALID_REQUEST)

        # The gateway is authoritative for current session validity and tool
        # intent. It performs strict text validation and checks revocation.
        decision = self._gateway.evaluate(
            modality=request.modality,
            conversation_id=request.conversation_id,
            session_token=request.session_token,
            finalized_text=request.finalized_text,
        )
        if (type(decision) is not ToolDecision
                or type(decision.code) is not DecisionCode
                or decision.allowed):
            return ExecutionResult(ExecutionCode.NOT_AUTHORIZED)
        if decision.code is DecisionCode.INVALID_REQUEST:
            return ExecutionResult(ExecutionCode.INVALID_REQUEST)
        if decision.code is DecisionCode.SESSION_DENIED:
            return ExecutionResult(ExecutionCode.SESSION_DENIED)
        if decision.code is not DecisionCode.NO_TOOL_INTENT:
            return ExecutionResult(ExecutionCode.NOT_AUTHORIZED)
        if request.tool_name != _READ_ONLY_TOOL:
            return ExecutionResult(ExecutionCode.NOT_AUTHORIZED)

        # A bounded in-process replay cache is only suitable for this pure
        # diagnostic. A future mutating tool MUST use durable DB idempotency.
        key = (request.conversation_id, request.request_id)
        if key in self._seen:
            return ExecutionResult(ExecutionCode.DUPLICATE_REQUEST)
        if len(self._seen) >= 1024:
            self._seen.clear()
        self._seen.add(key)
        return ExecutionResult(ExecutionCode.OK, _CAPABILITIES)
