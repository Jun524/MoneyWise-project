import pytest

from moneywise.auth import current_user


def test_local_auth(monkeypatch):
    monkeypatch.setenv("APP_ENV", "local")
    assert current_user({}) == "demo-user"


def test_production_rejects_missing_or_other_identity(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_REQUIRE_AUTH", "true")
    monkeypatch.setenv("ALLOWED_USER_ID", "user-a")
    with pytest.raises(PermissionError):
        current_user({})
    with pytest.raises(PermissionError):
        current_user({"X-MS-CLIENT-PRINCIPAL-ID": "user-b"})
    assert current_user({"X-MS-CLIENT-PRINCIPAL-ID": "user-a"}) == "user-a"
