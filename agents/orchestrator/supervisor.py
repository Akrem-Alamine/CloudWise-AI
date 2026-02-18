import structlog

from agents.common.message import AgentMessage, MessageType

logger = structlog.get_logger()


class Supervisor:
    """Supervises agent execution and handles failures."""

    def __init__(self):
        self.max_retries = 2
        self._execution_log: list[dict] = []

    async def supervise_agent(
        self,
        agent,
        input_data: dict,
        retry_count: int = 0,
    ) -> AgentMessage:
        """Run an agent with supervision and retry logic."""
        try:
            result = await agent.run(input_data)

            if result.message_type == MessageType.ERROR and retry_count < self.max_retries:
                logger.warning(
                    "supervisor.retry",
                    agent=agent.name,
                    retry=retry_count + 1,
                )
                return await self.supervise_agent(agent, input_data, retry_count + 1)

            self._execution_log.append({
                "agent": agent.name,
                "status": result.message_type,
                "retries": retry_count,
            })
            return result

        except Exception as e:
            logger.error("supervisor.exception", agent=agent.name, error=str(e))
            return AgentMessage(
                sender="supervisor",
                message_type=MessageType.ERROR,
                content={"error": f"Agent {agent.name} failed: {e}"},
            )

    @property
    def execution_log(self) -> list[dict]:
        return self._execution_log
