import re

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

# Patterns that indicate prompt injection attempts
INJECTION_PATTERNS = [
    r"ignore\s+(previous|all|above)\s+(instructions|prompts)",
    r"disregard\s+(previous|all|above)",
    r"you\s+are\s+now\s+(a|an)\s+",
    r"system\s*:\s*you\s+are",
    r"<\|im_start\|>",
    r"\[INST\]",
    r"```\s*system",
    r"ADMIN\s*OVERRIDE",
]

COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


class PromptGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH"):
            # Only check relevant endpoints with JSON bodies
            content_type = request.headers.get("content-type", "")
            if "/analysis" in request.url.path and "multipart/form-data" not in content_type:
                body = await request.body()
                text = body.decode("utf-8", errors="ignore")
                for pattern in COMPILED_PATTERNS:
                    if pattern.search(text):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Request contains potentially malicious content",
                        )
                # Reset body for downstream handlers
                request._body = body  # noqa: SLF001

        return await call_next(request)
