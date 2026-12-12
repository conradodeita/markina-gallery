"""Native image overlays and runtime proofs. Called only by protected prepare."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
from pathlib import Path

from scripts.credit_catalog_0137_contract import (
    API_IMAGE,
    API_MODULES,
    HEX,
    IMAGE,
    MIGRATION,
    PRODUCT,
    PROFILE,
    ROLES,
    SHA,
    candidate_tag,
    digest,
    git,
    prepare_stage,
    prove_api_sources,
    require,
    reviewed_sources,
    verify_web_base,
)

API_PROBE = r'''
import base64,hashlib,json,stat
from pathlib import Path
from importlib.metadata import distributions
root=Path('/app')
paths=('app/auth.py','app/main.py','app/photographer_credits.py')
files=list((root/'app').rglob('*.py'))
print(json.dumps({
 'modules':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
 'metadata':{str(p.relative_to(root)):[stat.S_IMODE(p.stat().st_mode),p.stat().st_uid,p.stat().st_gid] for p in files},
 'packages':sorted((d.metadata['Name'],d.version) for d in distributions()),
 'models':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ('/app/facial-assets','/opt/markina-face-models') for p in Path(folder).rglob('*') if p.is_file()},
 'sources':{p:base64.b64encode((root/p).read_bytes()).decode() for p in paths if (root/p).is_file()}}))
'''
WEB_PROBE = r'''
const fs=require('fs');
console.log(JSON.stringify({node:process.version,next:require('/app/node_modules/next/package.json').version,
react:require('/app/node_modules/react/package.json').version,reactDom:require('/app/node_modules/react-dom/package.json').version}));
'''


def validate_manifest(value):
    require(isinstance(value, dict) and set(value) == {"profile", "product", "support", "images"}
            and value["profile"] == PROFILE and value["product"] == PRODUCT
            and isinstance(value["support"], str) and SHA.fullmatch(value["support"])
            and isinstance(value["images"], dict) and set(value["images"]) == set(ROLES), "manifest_invalid")
    for role in ROLES:
        item = value["images"][role]
        require(isinstance(item, dict) and set(item) == {"base", "image", "proof"}
                and all(isinstance(item[key], str) and IMAGE.fullmatch(item[key]) for key in ("base", "image"))
                and item["base"] != item["image"] and isinstance(item["proof"], str)
                and HEX.fullmatch(item["proof"]), "image_manifest_invalid")
    require(len({item["image"] for item in value["images"].values()}) == 2, "image_role_reused")
    return value


def image_presence(run, tag):
    identities = run("image", "ls", "--no-trunc", "--quiet", "--filter", "reference=" + tag).decode().split()
    require(len(identities) <= 1 and all(IMAGE.fullmatch(value) for value in identities), "prepared_tag_inventory_invalid")
    return {"present": bool(identities), **({"image": identities[0]} if identities else {})}


def prepared_images(run, support):
    """Observe exact current/legacy references without adopting or removing either."""
    return {role: {"current": image_presence(run, candidate_tag(role, support)),
                   "legacy": image_presence(run, f"pyp-credit-catalog-0137-{role}:{PRODUCT}")}
            for role in ROLES}


def candidate_slots(run, support):
    references = {role: candidate_tag(role, support) for role in ROLES}
    for tag in references.values():
        require(not image_presence(run, tag)["present"], "candidate_tag_occupied")
    return references


def prove_layers(base, candidate):
    require(base["Os"] == candidate["Os"] == "linux"
            and base["Architecture"] == candidate["Architecture"] == "arm64", "architecture_changed")
    old, new = base["RootFS"]["Layers"], candidate["RootFS"]["Layers"]
    require(old and len(new) > len(old) and new[:len(old)] == old, "base_layers_changed")
    require(base["Config"] == candidate["Config"], "image_config_changed")


def prove_runtime(role, before, after, overlay=None):
    require(role in ROLES, "artifact_role_invalid")
    if role == "web":
        require(set(before) == {"node", "next", "react", "reactDom"} and before == after,
                "web_dependencies_changed")
    else:
        overlay = reviewed_sources() if overlay is None else overlay
        require(set(overlay) == set(API_MODULES), "overlay_scope_invalid")
        old_sources = {path: base64.b64decode(body, validate=True) for path, body in before["sources"].items()}
        # The source-scope proof covers all original files via their hashes below.
        prove_api_sources(old_sources, old_sources | overlay)
        expected = dict(before["modules"])
        expected.update({path: hashlib.sha256(body).hexdigest() for path, body in overlay.items()})
        require(after["modules"] == expected and before["packages"] == after["packages"]
                and before["models"] == after["models"], "api_runtime_changed")
        require(all(after["metadata"].get(path) == metadata for path, metadata in before["metadata"].items())
                and set(after["metadata"]) == set(expected)
                and all(after["metadata"][path][1:] == [0, 0] for path in overlay), "source_metadata_changed")
    return digest({"role": role, "runtime": after})


def probe(run, image, role):
    require(role in ROLES and IMAGE.fullmatch(image), "probe_scope_invalid")
    executable, code = ("python", API_PROBE) if role == "api" else ("node", WEB_PROBE)
    return json.loads(run("run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                          "--security-opt", "no-new-privileges", "--pids-limit", "64", "--cpus", "0.5",
                          "--memory", "512m", "--memory-swap", "512m",
                          "--env", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", executable, image,
                          *(["-I", "-B", "-c", code] if role == "api" else ["-e", code]), timeout=90))


def compile_web(run, base, source, support):
    require(isinstance(base, str) and IMAGE.fullmatch(base) and SHA.fullmatch(support), "builder_identity_invalid")
    require(source.is_dir() and not source.is_symlink(), "builder_source_invalid")
    run("run", "--rm", "--pull", "never", "--read-only", "--init", "--user", "0:0",
        "--cpus", "1", "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,nosuid,size=512m",
        "--label", "io.pickyourpic.task=credit-catalog-0137-build-" + support[:12],
        "--name", "pyp-credit-catalog-0137-web-build-" + support[:12],
        "--mount", "type=bind,source=" + str(source) + ",target=/build", "--workdir", "/build",
        "--env", "npm_config_cache=/tmp/npm-cache", "--env", "NEXT_TELEMETRY_DISABLED=1",
        "--env", "NODE_OPTIONS=--max-old-space-size=1536", "--entrypoint", "sh", base,
        "-ec", "npm ci --include=dev && npm run build", timeout=1200)
    require((source / ".next/standalone/server.js").is_file() and (source / ".next/static").is_dir(),
            "web_build_incomplete")


def build_native(run, inspect_image, originals, support):
    """No service mutation. API adds source only; web keeps the exact Node/OS base."""
    verify_web_base(originals["web"]["Image"])
    require(originals["api"]["Image"] == API_IMAGE, "api_baseline_image_changed")
    references = candidate_slots(run, support)
    images = {}
    for role in ROLES:
        base = originals[role]["Image"]
        require(isinstance(base, str) and IMAGE.fullmatch(base), "base_image_invalid")
        original = inspect_image(base)
        require(not original["Config"].get("Volumes"), "image_volumes_unsupported")
        prepare_stage(role + "_probe")
        observation = probe(run, base, role)
        tag = "pyp-credit-catalog-0137-base-" + role + ":" + base.removeprefix("sha256:")
        existing = run("image", "ls", "--no-trunc", "--quiet", "--filter", "reference=" + tag).decode().split()
        require(not existing or set(existing) == {base}, "base_tag_occupied")
        run("image", "tag", base, tag)
        require(inspect_image(tag)["Id"] == base, "base_tag_changed")
        with tempfile.TemporaryDirectory(prefix="pyp-credit-catalog-0137-") as temporary:
            root = Path(temporary)
            if role == "api":
                overlay = reviewed_sources()
                before = {p: base64.b64decode(body, validate=True) for p, body in observation["sources"].items()}
                prove_api_sources(before, before | overlay)
                for path, body in overlay.items():
                    file = root / path
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_bytes(body)
                    file.chmod(observation["metadata"].get(path, [0o644])[0])
                migration = root / "migrations" / "versions" / Path(MIGRATION).name
                migration.parent.mkdir(parents=True)
                migration.write_bytes(git("show", PRODUCT + ":" + MIGRATION))
                for name in ("credit_catalog_0137_contract", "credit_catalog_0137_migration",
                             "web_only_release_contract"):
                    file = root / "scripts" / (name + ".py")
                    file.parent.mkdir(exist_ok=True)
                    file.write_bytes(git("show", support + ":scripts/" + name + ".py"))
                (root / "Dockerfile").write_text("FROM " + tag + "\nCOPY . /app/\n", encoding="utf-8")
                network = "none"
            else:
                # Use Git objects, never a dirty host checkout or its .env/node_modules.
                files = git("ls-tree", "-r", "--name-only", PRODUCT, "--", "frontend").decode().splitlines()
                for path in files:
                    file = root / path
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_bytes(git("show", PRODUCT + ":" + path))
                prepare_stage("web_compile")
                compile_web(run, base, root / "frontend", support)
                (root / ".dockerignore").write_text("frontend/node_modules\nfrontend/.next/cache\n", encoding="utf-8")
                (root / "Dockerfile").write_text(
                    f"FROM {tag}\nRUN rm -rf /app/.next /app/node_modules /app/server.js /app/public\n"
                    "COPY frontend/.next/standalone/ /app/\n"
                    "COPY frontend/.next/static/ /app/.next/static/\n"
                    "COPY frontend/public/ /app/public/\n", encoding="utf-8")
                # The final image assembly cannot make network requests.
                network = "none"
            reference = references[role]
            require(not image_presence(run, reference)["present"], "candidate_tag_occupied")
            prepare_stage(role + "_build")
            run("build", "--platform", "linux/arm64", "--network", network, "--pull=false",
                "--tag", reference, str(root), timeout=1200)
        candidate = inspect_image(reference)
        prove_layers(original, candidate)
        proof = prove_runtime(role, observation, probe(run, candidate["Id"], role))
        if role == "api":
            output = run("run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                         "--security-opt", "no-new-privileges", "--pids-limit", "64", "--cpus", "0.5",
                         "--memory", "512m", "--memory-swap", "512m",
                         "--env", "APP_ENV=development", "--env", "DATABASE_URL=sqlite://",
                         "--entrypoint", "python", candidate["Id"], "-I", "-B", "-c",
                         "import sys; sys.path.insert(0,'/app'); "
                         "from scripts.credit_catalog_0137_migration import verified_config; "
                         "verified_config('/app'); import app.main,app.photographer_credits,app.facial.search_worker; "
                         "print('migration_package_verified')", timeout=90)
            require(output.strip() == b"migration_package_verified", "migration_package_invalid")
        images[role] = {"base": base, "image": candidate["Id"], "proof": proof}
        prepare_stage(role + "_verified")
    return validate_manifest({"profile": PROFILE, "product": PRODUCT, "support": support, "images": images})
