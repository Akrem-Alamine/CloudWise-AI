from groq import AsyncGroq

from backend.app.config import get_settings

settings = get_settings()

_client: AsyncGroq | None = None


def get_llm_client() -> AsyncGroq:
    global _client
    if _client is None:
        _client = AsyncGroq(api_key=settings.groq_api_key)
    return _client


async def invoke_llm(
    system_prompt: str,
    user_message: str,
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float = 0.6,
) -> tuple[str, int]:
    """Invoke LLM via Groq and return (response_text, total_tokens)."""
    client = get_llm_client()
    response = await client.chat.completions.create(
        model=model or settings.groq_model,
        max_completion_tokens=max_tokens or settings.groq_max_tokens,
        temperature=temperature,
        top_p=0.95,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    )
    text = response.choices[0].message.content or ""

    # qwen3 reasoning models emit <think>...</think> blocks before the answer.
    # Strip them so downstream JSON parsing always sees clean output.
    import re
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    total_tokens = (response.usage.prompt_tokens + response.usage.completion_tokens) if response.usage else 0
    return text, total_tokens
