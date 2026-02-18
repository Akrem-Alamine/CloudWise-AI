import time
import uuid
from abc import ABC, abstractmethod
from enum import StrEnum
from typing import Any

import structlog

from agents.common.message import AgentMessage, MessageType

logger = structlog.get_logger()


class AgentState(StrEnum):
    INIT = "init"
    PLAN = "plan"
    EXECUTE = "execute"
    VALIDATE = "validate"
    RESPOND = "respond"
    LOG = "log"
    TERMINATE = "terminate"
    ERROR = "error"


class BaseAgent(ABC):
    """Base agent with full lifecycle management."""

    name: str = "base_agent"
    description: str = ""

    def __init__(self):
        self.agent_id = str(uuid.uuid4())
        self.state = AgentState.INIT
        self._start_time: float | None = None
        self._tokens_used: int = 0

    @abstractmethod
    async def plan(self, input_data: dict[str, Any]) -> dict[str, Any]:
        """Create execution plan from input."""

    @abstractmethod
    async def execute(self, plan: dict[str, Any]) -> dict[str, Any]:
        """Execute the plan and produce results."""

    @abstractmethod
    async def validate(self, results: dict[str, Any]) -> dict[str, Any]:
        """Validate the results."""

    async def run(self, input_data: dict[str, Any]) -> AgentMessage:
        """Run the full agent lifecycle."""
        self._start_time = time.time()
        self.state = AgentState.INIT

        try:
            # PLAN
            self.state = AgentState.PLAN
            logger.info("agent.plan", agent=self.name, agent_id=self.agent_id)
            plan = await self.plan(input_data)

            # EXECUTE
            self.state = AgentState.EXECUTE
            logger.info("agent.execute", agent=self.name, agent_id=self.agent_id)
            results = await self.execute(plan)

            # VALIDATE
            self.state = AgentState.VALIDATE
            logger.info("agent.validate", agent=self.name, agent_id=self.agent_id)
            validated = await self.validate(results)

            # RESPOND
            self.state = AgentState.RESPOND
            duration_ms = int((time.time() - self._start_time) * 1000)

            message = AgentMessage(
                sender=self.name,
                message_type=MessageType.RESULT,
                content=validated,
                metadata={
                    "agent_id": self.agent_id,
                    "duration_ms": duration_ms,
                    "tokens_used": self._tokens_used,
                },
            )

            # LOG
            self.state = AgentState.LOG
            logger.info(
                "agent.complete",
                agent=self.name,
                duration_ms=duration_ms,
                tokens=self._tokens_used,
            )

            # TERMINATE
            self.state = AgentState.TERMINATE
            return message

        except Exception as e:
            self.state = AgentState.ERROR
            logger.error("agent.error", agent=self.name, error=str(e))
            duration_ms = int((time.time() - self._start_time) * 1000) if self._start_time else 0
            return AgentMessage(
                sender=self.name,
                message_type=MessageType.ERROR,
                content={"error": str(e)},
                metadata={"agent_id": self.agent_id, "duration_ms": duration_ms},
            )
