"""Boot the exact API image with synthetic tenant records on an internal lab network."""

import os

PASSWORD = "synthetic-wildcard-lab-credential"
TOTP = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
DOMAIN = "pickyourpic.com.br"

def main():
    os.environ.update(APP_ENV="test", DATABASE_URL="sqlite:////tmp/ingress-lab.sqlite",
                      PUBLIC_APP_ORIGIN="https://markina.pickyourpic.com.br")

    import tests.conftest  # noqa: F401 - installs only synthetic test settings
    import uvicorn
    from app.auth import (
        AdminUser,
        PlatformTenantSignupSetting,
        SessionLocal,
        Tenant,
        TenantAdmin,
        engine,
        password_hasher,
    )
    from app.main import app
    from tests.schema_fixtures import create_test_schema

    create_test_schema(engine)
    with SessionLocal() as db:
        db.add(PlatformTenantSignupSetting(id=1, enabled=False))
        for label, state, active in (
            ("markina", "ready", True), ("studio-a", "ready", True), ("studio-b", "ready", True),
            ("reserved", "reserved", True), ("suspended", "ready", False),
            ("deep.studio-a", "ready", True),
        ):
            tenant = Tenant(canonical_host=f"{label}.{DOMAIN}", canonical_host_status=state,
                            status="active" if active else "suspended")
            db.add(tenant)
            if label in {"studio-a", "studio-b"}:
                admin = AdminUser(email=f"{label}@example.invalid", email_verified=True,
                                  password_hash=password_hasher.hash(PASSWORD))
                admin.totp_secret = TOTP
                db.add(admin)
                db.flush()
                db.add(TenantAdmin(tenant_id=tenant.id, admin_user_id=admin.id))
        db.commit()
    uvicorn.run(app, host="0.0.0.0", port=8000, lifespan="off")


if __name__ == "__main__":
    main()
