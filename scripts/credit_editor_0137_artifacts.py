"""Prepare immutable native ARM64 images with the reviewed editor delta."""

import base64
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
from scripts.credit_catalog_0137_contract import ROLES, digest, git, prepare_stage
from scripts.credit_editor_0137_contract import (
    BASE,
    BASE_IMAGES,
    MAIN,
    PRODUCT,
    PROFILE,
    builder_binding,
    require,
    validate_manifest,
)


def api_proof(before, after, original_source, candidate_source):
    require(base64.b64decode(before["sources"][MAIN], validate=True) == original_source
            and base64.b64decode(after["sources"][MAIN], validate=True) == candidate_source,
            "api_source_changed")
    expected = {**before["modules"], MAIN: hashlib.sha256(candidate_source).hexdigest()}
    require(after["modules"] == expected and all(before[key] == after[key] for key in (
        "packages", "models", "metadata",
    )), "api_runtime_changed")
    return digest({key: after[key] for key in ("modules", "metadata", "packages", "models")})


def prove_image(run, image, role, source, candidate):
    prove_layers(image(source), image(candidate))
    before, after = (probe(run, value, role) for value in (source, candidate))
    if role == "api":
        return api_proof(before, after, git("show", BASE + ":backend/" + MAIN),
                         git("show", PRODUCT + ":backend/" + MAIN))
    # The immutable image ID in the manifest binds the approved compiled tree.
    return prove_runtime(role, before, after)


def build_native(run, image, originals, support, run_id):
    require({role: originals[role]["Image"] for role in ROLES} == BASE_IMAGES, "baseline_image_changed")
    require(type(run_id) is int and 0 < run_id < 10**20, "run_identity_invalid")
    builder = builder_binding(support)
    images = {}
    for role, base in BASE_IMAGES.items():
        tag = f"pyp-credit-editor-0137-{role}:{PRODUCT}-{builder[:12]}-{run_id}"
        base_tag = f"pyp-credit-editor-0137-base-{role}:" + base.removeprefix("sha256:")
        require(not image_presence(run, tag)["present"], "candidate_tag_occupied")
        current = image_presence(run, base_tag)
        require(not current["present"] or current["image"] == base, "base_tag_occupied")
        original = image(base)
        require(original["Architecture"] == "arm64" and not original["Config"].get("Volumes"),
                "base_image_invalid")
        run("image", "tag", base, base_tag)
        require(image(base_tag)["Id"] == base, "base_tag_changed")
        prepare_stage(role + "_probe")
        with tempfile.TemporaryDirectory(prefix="pyp-credit-editor-0137-") as tmp:
            root = Path(tmp)
            if role == "api":
                prior = probe(run, base, role)
                metadata = prior["metadata"][MAIN]
                require(metadata[1:] == [0, 0], "api_source_owner_changed")
                source = root / "main.py"
                source.write_bytes(git("show", PRODUCT + ":backend/" + MAIN))
                source.chmod(metadata[0])
                dockerfile = f"FROM {base_tag}\nCOPY main.py /app/{MAIN}\n"
            else:
                files = git("ls-tree", "-r", "--name-only", PRODUCT, "--", "frontend").decode().splitlines()
                for path in files:
                    source = root / path
                    source.parent.mkdir(parents=True, exist_ok=True)
                    source.write_bytes(git("show", PRODUCT + ":" + path))
                prepare_stage("web_compile")
                compile_web(run, base, root / "frontend", support)
                (root / ".dockerignore").write_text("frontend/node_modules\nfrontend/.next/cache\n", encoding="utf-8")
                dockerfile = (
                    f"FROM {base_tag}\nRUN rm -rf /app/.next /app/node_modules /app/server.js /app/public\n"
                    "COPY frontend/.next/standalone/ /app/\n"
                    "COPY frontend/.next/static/ /app/.next/static/\n"
                    "COPY frontend/public/ /app/public/\n"
                )
            (root / "Dockerfile").write_text(dockerfile, encoding="utf-8")
            require(image(base_tag)["Id"] == base and not image_presence(run, tag)["present"], "build_reference_changed")
            prepare_stage(role + "_build")
            run("build", "--platform", "linux/arm64", "--network", "none", "--pull=false",
                "--tag", tag, str(root), timeout=1200)
        candidate = image(tag)["Id"]
        images[role] = {"base": base, "image": candidate, "proof": prove_image(run, image, role, base, candidate)}
        prepare_stage(role + "_verified")
    return validate_manifest({"profile": PROFILE, "product": PRODUCT, "builder": builder, "images": images})
