import pytest

from agents.common.message import AgentMessage, MessageType


def test_message_creation():
    msg = AgentMessage(
        sender="planner",
        receiver="security_analyst",
        message_type=MessageType.REQUEST,
        content={"code": "print('hello')"},
    )
    assert msg.sender == "planner"
    assert msg.receiver == "security_analyst"
    assert msg.message_type == MessageType.REQUEST
    assert msg.id is not None
    assert msg.timestamp is not None


def test_message_types():
    assert MessageType.REQUEST == "request"
    assert MessageType.RESULT == "result"
    assert MessageType.ERROR == "error"
    assert MessageType.FEEDBACK == "feedback"
    assert MessageType.DELEGATION == "delegation"


def test_message_serialization():
    msg = AgentMessage(
        sender="test",
        message_type=MessageType.RESULT,
        content={"score": 85},
        metadata={"tokens": 100},
    )
    data = msg.model_dump()
    assert data["sender"] == "test"
    assert data["content"]["score"] == 85

    # Reconstruct
    msg2 = AgentMessage(**data)
    assert msg2.id == msg.id
