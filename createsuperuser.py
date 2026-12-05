from __future__ import annotations

import argparse
from sqlalchemy import select
from app.database import SessionLocal
from app.main import ensure_schema_and_seed
from app.models import User
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote a superuser/owner account")
    parser.add_argument("--email", required=True, help="Superuser email")
    parser.add_argument("--password", required=True, help="Superuser password (min 8 chars)")
    parser.add_argument("--name", default="Platform Superuser", help="Full name")
    parser.add_argument("--region", default="IN-UP", help="Region code")
    args = parser.parse_args()

    ensure_schema_and_seed()
    clean_email = args.email.lower().strip()

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == clean_email))
        if user:
            user.role = "owner"
            user.full_name = args.name.strip()
            user.region = args.region.strip().upper()
            user.password_hash = hash_password(args.password)
            user.is_active = True
            db.commit()
            print(f"Updated existing user to owner: {clean_email}")
        else:
            user = User(
                email=clean_email,
                full_name=args.name.strip(),
                password_hash=hash_password(args.password),
                role="owner",
                region=args.region.strip().upper(),
                is_active=True,
            )
            db.add(user)
            db.commit()
            print(f"Created new superuser/owner: {clean_email}")


if __name__ == "__main__":
    main()