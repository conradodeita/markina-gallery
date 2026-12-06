"""Guard CI concurrency, required check names, and the retired homolog target."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
CI = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
EVIDENCE_POLICY = (ROOT / "scripts" / "verify_main_ci_evidence.py").read_text(encoding="utf-8")


class CIWorkflowPolicyTests(unittest.TestCase):
    def test_overview_covers_packaging_has_no_production_mutation_authority(self):
        job = CI.split("  overview-covers-app-bundle:\n", 1)[1].split("\n  ci-scope:\n", 1)[0]
        self.assertIn("github.event_name == 'workflow_dispatch'", job)
        self.assertIn("refs/heads/codex/prepare-overview-covers-app-bundle", job)
        self.assertIn("inputs.operation == 'none'", job)
        self.assertIn("runs-on: ubuntu-24.04-arm", job)
        self.assertIn("8a65f1a1561aa106f2f6adc5e6b899dd76cf579c", job)
        self.assertIn("a7970b9dd20b64236fc3786974b0a5a06952af10", job)
        self.assertIn("c868f9cccd9773f97431910afbd96d994695772dd5da717aba42ac4acadb890d", job)
        self.assertIn("--source-manifest-sha256 f80cdb7fc3cff43b259c520e6dce4c3c48c3b617eb1f6047154268e3414b2595", job)
        self.assertIn("--network none --read-only", job)
        for forbidden in ("secrets.", "environment:", "ssh ", "sudo ", "docker compose",
                          "--privileged", "contents: write", "actions: write", "id-token: write",
                          "41844a14", "workflow run", "deploy-prod", "docker.sock"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, job)

    def test_overview_covers_bundle_uses_supported_verifier_arguments(self):
        import subprocess
        import sys

        job = CI.split("  overview-covers-app-bundle:\n", 1)[1].split("\n  ci-scope:\n", 1)[0]
        command = job.split("python scripts/global_postgresql_backup_release.py verify-bundle", 1)[1]
        command = command.split('| grep -Fx "image_api=', 1)[0]
        supported = subprocess.check_output(
            [sys.executable, "scripts/global_postgresql_backup_release.py", "verify-bundle", "--help"],
            cwd=ROOT, text=True,
        )
        for argument in re.findall(r"--[a-z][a-z-]+", command):
            self.assertIn(argument, supported)
        for required in ("--bundle", "--bundle-sha256", "--target-sha", "--run-id", "--source-manifest-sha256"):
            self.assertIn(required, command)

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


if __name__ == "__main__":
    unittest.main()
