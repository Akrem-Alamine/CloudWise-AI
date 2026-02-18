from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str = "healthy"
    version: str = "0.1.0"
    services: dict[str, str] = {}


class ErrorResponse(BaseModel):
    detail: str
    error_code: str | None = None


class PaginationParams(BaseModel):
    page: int = 1
    page_size: int = 20


class MessageResponse(BaseModel):
    message: str
