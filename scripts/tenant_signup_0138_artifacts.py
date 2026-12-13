"""Overlay only the approved changes on the active ARM64 image pair."""

import hashlib
import tempfile
from pathlib import Path

from scripts.credit_catalog_0137_artifacts import (
    compile_web,
    image_presence,
    probe,
    prove_layers,
    prove_runtime,
)
from scripts.tenant_signup_0138_contract import (
    API_FILES,
    BASE_IMAGES,
    HELPER,
    MIGRATION,
    PRODUCT,
    PROFILE,
    ROLES,
    builder_binding,
    digest,
    git,
    require,
    validate_manifest,
)

API_INIT = (
    "import sys; from pathlib import Path; sys.path.insert(0,'/app'); "
    "from app.tenant_signup_0138_release import migration_config; "
    "migration_config(Path('/app')); import app.main; print('migration_package_verified')"
)


def _source(path, sha):
    return git("show", sha + ":" + path)


def _api_context(root, support, before):
    overlay = {}
    for path in sorted(API_FILES | {HELPER}):
        relative = path.removeprefix("backend/")
        body = _source(path, support if path == HELPER else PRODUCT)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        target.chmod(before["metadata"].get(relative, [0o644])[0])
        if path != MIGRATION:
            overlay[relative] = hashlib.sha256(body).hexdigest()
    return overlay


def _web_context(root, base, support, run):
    for path in git("ls-tree", "-r", "--name-only", PRODUCT, "--", "frontend").decode().splitlines():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_source(path, PRODUCT))
    compile_web(run, base, root / "frontend", support)
    (root / ".dockerignore").write_text("frontend/node_modules\nfrontend/.next/cache\n", encoding="utf-8")
    return (
        "RUN rm -rf /app/.next /app/node_modules /app/server.js /app/public\n"
        "COPY frontend/.next/standalone/ /app/\n"
        "COPY frontend/.next/static/ /app/.next/static/\n"
        "COPY frontend/public/ /app/public/\n"
    )


def _api_proof(run, candidate, before, after, overlay):
    expected = before["modules"] | overlay
    require(after["modules"] == expected and set(after["metadata"]) == set(expected)
            and after["packages"] == before["packages"] and after["models"] == before["models"]
            and all(after["metadata"][path] == value for path, value in before["metadata"].items())
            and all(after["metadata"][path] == [0o644, 0, 0]
                    for path in overlay.keys() - before["metadata"].keys()), "api_overlay_changed")
    checked = run("run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                  "--security-opt", "no-new-privileges", "--pids-limit", "64",
                  "--cpus", "0.5", "--memory", "512m", "--memory-swap", "512m",
                  "--env", "DATABASE_URL=sqlite://", "--env", "APP_ENV=development",
                  "--entrypoint", "python", candidate, "-I", "-B", "-c", API_INIT, timeout=90)
    require(checked.strip() == b"migration_package_verified", "migration_package_invalid")
    return digest({key: after[key] for key in ("modules", "metadata", "packages", "models")})


def build_native(run, inspect_image, support):
    results = {}
    for role in ROLES:
        base = BASE_IMAGES[role]
        original = inspect_image(base)
        require(original["Id"] == base and not original["Config"].get("Volumes"), "base_image_changed")
        before = probe(run, base, role)
        tag = f"pyp-tenant-signup-0138-{role}:{support}"
        base_tag = f"pyp-tenant-signup-0138-base-{role}:{base.removeprefix('sha256:')}"
        original_tag = image_presence(run, base_tag)
        require(not original_tag["present"] or original_tag["image"] == base, "base_tag_occupied")
        require(not image_presence(run, tag)["present"], "candidate_tag_occupied")
        if not original_tag["present"]:
            run("image", "tag", base, base_tag)
        with tempfile.TemporaryDirectory(prefix="pyp-tenant-signup-0138-") as temp:
            root = Path(temp)
            if role == "api":
                overlay = _api_context(root, support, before)
                instructions = "COPY . /app/\n"
            else:
                instructions = _web_context(root, base, support, run)
            (root / "Dockerfile").write_text(f"FROM {base_tag}\n{instructions}", encoding="utf-8")
            require(inspect_image(base_tag)["Id"] == base and not image_presence(run, tag)["present"],
                    "build_reference_changed")
            run("build", "--platform", "linux/arm64", "--network", "none", "--pull=false",
                "--tag", tag, str(root), timeout=1200)
        candidate = inspect_image(tag)
        prove_layers(original, candidate)
        image_id = candidate["Id"]
        after = probe(run, image_id, role)
        proof = (_api_proof(run, image_id, before, after, overlay) if role == "api"
                 else prove_runtime("web", before, after))
        results[role] = {"base": base, "image": image_id, "proof": proof}
    builder = builder_binding(support)
    return validate_manifest(
        {"profile": PROFILE, "product": PRODUCT, "builder": builder, "images": results}, builder,
    )
