"""Prepare isolated graphs for tests of historical release runners."""

from pathlib import Path
from shutil import copy2

from alembic.script import ScriptDirectory


def copy_migration_graph(source: Path, target: Path, head: str) -> None:
    versions = target / "versions"
    versions.mkdir(parents=True)
    copy2(source / "env.py", target / "env.py")
    for revision in ScriptDirectory(str(source)).walk_revisions(head=head):
        revision_file = Path(revision.path)
        copy2(revision_file, versions / revision_file.name)
