"""Provision dedicated Claim Reviewer and System Administrator staff accounts."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

import app.models  # noqa: F401, E402
from app.core.database import Base, get_engine, get_session_factory  # noqa: E402
from app.core.security import UserRole, hash_password  # noqa: E402
from app.models.user import User, UserProfile  # noqa: E402


def seed_staff() -> None:
    engine = get_engine()
    if str(engine.url).startswith("sqlite"):
        Base.metadata.create_all(bind=engine)

    admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@claimai.in").lower()
    admin_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "Admin@ClaimAI2026!")
    reviewer_email = os.getenv("BOOTSTRAP_REVIEWER_EMAIL", "reviewer@claimai.in").lower()
    reviewer_password = os.getenv("BOOTSTRAP_REVIEWER_PASSWORD", "Reviewer@ClaimAI2026!")

    db = get_session_factory()()
    try:
        for email, pwd, full_name, role in [
            (admin_email, admin_password, "ClaimAI System Admin", UserRole.ADMIN.value),
            (reviewer_email, reviewer_password, "Senior Claim Reviewer", UserRole.REVIEWER.value),
        ]:
            user = db.query(User).filter(User.email == email).first()
            if not user:
                user = User(
                    email=email,
                    password_hash=hash_password(pwd),
                    full_name=full_name,
                    role=role,
                    is_active=True,
                    is_verified=True,
                )
                db.add(user)
                db.flush()
                db.add(UserProfile(user_id=user.id))
                print(f"Created staff account: {email} ({role})")
            else:
                user.role = role
                print(f"Verified staff account: {email} ({role})")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed_staff()
