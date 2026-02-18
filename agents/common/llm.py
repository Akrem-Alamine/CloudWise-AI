from anthropic import AsyncAnthropic

from backend.app.config import get_settings

settings = get_settings()

_client: AsyncAnthropic | None = None


def get_llm_client() -> AsyncAnthropic:
    global _client
    if _client is None:
        _client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    return _client


async def invoke_llm(
    system_prompt: str,
    user_message: str,
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float = 0.0,
) -> tuple[str, int]:
    """Invoke Claude and return (response_text, total_tokens)."""
    client = get_llm_client()
    response = await client.messages.create(
        model=model or settings.anthropic_model,
        max_tokens=max_tokens or settings.anthropic_max_tokens,
        temperature=temperature,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    )
    text = response.content[0].text
    total_tokens = response.usage.input_tokens + response.usage.output_tokens
    return text, total_tokens
