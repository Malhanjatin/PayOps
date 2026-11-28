import pytest
from pydantic import ValidationError

from app.core.config import Settings

ENV_VARS = [
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    # Start every test with none of our variables set, whatever the shell has.
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def make_settings():
    # _env_file=None: never read the real .env file in tests.
    return Settings(_env_file=None)


def test_database_url_built_from_env(monkeypatch):
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("POSTGRES_DB", "payops_test")
    monkeypatch.setenv("POSTGRES_HOST", "db.internal")
    monkeypatch.setenv("POSTGRES_PORT", "6543")

    url = make_settings().database_url

    assert url.render_as_string(hide_password=False) == (
        "postgresql+psycopg://alice:secret@db.internal:6543/payops_test"
    )


def test_host_and_port_have_defaults(monkeypatch):
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("POSTGRES_DB", "payops_test")

    settings = make_settings()

    assert settings.POSTGRES_HOST == "localhost"
    assert settings.POSTGRES_PORT == 5432


def test_password_with_special_characters_is_escaped(monkeypatch):
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:w/rd#1")
    monkeypatch.setenv("POSTGRES_DB", "payops_test")

    url = make_settings().database_url

    assert url.password == "p@ss:w/rd#1"
    assert url.host == "localhost"
    assert "p%40ss%3Aw%2Frd%231" in url.render_as_string(hide_password=False)


@pytest.mark.parametrize("missing", ["POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"])
def test_missing_required_value_raises(monkeypatch, missing):
    values = {"POSTGRES_USER": "alice", "POSTGRES_PASSWORD": "secret", "POSTGRES_DB": "payops_test"}
    for name, value in values.items():
        if name != missing:
            monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError) as exc_info:
        make_settings()

    assert missing in str(exc_info.value)


def test_non_numeric_port_raises(monkeypatch):
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("POSTGRES_DB", "payops_test")
    monkeypatch.setenv("POSTGRES_PORT", "not-a-port")

    with pytest.raises(ValidationError):
        make_settings()
