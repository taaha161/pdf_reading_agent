"""Tests for API keys: /api/keys endpoints and the API-key auth dependency."""
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from auth import Caller, get_api_or_session_user
from services.api_keys import KEY_PREFIX, MAX_ACTIVE_KEYS, display_prefix, generate_key, hash_key, is_api_key

NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)


def _row(**kw):
    return {"id": "k1", "name": "Agent", "prefix": "bsk_live_abcd", "created_at": NOW, "last_used_at": None, **kw}


def test_generated_keys_are_unique_and_prefixed():
    a, b = generate_key(), generate_key()
    assert a != b and a.startswith(KEY_PREFIX) and len(a) > 30
    assert is_api_key(a) and not is_api_key("eyJhbGciOi...") and not is_api_key(None)
    assert display_prefix(a) == a[: len(KEY_PREFIX) + 4]


def test_create_key_returns_plaintext_once_and_stores_only_hash(client):
    with patch("main.store.count_active_api_keys", return_value=0), patch(
        "main.store.create_api_key", return_value=_row()
    ) as create:
        r = client.post("/api/keys", json={"name": "  Agent  "})
    assert r.status_code == 201
    body = r.json()
    key = body["key"]
    user_id, name, prefix, key_hash = create.call_args.args
    assert (user_id, name) == ("test-user-id", "Agent")
    assert prefix == display_prefix(key) and key_hash == hash_key(key) and key not in create.call_args.args


def test_create_key_capped(client):
    with patch("main.store.count_active_api_keys", return_value=MAX_ACTIVE_KEYS), patch(
        "main.store.create_api_key"
    ) as create:
        assert client.post("/api/keys", json={"name": "x"}).status_code == 409
    create.assert_not_called()


def test_list_keys_never_returns_key(client):
    with patch("main.store.list_api_keys", return_value=[_row(last_used_at=NOW)]):
        body = client.get("/api/keys").json()
    assert body["keys"][0]["prefix"] == "bsk_live_abcd" and "key" not in body["keys"][0]


def test_revoke_key(client):
    with patch("main.store.revoke_api_key", return_value=True) as revoke:
        assert client.delete("/api/keys/k1").status_code == 200
    revoke.assert_called_once_with("test-user-id", "k1")
    with patch("main.store.revoke_api_key", return_value=False):
        assert client.delete("/api/keys/nope").status_code == 404


def test_key_endpoints_require_login():
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as c:
        assert c.get("/api/keys").status_code == 401
        assert c.post("/api/keys", json={"name": "x"}).status_code == 401


def _creds(token):
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def test_api_key_auth_resolves_user():
    key = generate_key()
    with patch("store.get_user_id_by_api_key_hash", return_value="u-1") as lookup:
        caller = get_api_or_session_user(_creds(key))
    assert caller == Caller(user_id="u-1", via_api_key=True)
    lookup.assert_called_once_with(hash_key(key))


def test_revoked_or_unknown_key_is_401():
    with patch("store.get_user_id_by_api_key_hash", return_value=None):
        with pytest.raises(HTTPException) as e:
            get_api_or_session_user(_creds(generate_key()))
    assert e.value.status_code == 401


def test_jwt_falls_back_to_session_auth():
    with patch("auth._decode_supabase_jwt", return_value={"sub": "u-2"}), patch(
        "store.get_user_id_by_api_key_hash"
    ) as lookup:
        caller = get_api_or_session_user(_creds("eyJ.jwt.token"))
    assert caller == Caller(user_id="u-2", via_api_key=False)
    lookup.assert_not_called()


def test_missing_credentials_is_401():
    with pytest.raises(HTTPException) as e:
        get_api_or_session_user(None)
    assert e.value.status_code == 401
