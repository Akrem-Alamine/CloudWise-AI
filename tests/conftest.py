import asyncio
import uuid
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.config import Settings, get_settings
from backend.app.db.base import Base
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.security.password import hash_password


# Override settings BEFORE anything else caches them
_test_settings = Settings(
    database_url="sqlite+aiosqlite:///./test.db",
    secret_key="test-secret-key-for-testing-only",
    jwt_private_key_path="./keys/jwt_private.pem",
    jwt_public_key_path="./keys/jwt_public.pem",
    jwt_algorithm="RS256",
    app_env="development",
    debug=True,
    groq_api_key="test-key",
)

# Clear the lru_cache and replace with test settings
get_settings.cache_clear()


def get_test_settings() -> Settings:
    return _test_settings


# Monkey-patch at import time so all modules see test settings
import backend.app.config  # noqa: E402

backend.app.config.get_settings = get_test_settings

# Now import app after settings are patched
from backend.app.main import app  # noqa: E402
from backend.app.security.jwt import create_token_pair  # noqa: E402


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def test_engine():
    engine = create_async_engine("sqlite+aiosqlite:///./test.db", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
async def client(db_session) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
async def test_user(db_session: AsyncSession) -> User:
    user = User(
        id=uuid.uuid4(),
        email="test@example.com",
        hashed_password=hash_password("testpassword123"),
        full_name="Test User",
        role="user",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
def auth_headers(test_user: User) -> dict:
    tokens = create_token_pair(test_user.id, test_user.role)
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
def mock_llm():
    """Mock the LLM to avoid real API calls in tests."""
    mock = AsyncMock()
    mock.return_value = ('{"test": "response"}', 100)
    return mock
