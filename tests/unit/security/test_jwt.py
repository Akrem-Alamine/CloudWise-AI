import uuid

import pytest

from backend.app.security.jwt import create_access_token, create_refresh_token, decode_token


# These tests require HS256 mode (test settings use secret_key as symmetric key)


def test_create_access_token():
    user_id = uuid.uuid4()
    token = create_access_token(user_id, "user")
    assert isinstance(token, str)
    assert len(token) > 0


def test_create_refresh_token():
    user_id = uuid.uuid4()
    token = create_refresh_token(user_id)
    assert isinstance(token, str)


def test_decode_access_token():
    user_id = uuid.uuid4()
    token = create_access_token(user_id, "user")
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert payload["role"] == "user"


def test_decode_refresh_token():
    user_id = uuid.uuid4()
    token = create_refresh_token(user_id)
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["type"] == "refresh"
