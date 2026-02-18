import pytest

from backend.app.models.user import User
from backend.app.security.password import hash_password
from backend.app.services.user_service import authenticate_user, create_user


@pytest.mark.asyncio
async def test_create_user(db_session):
    user = await create_user(db_session, "new@example.com", "password123", "New User")
    assert user.email == "new@example.com"
    assert user.full_name == "New User"
    assert user.role == "user"
    assert user.hashed_password != "password123"


@pytest.mark.asyncio
async def test_create_user_duplicate(db_session):
    await create_user(db_session, "dup@example.com", "password123", "User 1")
    with pytest.raises(ValueError, match="Email already registered"):
        await create_user(db_session, "dup@example.com", "password456", "User 2")


@pytest.mark.asyncio
async def test_authenticate_user_success(db_session):
    await create_user(db_session, "auth@example.com", "password123", "Auth User")
    user = await authenticate_user(db_session, "auth@example.com", "password123")
    assert user is not None
    assert user.email == "auth@example.com"


@pytest.mark.asyncio
async def test_authenticate_user_wrong_password(db_session):
    await create_user(db_session, "wrong@example.com", "password123", "Wrong User")
    user = await authenticate_user(db_session, "wrong@example.com", "wrongpassword")
    assert user is None
