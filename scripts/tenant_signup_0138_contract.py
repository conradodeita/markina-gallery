"""Fixed product, artifact and approval contract for the signup release."""

from scripts.credit_catalog_0137_contract import HEX, IMAGE, ROLES, SHA, digest, git

BASE = "477e0c3b6acb444b2808e12d845fb95f1e777717"
PRODUCT = "4bb78032e04232f29687b976841d4d5c2b8f3c67"
PREPARED_SUPPORT = "b13a0af8570e6011768693ccc41aa33fe26e02c1"
PREPARED_MANIFEST = "1d3c3447352879266528c290e94199786de660288cdca1669ee6c7e24517023e"
START = "20261211_0137"
FINAL = "20261213_0138"
HOST = "markina.pickyourpic.com.br"
PROFILE = "tenant-signup-0138-v1"
HELPER = "backend/app/tenant_signup_0138_release.py"
MIGRATION = "backend/migrations/versions/20261213_0138_platform_tenant_signup.py"
BASE_IMAGES = {
    "api": "sha256:333a2d15e8e4a92708d0fb6d85d2815dedc22d1626c45ba870acb8b8404dff8f",
    "web": "sha256:b595fcc79e2ddfab9f3923421f0f7532a98decd9628bbf7f23a9a6a5d896d183",
}
API_FILES = frozenset({
    "backend/app/auth.py", "backend/app/global_postgresql_tenant_recovery_inventory.py",
    "backend/app/homolog_cleanup.py", "backend/app/ownership_schema.py", "backend/app/photographer_signup.py",
    "backend/app/photographer_turnstile.py", "backend/app/platform_console.py",
    "backend/app/tenant_signup_control.py", MIGRATION,
})
WEB_FILES = frozenset({
    "frontend/app/admin/settings/page.tsx", "frontend/app/admin/settings/tenant-signup-control.tsx",
    "frontend/app/admin/settings/tenant-signup-control.test.tsx",
})

READ_ONLY = frozenset({"inventory", "recovery-inventory", "binding-inventory", "resume-inventory"})
OPERATIONS = READ_ONLY | {"prepare", "publish", "recover", "bind-owner-host", "resume"}


class Refusal(RuntimeError):
    pass


def require(value, reason):
    if not value:
        raise Refusal(reason)


def verify_source(support):
    require(isinstance(support, str) and SHA.fullmatch(support), "support_invalid")
    git("merge-base", "--is-ancestor", PRODUCT, support)
    git("merge-base", "--is-ancestor", BASE, PRODUCT)
    args = ("--", "backend/app", "backend/migrations", "frontend", "docker")
    changed = set(git("diff", "--name-only", BASE, PRODUCT, *args).decode().splitlines())
    require(changed == API_FILES | WEB_FILES, "product_scope_changed")
    overlay = set(git("diff", "--name-only", PRODUCT, support, *args).decode().splitlines())
    # A support update must not alter the runtime product, including previously approved policy.
    require(overlay == {HELPER}, "runtime_overlay_invalid")


def validate_request(request, support):
    require(isinstance(request, dict) and set(request) == {
        "support_sha", "operation", "release", "approval", "run_id", "token",
    }, "request_fields_invalid")
    operation, release, approval = (request[key] for key in ("operation", "release", "approval"))
    require(isinstance(support, str) and SHA.fullmatch(support) and request["support_sha"] == support
            and isinstance(operation, str) and operation in OPERATIONS
            and type(request["run_id"]) is int and request["run_id"] > 0
            and isinstance(request["token"], str) and bool(request["token"])
            and isinstance(release, str) and isinstance(approval, str), "request_invalid")
    if operation in {"inventory", "binding-inventory"}:
        require(release == approval == "none", "operation_approval_invalid")
    elif operation in {"recovery-inventory", "resume-inventory"}:
        require(HEX.fullmatch(release) and approval == "none", "operation_approval_invalid")
    elif operation in {"recover", "resume"}:
        require(HEX.fullmatch(release) and HEX.fullmatch(approval) and release != approval,
                "operation_approval_invalid")
    else:
        require(HEX.fullmatch(release) and release == approval, "operation_approval_invalid")


def builder_binding(support):
    paths = (
        HELPER, "scripts/tenant_signup_0138_contract.py", "scripts/tenant_signup_0138_artifacts.py",
        "scripts/tenant_signup_0138_runtime.py", "scripts/tenant_signup_0138_execute.py",
        "scripts/tenant_signup_0138_host.py", "scripts/credit_catalog_0137_artifacts.py",
    )
    return digest([git("rev-parse", support + ":" + path).decode().strip() for path in paths])


def validate_manifest(value, builder):
    require(isinstance(value, dict) and set(value) == {"profile", "product", "builder", "images"}
            and value["profile"] == PROFILE and value["product"] == PRODUCT and value["builder"] == builder
            and isinstance(value["images"], dict) and set(value["images"]) == set(ROLES), "manifest_invalid")
    for role, item in value["images"].items():
        require(isinstance(item, dict) and set(item) == {"base", "image", "proof"}
                and item["base"] == BASE_IMAGES[role] and isinstance(item["image"], str)
                and IMAGE.fullmatch(item["image"]) and item["image"] not in BASE_IMAGES.values()
                and isinstance(item["proof"], str) and HEX.fullmatch(item["proof"]), "manifest_image_invalid")
    require(len({item["image"] for item in value["images"].values()}) == len(ROLES), "manifest_image_reused")
    return value


def validate_release_inventory(plan, manifest, approval, *, expected_schema=START):
    require(plan["product"] == PRODUCT
            and plan["schema"] == expected_schema and plan["manifest"] == digest(manifest)
            and digest(plan) == approval, "release_inventory_changed")
    require({role: item["image"] for role, item in plan["roles"].items()} == BASE_IMAGES,
            "baseline_image_changed")
