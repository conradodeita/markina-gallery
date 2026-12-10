"""Run the operational DDL contracts in the PostgreSQL backend CI shards."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.test_tenant_facial_photo_0136_migration import MigrationTests  # noqa: F401
