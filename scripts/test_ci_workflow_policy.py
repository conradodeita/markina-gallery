"""Guard CI concurrency, required check names, and the retired homolog target."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
CI = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
EVIDENCE_POLICY = (ROOT / "scripts" / "verify_main_ci_evidence.py").read_text(encoding="utf-8")


class CIWorkflowPolicyTests(unittest.TestCase):
    def test_pr_cancellation_is_scoped_to_the_same_pr(self):
        header = CI.split("jobs:\n", 1)[0]
        self.assertIn("pull_request:", header)
        self.assertIn("workflow_dispatch:", header)
        self.assertIn("group: ci-${{ github.event.pull_request.number || github.run_id }}", header)
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", header)
        self.assertEqual(1, header.count("cancel-in-progress:"))

    def test_non_pr_push_and_dispatch_still_classify_full(self):
        scope = CI.split("  ci-scope:\n", 1)[1].split("\n  backend-quality:\n", 1)[0]
        self.assertIn("if [[ \"$EVENT_NAME\" == \"pull_request\" ]]", scope)
        self.assertIn("python scripts/classify_ci_scope.py --full", scope)

    def test_backend_matrix_and_aggregation_use_four_shards(self):
        shards = CI.split("  backend-tests:\n", 1)[1].split("\n  backend:\n", 1)[0]
        self.assertIn("shard: [0, 1, 2, 3]", shards)
        self.assertIn("--count 4", shards)
        self.assertIn("backend_ci.py verify --count 4", CI)
        for index in range(4):
            self.assertIn(f"'backend-tests ({index})'", EVIDENCE_POLICY)

    def test_required_aggregate_contexts_and_production_environments_remain(self):
        for job in ("backend", "frontend", "openspec", "homolog-inventory-policy",
                    "gemma-runtime", "gitleaks"):
            with self.subTest(job=job):
                self.assertRegex(CI, rf"(?m)^  {re.escape(job)}:")
        self.assertIn("needs: [homolog-inventory-policy]", CI)
        self.assertIn("environment: production", CI)
        self.assertIn("approval_fingerprint", CI)

    def test_no_active_workflow_targets_the_removed_homolog_environment(self):
        workflow_files = [path for path in WORKFLOWS.iterdir()
                          if path.suffix in {".yml", ".yaml"}]
        self.assertFalse([path.name for path in workflow_files
                          if "homolog" in path.stem.lower()])
        for path in workflow_files:
            text = path.read_text(encoding="utf-8")
            with self.subTest(workflow=path.name):
                self.assertNotRegex(text, r"(?m)^\s+environment:\s*homolog\s*$")
                self.assertNotIn("secrets.HOMOLOG_SSH_", text)
        self.assertNotRegex(CI, r"(?m)^  deploy-homolog:")

    def test_retired_homologation_docs_cannot_reintroduce_an_environment(self):
        docs = {
            "resume": (ROOT / "docs" / "DEPLOY-CONTINUO-HOMOLOGACAO.md").read_text(encoding="utf-8"),
            "authentication": (ROOT / "docs" / "HOMOLOGACAO-AUTH-EXECUCAO.md").read_text(encoding="utf-8"),
            "dependencies": (ROOT / "docs" / "RELEASE-DEPENDENCIES.md").read_text(encoding="utf-8"),
            "decisions": (ROOT / "docs" / "DECISOES-TECNICAS.md").read_text(encoding="utf-8"),
            "payment_release": (ROOT / "docs" / "RELEASE-PAYMENT-STATUS-API-WEB.md").read_text(encoding="utf-8"),
        }
        normalized = {name: content.casefold() for name, content in docs.items()}

        self.assertIn("não existe ambiente operacional de homologação", normalized["resume"])
        self.assertNotIn("o workflow `ci` publica em homologação", normalized["resume"])
        self.assertNotIn("homolog_ssh_private_key", normalized["resume"])

        self.assertIn("não executar nem usar como roteiro", normalized["authentication"])
        for obsolete in (
            "app_env=staging",
            "crie `/opt/markina-gallery/docker/.env.homolog`",
            "docker compose --env-file docker/.env.homolog",
            "aponte para `markina-homolog-nginx:80`",
        ):
            with self.subTest(obsolete=obsolete):
                self.assertNotIn(obsolete, normalized["authentication"])

        self.assertIn("não se deve provisionar um ambiente equivalente", normalized["dependencies"])
        self.assertIn("mantenha o subgrupo bloqueado em vez de criar homologação ou testar em produção",
                      normalized["dependencies"])
        self.assertIn("fluxo antigo `deploy-homolog`", normalized["dependencies"])
        self.assertIn("foi aposentado", normalized["payment_release"])
        self.assertNotIn("não executar `deploy-homolog.sh`", normalized["payment_release"])
        self.assertIn("decisão histórica supersedida em 2026-11-18", normalized["decisions"])

    def test_reference_rehearsal_requires_manual_protected_main(self):
        source = (WORKFLOWS / "embedded-gallery-reference-rehearsal.yml").read_text(encoding="utf-8")
        header, job = source.split("jobs:\n", 1)
        self.assertIn("workflow_dispatch:", header)
        self.assertNotRegex(header, r"(?m)^  (pull_request|push|schedule|workflow_run|workflow_call):")
        self.assertIn("group: global-postgresql-publication", header)
        self.assertIn("github.ref == 'refs/heads/main' && github.run_attempt == '1'", job)
        self.assertIn("environment: production", job)
        self.assertIn("runs-on: ubuntu-24.04-arm", job)
        receive = job.index("MARKINA_EMBEDDED_REFERENCE_EXPORT")
        self.assertLess(job.index("verify_main_ci_evidence.py --sha"), receive)
        self.assertLess(job.index("--check-provenance"), receive)
        self.assertIn("StrictHostKeyChecking=yes", job)
        self.assertNotIn("secrets.PRODUCTION_SSH_PRIVATE_KEY", job)

    def test_reference_rehearsal_publishes_only_sanitized_smoke_result(self):
        source = (WORKFLOWS / "embedded-gallery-reference-rehearsal.yml").read_text(encoding="utf-8")
        self.assertEqual(source.count("actions/upload-artifact@"), 1)
        upload = source.split("actions/upload-artifact@", 1)[1]
        self.assertIn("path: ${{ runner.temp }}/embedded-gallery-reversal-smoke.json", upload)
        self.assertIn('select(.state == "orm_compatibility_smoke_passed")', source)


    def test_image_review_is_manual_protected_and_uploads_only_review_json(self):
        source = (WORKFLOWS / "embedded-gallery-image-review.yml").read_text(encoding="utf-8")
        header, job = source.split("jobs:\n", 1)
        self.assertIn("workflow_dispatch:", header)
        self.assertNotRegex(header, r"(?m)^  (push|pull_request|workflow_call|workflow_run|schedule):")
        self.assertIn("group: global-postgresql-publication", header)
        self.assertIn("github.ref == 'refs/heads/main' && github.run_attempt == '1'", job)
        self.assertIn("environment: production", job)
        self.assertLess(job.index("verify_main_ci_evidence.py --sha"), job.index("ssh -F /dev/null"))
        self.assertIn("StrictHostKeyChecking=yes", job)
        self.assertEqual(job.count("actions/upload-artifact@"), 1)
        upload = job.split("actions/upload-artifact@", 1)[1]
        self.assertIn("path: ${{ runner.temp }}/embedded-image-review.json", upload)

if __name__ == "__main__":
    unittest.main()
