import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class MessageType(StrEnum):
    REQUEST = "request"
    RESULT = "result"
    ERROR = "error"
    FEEDBACK = "feedback"
    DELEGATION = "delegation"


class AgentMessage(BaseModel):
    """A2A (Agent-to-Agent) message envelope."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    sender: str
    receiver: str | None = None
    message_type: MessageType
    content: dict[str, Any]
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    correlation_id: str | None = None
    parent_message_id: str | None = None
