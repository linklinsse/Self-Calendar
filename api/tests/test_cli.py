"""
Operator CLI (app/cli.py): reset-password and list-users.
"""

import io

import pytest

from app import cli
from tests.conftest import auth_headers, register_and_login

OLD = "supersecret123"
NEW = "brand-new-password-42"


def _run(monkeypatch, argv, stdin=""):
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    return cli.main(argv)


def test_reset_password_from_stdin(client, monkeypatch, capsys):
    token = register_and_login(client, "alice", OLD)

    assert _run(monkeypatch, ["reset-password", "alice", "--password-stdin"], NEW + "\n") == 0
    assert "has been reset" in capsys.readouterr().out

    # Old password refused, new one accepted.
    assert client.post("/auth/login", json={"username": "alice", "password": OLD}).status_code == 401
    assert client.post("/auth/login", json={"username": "alice", "password": NEW}).status_code == 200

    # Sessions issued before the reset are revoked.
    assert client.get("/auth/me", headers=auth_headers(token)).status_code == 401


def test_reset_password_generate_prints_a_working_password(client, monkeypatch, capsys):
    register_and_login(client, "bob", OLD)

    assert _run(monkeypatch, ["reset-password", "bob", "--generate"]) == 0
    out = capsys.readouterr().out
    generated = out.split("New password: ", 1)[1].splitlines()[0]

    r = client.post("/auth/login", json={"username": "bob", "password": generated})
    assert r.status_code == 200, r.text


def test_reset_password_unknown_user(client, monkeypatch, capsys):
    assert _run(monkeypatch, ["reset-password", "nobody", "--password-stdin"], NEW + "\n") == 1
    assert "no user named 'nobody'" in capsys.readouterr().err


@pytest.mark.parametrize("bad", ["short", "é" * 40])  # too few chars / > 72 bytes
def test_reset_password_enforces_registration_rules(client, monkeypatch, capsys, bad):
    register_and_login(client, "carol", OLD)

    assert _run(monkeypatch, ["reset-password", "carol", "--password-stdin"], bad + "\n") == 1
    assert "invalid password" in capsys.readouterr().err
    # Unchanged.
    assert client.post("/auth/login", json={"username": "carol", "password": OLD}).status_code == 200


def test_reset_password_without_terminal_refuses_to_prompt(client, monkeypatch):
    register_and_login(client, "dave", OLD)
    with pytest.raises(SystemExit, match="no terminal"):
        _run(monkeypatch, ["reset-password", "dave"])


def test_list_users(client, monkeypatch, capsys):
    register_and_login(client, "zed", OLD)
    register_and_login(client, "amy", OLD)

    assert _run(monkeypatch, ["list-users"]) == 0
    assert capsys.readouterr().out.splitlines() == ["amy", "zed"]


def test_refuses_a_missing_sqlite_file(monkeypatch, tmp_path):
    missing = tmp_path / "nope.db"
    with pytest.raises(SystemExit, match="database not found"):
        cli._require_existing_sqlite_db(f"sqlite:///{missing}")
    assert not missing.exists()
