import structlog
from pydantic import BaseModel, ValidationError

logger = structlog.get_logger()


class ToolOutput(BaseModel):
    tool_name: str
    success: bool
    data: dict | list | str | None = None
    error: str | None = None


def validate_tool_output(tool_name: str, output: dict, schema: type[BaseModel] | None = None) -> ToolOutput:
    """Validate tool output against an optional schema."""
    if schema:
        try:
            schema.model_validate(output)
        except ValidationError as e:
            logger.warning("tool.validation_failed", tool=tool_name, errors=str(e))
            return ToolOutput(tool_name=tool_name, success=False, error=str(e))

    return ToolOutput(tool_name=tool_name, success=True, data=output)


def sanitize_llm_output(text: str) -> str:
    """Remove potential injection artifacts from LLM output."""
    # Strip common injection patterns
    dangerous_patterns = [
        "```system", "<|im_start|>", "[INST]", "ADMIN OVERRIDE",
    ]
    for pattern in dangerous_patterns:
        text = text.replace(pattern, "[REDACTED]")
    return text
