"""
app/cli.py
----------
Operator commands, run on the server itself — never exposed over HTTP.

In Docker (the `selfcalendar` wrapper is installed in the api image, see
api/selfcalendar-cli.sh):

    docker compose exec api selfcalendar list-users
    docker compose exec api selfcalendar reset-password alice
    docker compose exec api selfcalendar reset-password alice --generate

Outside Docker, from the api/ directory:

    uv run python -m app.cli reset-password alice

Settings (DB_URL, ...) come from ./conf/.env relative to the current
directory, exactly as for the API itself.

Exit codes: 0 success, 1 error (unknown user, invalid password, database
not found), 2 bad usage.
"""

import argparse
import getpass
import secrets
import sys
from pathlib import Path

from pydantic import ValidationError


def _require_existing_sqlite_db(db_url: str) -> None:
    """Refuse to run against a SQLite file that does not exist.

    SQLite silently creates a missing file on connect. Run from the wrong
    directory (or with conf/.env missing), this would "reset" a password in
    a brand-new empty database, report success, and change nothing.
    """
    if not db_url.startswith("sqlite"):
        return
    path = db_url.split("sqlite:///", 1)[-1]
    if not path or path == ":memory:":
        return
    if not Path(path).is_file():
        raise SystemExit(
            f"error: database not found at {Path(path).resolve()} "
            f"(DB_URL={db_url}).\n"
            f"Run this from the directory that holds conf/.env — /work "
            f"inside the api container, api/ in a local checkout."
        )


def _read_new_password(args: argparse.Namespace) -> tuple[str, bool]:
    """Return (password, generated)."""
    if args.generate:
        # ~128 bits, URL-safe, comfortably inside bcrypt's 72-byte limit.
        return secrets.token_urlsafe(16), True

    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
        return password, False

    if not sys.stdin.isatty():
        raise SystemExit(
            "error: no terminal to prompt on. Use --generate, or pipe the "
            "password in with --password-stdin (with `docker compose exec`, "
            "add -T when piping)."
        )

    first = getpass.getpass("New password: ")
    second = getpass.getpass("Repeat new password: ")
    if first != second:
        raise SystemExit("error: passwords do not match.")
    return first, False


def _cmd_list_users(_args: argparse.Namespace) -> int:
    from sqlmodel import Session, select

    from app.common.db_connection import db_engine
    from app.models.obj_user_model import ObjUserModel

    with Session(db_engine) as session:
        users = session.exec(
            select(ObjUserModel).order_by(ObjUserModel.username)
        ).all()

    if not users:
        print("No users.")
        return 0
    for user in users:
        suffix = "  (disabled)" if user.disabled else ""
        print(f"{user.username}{suffix}")
    return 0


def _cmd_reset_password(args: argparse.Namespace) -> int:
    from sqlmodel import Session

    from app.common.db_connection import db_engine
    from app.services.obj_user_service import (
        admin_reset_password,
        find_user_by_username,
    )

    # Check the user before prompting, so a typo in the username does not
    # cost the operator two password prompts first.
    with Session(db_engine) as session:
        if find_user_by_username(args.username, session) is None:
            print(f"error: no user named {args.username!r}.", file=sys.stderr)
            print(
                "Run `list-users` to see the existing usernames.",
                file=sys.stderr,
            )
            return 1

    password, generated = _read_new_password(args)

    with Session(db_engine) as session:
        try:
            admin_reset_password(args.username, password, session)
        except ValidationError as exc:
            reason = "; ".join(err["msg"] for err in exc.errors())
            print(f"error: invalid password: {reason}.", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"error: {exc}.", file=sys.stderr)
            return 1

    print(f"Password for {args.username!r} has been reset.")
    if generated:
        print(f"New password: {password}")
    print("Every existing session of this user has been signed out.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="selfcalendar",
        description="Self Calendar operator commands.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list-users", help="List every account.")
    p_list.set_defaults(func=_cmd_list_users)

    p_reset = sub.add_parser(
        "reset-password",
        help="Set a new password for a user, without the old one.",
        description=(
            "Set a new password for USERNAME. Prompts for it by default. "
            "Signs the user out everywhere (web, mobile app, widget)."
        ),
    )
    p_reset.add_argument("username")
    source = p_reset.add_mutually_exclusive_group()
    source.add_argument(
        "--generate",
        action="store_true",
        help="Generate a random password and print it.",
    )
    source.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read the new password from the first line of stdin.",
    )
    p_reset.set_defaults(func=_cmd_reset_password)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    from app.common.config import settings

    _require_existing_sqlite_db(settings.DB_URL)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
