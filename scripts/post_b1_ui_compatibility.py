"""Prova 0134 no mesmo isolador sintético usado pela B1."""
from scripts.global_postgresql_facial_compatibility import (
    MIGRATE_CODE,
    PROBE_CODE,
    FacialCompatibility,
)

MIGRATION_CODE = MIGRATE_CODE.replace(
    "from app.global_postgresql_backup_release_migration import _verified_config,EXPECTED_START,apply\nconfig=_verified_config()",
    "from app.global_postgresql_backup_release_migration import _config\n"
    "from app.post_b1_ui_migration import verified_config,EXPECTED_START,main\nconfig=verified_config()",
).replace("if apply()!=0:", "if main(['apply-palette'])!=0:")


class PostB1Compatibility(FacialCompatibility):
    schema_final = "20261204_0134"
    label_prefix = "io.pickyourpic.post-b1.compatibility"
    resource_prefix = "pyp-post-b1-compat-"
    directory_prefix = "post-b1-compatibility-"
    migrate_code = MIGRATION_CODE
    probe_code = PROBE_CODE.replace("20261201_0133", "20261204_0134")
