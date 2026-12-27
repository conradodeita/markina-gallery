"""Prove retention with two synthetic records in an in-memory database."""

from datetime import timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import AuditEvent, Base, EmailDelivery, PhotographerSignup, now
from app.photographer_signup import process_signup_expiry


def main():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[PhotographerSignup.__table__, AuditEvent.__table__, EmailDelivery.__table__])
    session = sessionmaker(bind=engine, expire_on_commit=False)
    instant = now()
    with session.begin() as db:
        entries = [
            PhotographerSignup(photographer_name="Synthetic", email=f"retention-{age}@example.test",
                               state="email_pending", created_at=instant - timedelta(days=age),
                               otp_expires_at=instant + timedelta(minutes=5))
            for age in (31, 2)
        ]
        db.add_all(entries)
    expired, recent = [row.id for row in entries]
    if not process_signup_expiry(session_factory=session):
        raise RuntimeError("retention_not_executed")
    with session() as db:
        if db.get(PhotographerSignup, expired) is not None or db.get(PhotographerSignup, recent) is None:
            raise RuntimeError("retention_fixture_unverified")
    print("signup_retention_synthetic_verified")


if __name__ == "__main__":
    main()
