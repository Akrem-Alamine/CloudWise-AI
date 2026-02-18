import pytest

from agents.common.base_agent import BaseAgent
from agents.common.message import MessageType


class MockAgent(BaseAgent):
    name = "mock_agent"

    async def plan(self, input_data):
        return {"planned": True}

    async def execute(self, plan):
        return {"result": "success", "planned": plan["planned"]}

    async def validate(self, results):
        return results


class FailingAgent(BaseAgent):
    name = "failing_agent"

    async def plan(self, input_data):
        raise ValueError("Planning failed")

    async def execute(self, plan):
        return {}

    async def validate(self, results):
        return results


@pytest.mark.asyncio
async def test_agent_lifecycle_success():
    agent = MockAgent()
    result = await agent.run({"test": True})
    assert result.message_type == MessageType.RESULT
    assert result.sender == "mock_agent"
    assert result.content["result"] == "success"
    assert result.metadata["duration_ms"] >= 0


@pytest.mark.asyncio
async def test_agent_lifecycle_error():
    agent = FailingAgent()
    result = await agent.run({"test": True})
    assert result.message_type == MessageType.ERROR
    assert "Planning failed" in result.content["error"]
