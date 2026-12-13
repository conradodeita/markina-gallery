"""Protected adapter for credit editor publication without schema effects."""

import shutil
from pathlib import Path

from scripts.credit_catalog_0137_contract import FINAL, ROLES
from scripts.credit_catalog_0137_inventory import (
    NAMES,
    assert_inventory_same,
    project,
    schema,
    selected_runtime,
)
from scripts.credit_catalog_0137_runtime import Runtime as CatalogRuntime
from scripts.credit_catalog_0137_runtime import name, networks
from scripts.credit_editor_0137_contract import (
    BASE_IMAGES,
    PRODUCT,
    require,
    validate_manifest,
)

STATE = Path("/var/lib/markina-gallery/deploy-state/credit-editor-0137")
LEGACY_ICONS = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT CASE WHEN EXISTS (
    SELECT 1 FROM public.photographer_credit_package AS package
     WHERE package.benefits IS NOT NULL AND (
        json_typeof(package.benefits) NOT IN ('array', 'null') OR EXISTS (
            SELECT 1 FROM json_array_elements(CASE WHEN json_typeof(package.benefits) = 'array'
                    THEN package.benefits ELSE '[]'::json END) AS benefit
            WHERE json_typeof(benefit) <> 'object' OR COALESCE(benefit->>'icon' NOT IN (
                'check', 'camera', 'gallery', 'album', 'clients', 'download', 'shield', 'star'
            ), false)
        )
     )
) THEN 'incompatible' ELSE 'compatible' END;
ROLLBACK;
"""


class Runtime(CatalogRuntime):
    product = PRODUCT
    validate_manifest = staticmethod(validate_manifest)

    def __init__(self, approval, support):
        super().__init__(approval, support, directory=STATE)

    def collect(self, manifest=None, exclude=()):
        from scripts.web_only_release_host import http_health

        def capture():
            items = self.items()
            selected = selected_runtime(items)
            require({role: selected[role]["Image"] for role in ROLES} == BASE_IMAGES, "baseline_image_changed")
            require(selected["nginx"]["HostConfig"].get("PortBindings") == {
                "80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}, "entry_binding_changed")
            require(all(not selected[role]["HostConfig"].get("PortBindings") for role in NAMES if role != "nginx"),
                    "unexpected_public_port")
            revision = schema(self.run, selected["db"])
            require(revision == FINAL, "schema_changed")
            plan = project(items, selected, revision, manifest, exclude)
            plan.update(product=PRODUCT, support=self.support, networks={
                role: networks(selected[role]) for role in ROLES
            })
            return plan, selected, items

        if manifest is not None:
            validate_manifest(manifest)
        http_health()
        plan, selected, before = capture()
        self.database = selected["db"]
        self.assert_expanded()
        observed, _, after = capture()
        assert_inventory_same(plan, observed, "sampling", before=before, after=after,
                              exclude={selected[role]["Id"] for role in ROLES} | set(exclude))
        return plan, selected, {"disk_free_bytes": shutil.disk_usage(self.directory.parent).free}

    def assert_active(self, role, identity, plan, release):
        self.healthy(identity)
        self.verify_candidate(role, identity, plan, release, {NAMES[role]})

    def original_images_match(self, plan):
        return {role: plan["roles"][role]["image"] for role in ROLES} == BASE_IMAGES

    def legacy_compatible(self):
        observed = self.run("exec", "-i", self.database["Id"], "sh", "-c",
                            'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
                            data=LEGACY_ICONS, timeout=10).strip()
        require(observed in {b"compatible", b"incompatible"}, "icon_compatibility_unknown")
        return observed == b"compatible"

    def recovery_prerequisites(self, journal, rows, plan, items, revision):
        require(revision == FINAL and self.original_images_match(plan), "recovery_baseline_changed")
        exposure = any(row["event"] == "web_exposure_intent" for row in rows)
        return {}, [], {"keep_compatible_api": exposure or not self.legacy_compatible()}

    def restore(self, role, plan, candidate, journal):
        if role == "api" and candidate is not None:
            item = self.verify_candidate("api", candidate, plan, journal.fingerprint, {
                NAMES["api"], name("api", journal.fingerprint, "staged"),
                name("api", journal.fingerprint, "abandoned"),
            })
            was_serving = item["State"]["Running"]
            if was_serving:
                self.stop_candidate("api", candidate, plan, journal)
            # Recheck after the only writer able to accept new icons has stopped.
            try:
                require(self.legacy_compatible(), "legacy_api_recovery_blocked")
            except Exception:
                if was_serving:
                    self.resume_candidate("api", candidate, plan, journal)
                raise
        elif role == "api":
            require(self.legacy_compatible(), "legacy_api_recovery_blocked")
        super().restore(role, plan, candidate, journal)

    def verify_published(self, journal):
        from scripts.web_only_release_host import http_health

        proof, plan, candidates = self.recovery_inventory(journal)
        last = journal.read()[-1]
        require(last["event"] == "published_verified" and set(candidates) == set(ROLES)
                and last["detail"]["candidates"] == candidates and proof["schema"] == FINAL,
                "published_receipt_changed")
        for role in ROLES:
            self.assert_active(role, candidates[role], plan, journal.fingerprint)
        self.assert_peers(plan, candidates.values())
        http_health()
        return last["detail"]
