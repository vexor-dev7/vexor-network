"""Admin user management:  python -m app.cli create-admin --username NAME"""
import argparse
import asyncio
import getpass
import re
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.base import SessionLocal
from app.db.enums import AdminRole
from app.db.models import Administrator

USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,32}$")


def ask_password() -> str:
    pw = getpass.getpass("Password (min 10 characters): ")
    if len(pw) < 10:
        sys.exit("Password is too short.")
    if pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    return pw


async def create_admin(username: str, role: AdminRole, password: str) -> None:
    async with SessionLocal() as s:
        exists = (await s.execute(select(Administrator.id)
                                  .where(Administrator.username == username))).first()
        if exists:
            sys.exit("This username already exists.")
        s.add(Administrator(username=username, password_hash=hash_password(password), role=role))
        await s.commit()
    print(f"Admin '{username}' created with role '{role.value}'.")


async def reset_password(username: str, password: str) -> None:
    async with SessionLocal() as s:
        admin = (await s.execute(select(Administrator)
                                 .where(Administrator.username == username))).scalar_one_or_none()
        if admin is None:
            sys.exit("No such admin.")
        admin.password_hash = hash_password(password)
        await s.commit()
    print("Password updated.")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin")
    c.add_argument("--username", required=True)
    c.add_argument("--role", choices=[r.value for r in AdminRole], default="owner")
    r = sub.add_parser("reset-password")
    r.add_argument("--username", required=True)
    args = parser.parse_args()
    username = args.username.strip().lower()
    if not USERNAME_RE.match(username):
        sys.exit("Username: 3-32 chars, a-z 0-9 _ . - only.")
    if args.cmd == "create-admin":
        asyncio.run(create_admin(username, AdminRole(args.role), ask_password()))
    else:
        asyncio.run(reset_password(username, ask_password()))


if __name__ == "__main__":
    main()
