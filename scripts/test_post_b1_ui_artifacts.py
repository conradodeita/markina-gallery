"""Real Git objects bind the new release manifest; no Docker or remote reads."""
import json
import subprocess

import pytest

from scripts import post_b1_ui_artifacts as artifacts
from scripts.global_postgresql_backup_release import ReleaseScopeError
from scripts.global_postgresql_publication_program import PublicationProgramError


@pytest.fixture
def repository(tmp_path, monkeypatch):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, capture_output=True,
                              text=True, check=True).stdout.strip()
    git("init", "--quiet")
    git("config", "user.name", "Synthetic fixture")
    git("config", "user.email", "fixture@example.test")
    git("config", "commit.gpgsign", "false")
    source = tmp_path / "application.txt"
    source.write_text("before", encoding="utf8")
    git("add", "application.txt")
    git("commit", "--quiet", "-m", "test: baseline")
    base = git("rev-parse", "HEAD")
    source.write_text("after", encoding="utf8")
    git("add", "application.txt")
    git("commit", "--quiet", "-m", "test: candidate")
    target = git("rev-parse", "HEAD")
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(json.dumps({"base_sha": base, "paths": ["application.txt"]}), encoding="utf8")
    monkeypatch.setattr(artifacts, "ROOT", tmp_path)
    monkeypatch.setattr(artifacts, "ALLOWLIST", allowlist)
    monkeypatch.setattr(artifacts, "PUBLISHED_B1_SHA", base)
    return tmp_path / "manifest.json", target, allowlist


def arguments(operation, path, target):
    return [operation, "--sha", target, "--run-id", "7", "--ci-run-id", "8",
            "--ci-run-attempt", "1", "--manifest", str(path)]


def test_create_verify_review_share_exact_git_blobs_and_cannot_overwrite(repository, capsys):
    path, target, _ = repository
    assert artifacts.main(arguments("create", path, target)) == 0
    expected = capsys.readouterr().out.strip()
    assert artifacts.main(arguments("verify", path, target)) == 0
    assert capsys.readouterr().out.strip() == expected
    assert artifacts.main(arguments("review", path, target)) == 0
    review = capsys.readouterr().out
    assert [line for line in review.splitlines() if line.startswith("release_manifest_sha256=")] == [expected]
    assert "manifesto pós-B1 verificado" in review and "application.txt" in review
    with pytest.raises(FileExistsError): artifacts.main(arguments("create", path, target))


@pytest.mark.parametrize("drift", ["base", "blob", "path", "ci", "omitted"])
def test_altered_manifest_cannot_be_reviewed_as_approved_candidate(repository, drift):
    path, target, _ = repository
    artifacts.main(arguments("create", path, target))
    manifest = json.loads(path.read_text())
    if drift == "base": manifest["base_sha"] = target
    if drift == "blob": manifest["paths"][0]["git_blob"] = "f" * 40
    if drift == "path": manifest["paths"][0]["path"] = "other.txt"
    if drift == "ci": manifest["ci_run_id"] = 99
    if drift == "omitted": manifest["paths"] = []
    path.write_text(json.dumps(manifest), encoding="utf8")
    with pytest.raises((ReleaseScopeError, PublicationProgramError)):
        artifacts.main(arguments("review", path, target))


@pytest.mark.parametrize("paths", [["../other"], ["/absolute"], ["a\\b"], ["./a"], ["a//b"], ["a", "a"], []])
def test_allowlist_does_not_accept_patterns_or_ambiguous_paths(repository, paths):
    _, _, allowlist = repository
    value = json.loads(allowlist.read_text()) | {"paths": paths}
    allowlist.write_text(json.dumps(value), encoding="utf8")
    with pytest.raises(PublicationProgramError): artifacts.allowed_paths()
