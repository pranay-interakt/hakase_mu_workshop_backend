"""Command line: `python -m workshop <command>`.

add-admin EMAIL NAME     add an instructor (asks for the password twice)
password EMAIL           change an instructor's password
serve [--port 8040]      run the API (pm2 runs this; Caddy or nginx in front)
init                     create the database (serve does this too)
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from .config import Settings
from .db import Database, now
from .main import create_app
from .security import hash_password

MIN_PASSWORD = 12


def ask_password() -> str:
    password = os.environ.get("WORKSHOP_PASSWORD") or ""
    if password:
        return password
    first = getpass.getpass("Password (12 characters or more): ")
    if first != getpass.getpass("The same again: "):
        sys.exit("The two passwords are different.")
    return first


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="workshop", description="Hakase Workshop")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add-admin", help="add an instructor")
    add.add_argument("email")
    add.add_argument("name")
    change = commands.add_parser("password", help="change an instructor's password")
    change.add_argument("email")
    serve = commands.add_parser("serve", help="run the app")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    commands.add_parser("init", help="create the database")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if args.command == "serve":
        import uvicorn

        host = args.host or settings.host
        port = args.port or settings.port
        print(f"Hakase Workshop API on http://{host}:{port} (database {settings.db_path})", flush=True)
        uvicorn.run(
            create_app(settings),
            host=host,
            port=port,
            proxy_headers=True,
            forwarded_allow_ips="127.0.0.1",
            log_level="warning",
            access_log=False,
        )
        return

    os.makedirs(os.path.dirname(settings.db_path) or ".", exist_ok=True)
    db = Database(settings.db_path)
    if args.command == "init":
        print(f"Database ready: {settings.db_path}")
    elif args.command == "add-admin":
        password = ask_password()
        if len(password) < MIN_PASSWORD:
            sys.exit(f"Use at least {MIN_PASSWORD} characters.")
        if db.one("SELECT 1 FROM admins WHERE email = ?", (args.email,)):
            sys.exit("That email is already an instructor. Use `password` to change the password.")
        with db.write() as dbx:
            dbx.execute(
                "INSERT INTO admins (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (args.email.strip(), args.name.strip(), hash_password(password), now()),
            )
        print(f"Added {args.name} <{args.email}>.")
    elif args.command == "password":
        if not db.one("SELECT 1 FROM admins WHERE email = ?", (args.email,)):
            sys.exit("No instructor has that email.")
        password = ask_password()
        if len(password) < MIN_PASSWORD:
            sys.exit(f"Use at least {MIN_PASSWORD} characters.")
        with db.write() as dbx:
            dbx.execute("UPDATE admins SET password_hash = ? WHERE email = ?", (hash_password(password), args.email))
            dbx.execute("DELETE FROM admin_sessions WHERE admin_id = (SELECT id FROM admins WHERE email = ?)", (args.email,))
        print("Password changed. Signed out everywhere.")


if __name__ == "__main__":
    main()
