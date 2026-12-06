"""Static policy checks for the protected app preflight-support operations."""

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/production-app-compose-bridge-install.yml").read_text(encoding="utf-8")
RUNNER = (ROOT / "scripts/install-prod-app-compose-bridge.sh").read_text(encoding="utf-8")
HELPER = (ROOT / "scripts/production_app_preflight_support.py").read_text(encoding="utf-8")


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise SystemExit(reason)


def main() -> int:
    # Execute the actual admission guard: bootstrap has no ledger UUID, while
    # an identified operation must retain UUID validation and its callback.
    guard = next(line.strip() for line in WORKFLOW.splitlines()
                 if '[[ -z "$OPERATION_ID" || "$OPERATION_ID" =~' in line)
    bash = shutil.which("bash")
    if os.name == "nt":
        git_bash = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/bash.exe"
        if git_bash.is_file():
            bash = str(git_bash)
    require(bash is not None, "bootstrap_guard_requires_bash")
    for value, accepted in (
        ("", True),
        ("46869261-8500-4000-8000-000000000001", True),
        ("not-a-ledger-uuid", False),
        ("46869261-8500-0000-0000-000000000001", False),
    ):
        result = subprocess.run([bash, "-c", guard],
                                env={**os.environ, "OPERATION_ID": value},
                                capture_output=True, check=False)
        require((result.returncode == 0) == accepted, "bootstrap_uuid_admission_contract_failed")
    snapshot_guard = next(line.strip() for line in WORKFLOW.splitlines()
                          if '[[ -z "$EXPECTED_SNAPSHOT_ID" || "$EXPECTED_SNAPSHOT_ID" =~' in line)
    for value, accepted in (("", True), ("a" * 64, True), ("a" * 8, False), ("; false", False)):
        result = subprocess.run([bash, "-c", snapshot_guard],
                                env={**os.environ, "EXPECTED_SNAPSHOT_ID": value},
                                capture_output=True, check=False)
        require((result.returncode == 0) == accepted, "protected_restore_snapshot_admission_failed")
    require('support_args+=(--expected-snapshot-id "$EXPECTED_SNAPSHOT_ID")' in WORKFLOW
            and 'support_args+=(--expected-snapshot-id "$2")' in RUNNER,
            "protected_restore_does_not_forward_approved_snapshot")
    callback = WORKFLOW.split("      - name: Informar o resultado ao Console após a limpeza", 1)[1]
    require("if: ${{ always() && inputs.operation == 'global-postgresql-restore' && inputs.operation_id != '' }}"
            in callback, "linked_restore_callback_must_remain_required_and_bootstrap_independent")
    operations = ("support-inventory", "prepare-support", "repair-support-backups-mode",
                  "restore-support-inventory", "restore-support", "backup-retirement-inventory",
                  "backup-capacity-inventory", "retire-backup-runtime", "global-postgresql-restore")
    option_text = "options: [" + ", ".join(operations) + "]"
    require("on:\n  workflow_dispatch:\n    inputs:\n      operation:" in WORKFLOW,
            "support_requires_explicit_workflow_dispatch")
    require(option_text in WORKFLOW, "support_workflow_has_unlisted_operation")
    require("permissions: {}" in WORKFLOW and "contents: write" not in WORKFLOW,
            "support_workflow_permissions_too_broad")
    require("cancel-in-progress: false" in WORKFLOW, "support_operation_cancellation_enabled")
    require("github.ref == 'refs/heads/main'" in WORKFLOW, "support_workflow_not_main_only")
    require(WORKFLOW.count("python scripts/verify_main_ci_evidence.py --sha \"$GITHUB_SHA\" --app-bridge-install") == 2,
            "support_workflow_does_not_revalidate_exact_ci_twice")
    require("needs: [ci-evidence]" in WORKFLOW, "support_operation_skips_ci_evidence_job")
    require("environment: production" in WORKFLOW and "production-preflight" not in WORKFLOW,
            "support_operations_must_gate_production_ssh_credentials")
    require("PRODUCTION_SSH_PRIVATE_KEY" in WORKFLOW and "PRODUCTION_PREFLIGHT_SSH_PRIVATE_KEY" not in WORKFLOW,
            "support_workflow_does_not_reuse_existing_protected_channel")
    require("scripts/install-prod-app-compose-bridge.sh" in WORKFLOW
            and "scripts/production_app_preflight_support.py" in WORKFLOW,
            "support_workflow_missing_fixed_runner_or_pinned_helper")
    require("scripts/install-prod-preview-migration-wrapper.sh" not in WORKFLOW,
            "support_workflow_keeps_nontransactional_two-step_installer")
    require('git rev-parse "$GITHUB_SHA:scripts/production_app_preflight_support.py"' in WORKFLOW,
            "support_helper_blob_not_bound_to_exact_sha")
    require("if: ${{ always() && inputs.operation == 'global-postgresql-restore' }}" in WORKFLOW,
            "global_postgresql_restore_missing_always_cleanup")
    require("global-postgresql-restore-cleanup" in WORKFLOW and "--execution-attempt \"$GITHUB_RUN_ATTEMPT\"" in WORKFLOW,
            "global_postgresql_restore_cleanup_identity_not_bound_to_run")
    cleanup_step = WORKFLOW.split(
        "if: ${{ always() && inputs.operation == 'global-postgresql-restore' }}", 1
    )[1].split("\n      - name:", 1)[0]
    require('support_args=(--mode global-postgresql-restore-cleanup' in cleanup_step
            and '--execution-id "$GITHUB_RUN_ID"' in cleanup_step
            and '--execution-attempt "$GITHUB_RUN_ATTEMPT"' in cleanup_step,
            "global_postgresql_restore_cleanup_must_reuse_same_run_and_attempt")
    require('[[ "$mode" == global-postgresql-restore-cleanup ]]' in RUNNER
            and 'git merge-base --is-ancestor "$support_sha" "$remote_main_sha"' in RUNNER
            and 'if not cleanup:' in HELPER
            and 'if ancestor_status != 0:' in HELPER,
            "global_postgresql_restore_cleanup_cannot_use_only_validated_ancestor_sha")
    require("GLOBAL_POSTGRESQL_BACKUP_RESTIC_PASSWORD" not in WORKFLOW
            and "GLOBAL_POSTGRESQL_BACKUP_RCLONE_CONFIG" not in WORKFLOW
            and "restore-password" not in WORKFLOW,
            "global_postgresql_restore_secrets_must_not_enter_runner")
    require("--helper-blob \"$helper_blob\"" in WORKFLOW,
            "support_workflow_does_not_pass_helper_pin")
    require('tee -a "$GITHUB_STEP_SUMMARY"' in WORKFLOW,
            "support_inventory_output_not_presented_in_protected_summary")
    for retirement_detail in (
        "backup_picker_mount_{index}_container=",
        "backup_picker_mount_{index}_source=",
        "backup_picker_mount_{index}_target=",
        "backup_picker_mount_{index}_service=",
        "backup_picker_mount_{index}_compose_files=",
        "backup_picker_witness_registered=",
        "backup_picker_witness_fingerprint=",
        "backup_picker_witness_{name}=",
        "backup_picker_free_recovery=verified",
        "backup_picker_free_recovery_receipt_sha256=",
        "backup_picker_free_recovery_recipe_sha256=",
    ):
        require(retirement_detail in HELPER, "retirement_inventory_source_details_missing:" + retirement_detail)
    require('self._git(["rev-parse", f"{support_sha}:scripts/production_app_compose_bridge.py"])' in HELPER
            and 'self._run(["git", "hash-object", "--", str(BRIDGE_PATH)]' in HELPER
            and '"handoff-witness-inventory"' in HELPER
            and '"handoff-recovery-inventory"' in HELPER
            and "_parse_picker_free_runtime_inventory" in HELPER,
            "retirement_inventory_does_not_verify_pinned_runtime_and_witness_source")
    require('print(f"backup_local_{name}={value}")' in HELPER,
            "retirement_inventory_does_not_report_aggregate_local_artifacts")
    repair_case = WORKFLOW.split("            repair-support-backups-mode)", 1)[1].split(
        "            restore-support-inventory)", 1)[0]
    require('"$APPROVAL_FINGERPRINT" =~ ^[0-9a-f]{64}$' in repair_case
            and '"$PREPARATION_RECEIPT_SHA256"' in repair_case and "-z" in repair_case
            and "support_args+=(--approval-fingerprint \"$APPROVAL_FINGERPRINT\")" in repair_case,
            "support_mode_repair_does_not_require_only_the_current_fingerprint")
    require("--path" not in repair_case and "--mode 0700" not in repair_case
            and "--owner" not in repair_case and "--group" not in repair_case,
            "support_mode_repair_exposes_arbitrary_target_parameters")
    runner_repair = RUNNER.split("  repair-support-backups-mode)", 1)[1].split(
        "  restore-support-inventory)", 1)[0]
    require('[[ $# == 2 && "$1" == --approval-fingerprint && "$2" =~ ^[0-9a-f]{64}$ ]]' in runner_repair
            and "--receipt-sha256" not in runner_repair
            and "--path" not in runner_repair and "--mode" not in runner_repair,
            "support_runner_mode_repair_accepts_arbitrary_arguments")
    inventory_case = WORKFLOW.split("            support-inventory)", 1)[1].split(
        "            prepare-support)", 1)[0]
    prepare_case = WORKFLOW.split("            prepare-support)", 1)[1].split(
        "            repair-support-backups-mode)", 1)[0]
    require("repair-support-backups-mode" not in inventory_case, "support_inventory_chains_mode_repair")
    require("repair-support-backups-mode" not in prepare_case, "support_preparation_chains_mode_repair")
    retirement_inventory_case = WORKFLOW.split("            backup-retirement-inventory)", 1)[1].split(
        "            retire-backup-runtime)", 1)[0]
    retirement_case = WORKFLOW.split("            retire-backup-runtime)", 1)[1].split(
        "            *)", 1)[0]
    require('"$APPROVAL_FINGERPRINT"' in retirement_inventory_case
            and "-z" in retirement_inventory_case
            and "support_args+=(--approval-fingerprint" not in retirement_inventory_case,
            "backup_retirement_inventory_must_not_accept_approval_or_mutate")
    capacity_inventory_case = WORKFLOW.split("            backup-capacity-inventory)", 1)[1].split(
        "            retire-backup-runtime)", 1)[0]
    require('"$APPROVAL_FINGERPRINT"' in capacity_inventory_case
            and '"$PREPARATION_RECEIPT_SHA256"' in capacity_inventory_case
            and "-z" in capacity_inventory_case
            and "support_args+=(--approval-fingerprint" not in capacity_inventory_case
            and "support_args+=(--receipt-sha256" not in capacity_inventory_case,
            "backup_capacity_inventory_must_not_accept_mutation_gate_inputs")
    capacity_helper = HELPER.split("    def _backup_capacity_docker_args(", 1)[1].split(
        "    def remove_backup_retirement_targets(", 1)[0]
    require('"SHOW server_version"' in capacity_helper
            and '"--format", "{{.DockerRootDir}}"' in capacity_helper
            and '"ss", "-H", "-lntu"' in capacity_helper
            and 'CAPACITY_DOCKER_SOCKET = "unix:///var/run/docker.sock"' in HELPER
            and '"docker", "context", "inspect", "default"' in capacity_helper
            and '"--host", CAPACITY_DOCKER_SOCKET' in capacity_helper
            and 'backup_capacity_docker_endpoint_not_local' in capacity_helper
            and '"--context", "default"' not in capacity_helper,
            "backup_capacity_inventory_missing_fixed_read_only_sources")
    for forbidden in ("docker compose up", "docker compose down", "pg_dump", "pg_restore", "systemctl", "rmtree", "unlink(",
                      "INSERT ", "UPDATE ", "DELETE ", "CREATE ", "DROP "):
        require(forbidden not in capacity_helper,
                "backup_capacity_inventory_contains_mutation_or_raw_query:" + forbidden)
    require('"$APPROVAL_FINGERPRINT" =~ ^[0-9a-f]{64}$' in retirement_case
            and '"$PREPARATION_RECEIPT_SHA256"' in retirement_case
            and "-z" in retirement_case
            and "support_args+=(--approval-fingerprint \"$APPROVAL_FINGERPRINT\")" in retirement_case,
            "backup_retirement_must_require_only_exact_fingerprint")

    require("readonly PROJECT_ROOT=\"/opt/markina-gallery\"" in RUNNER
            and "readonly SUPPORT_HELPER=\"scripts/production_app_preflight_support.py\"" in RUNNER,
            "support_runner_identity_or_helper_path_not_fixed")
    require("global-postgresql-restore|global-postgresql-restore-cleanup)" in RUNNER
            and "--execution-id" in RUNNER and "--execution-attempt" in RUNNER,
            "global_postgresql_restore_runner_not_allowlisted_or_identity_bound")
    restore_case = WORKFLOW.split("            global-postgresql-restore)", 1)[1].split(
        "            *)", 1
    )[0]
    require('support_args+=(--execution-id "$GITHUB_RUN_ID" --execution-attempt "$GITHUB_RUN_ATTEMPT")'
            in restore_case
            and "support_args+=(--approval-fingerprint" not in restore_case
            and not any(option in restore_case for option in ("--path", "--snapshot", "--target", "--database-url")),
            "global_postgresql_restore_must_use_only_generated_identity_and_fixed_target")
    require("global-postgresql-promote" not in WORKFLOW + RUNNER + HELPER,
            "active_database_promotion_must_remain_unavailable_without_separate_gate")
    for operation in operations:
        require(operation in RUNNER, "support_runner_missing_operation:" + operation)
    runner_retirement = RUNNER.split("  retire-backup-runtime)", 1)[1].split("  *)", 1)[0]
    require('[[ $# == 2 && "$1" == --approval-fingerprint && "$2" =~ ^[0-9a-f]{64}$ ]]' in runner_retirement
            and "--path" not in runner_retirement and "--receipt-sha256" not in runner_retirement,
            "backup_retirement_runner_accepts_unreviewed_targets")
    require("git ls-remote --exit-code origin refs/heads/main" in RUNNER,
            "support_runner_does_not_revalidate_remote_main")
    require("git fetch --no-tags --no-write-fetch-head --refmap= origin refs/heads/main" in RUNNER,
            "support_runner_fetch_may_move_fetch_head")
    require('"fetch", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin", "refs/heads/main"' in HELPER,
            "support_helper_fetch_may_move_fetch_head")
    require("refs_before" in RUNNER and "refs_after" in RUNNER and "support_fetch_changed_refs" in RUNNER,
            "support_runner_does_not_prove_fetch_preserved_refs")
    require("git rev-parse \"$support_sha:$SUPPORT_HELPER\"" in RUNNER
            and "git cat-file blob \"$support_sha:$SUPPORT_HELPER\"" in RUNNER
            and "/usr/bin/python3.10 -B -" in RUNNER,
            "support_runner_does_not_execute_pinned_git_object")
    for forbidden in ("git checkout", "git reset", "git clean", "git prune", "docker compose up",
                      "systemctl start", "systemctl enable", "pg_dump", "curl "):
        require(forbidden not in RUNNER, "support_runner_contains_forbidden_operation:" + forbidden)

    expected_targets = (
        'BRIDGE_PATH = Path("/usr/local/sbin/markina-gallery-app-compose-bridge")',
        'WRAPPER_PATH = Path("/usr/local/sbin/markina-gallery-preflight-ssh-wrapper")',
        'MAIN_REF = "refs/remotes/origin/main"',
        'STATE_DIR = Path("/var/lib/markina-gallery/app-compose-bridge")',
    )
    for target in expected_targets:
        require(target in HELPER, "support_helper_target_or_lock_changed:" + target)
    require('LOCK_DIR = Path("/var/lib/markina-gallery/deploy-state")' in HELPER
            and 'LOCK_PATH = LOCK_DIR / "production-release.lock"' in HELPER,
            "support_helper_common_lock_changed")
    for target in (
        'BACKUP_RUNTIME_DIR = Path("/opt/pyp-backup-runtime")',
        'BACKUP_CONFIG_DIR = Path("/etc/pyp-backup")',
        'BACKUP_STATE_DIR = Path("/var/lib/pyp-backup")',
        'PICKER_CONFIG_PATH = Path("/etc/pyp-google-drive/picker-config.json")',
    ):
        require(target in HELPER, "backup_retirement_target_changed:" + target)
    retirement_removal = HELPER.split("    def remove_backup_retirement_targets(self) -> None:", 1)[1].split(
        "    def collect_snapshot(", 1)[0]
    require("def remove_backup_retirement_targets(self) -> None:" in HELPER
            and '["/usr/bin/systemctl", "daemon-reload"]' in retirement_removal,
            "backup_retirement_workflow_is_not_fixed")
    for forbidden in ("docker", "docker compose", "pg_dump", "psql", "alembic", "DROP TABLE",
                      "systemctl start", "systemctl enable"):
        require(forbidden not in retirement_removal,
                "backup_retirement_removal_touches_unrelated_resource:" + forbidden)
    require("directories = (BACKUP_CONFIG_DIR, BACKUP_STATE_DIR, BACKUP_RUNTIME_DIR)" in retirement_removal
            and retirement_removal.count("for directory in directories") == 2
            and "shutil.rmtree(directory)" in retirement_removal
            and "PICKER_CONFIG_PATH.unlink(missing_ok=True)" in retirement_removal,
            "backup_retirement_deletion_targets_are_not_exact")
    for diagnostic_field in (
        "support_state_directory_diagnostics", "support_backup_directory_diagnostics",
    ):
        require(diagnostic_field in HELPER, "support_inventory_diagnostic_output_missing:" + diagnostic_field)
    require("def _format_directory_diagnostics(value: Any) -> str:" in HELPER
            and "item not in SUPPORT_DIRECTORY_DIAGNOSTICS" in HELPER,
            "support_inventory_diagnostic_output_not_allowlisted")
    require('"bridge": BRIDGE_PATH, "wrapper": WRAPPER_PATH' in HELPER,
            "support_helper_has_dynamic_targets")
    for forbidden in ("git checkout", "git reset", "git clean", "git prune", "docker compose up",
                      "systemctl start", "systemctl enable", "pg_dump"):
        require(forbidden not in HELPER, "support_helper_contains_forbidden_operation:" + forbidden)

    print("production_app_preflight_support_workflow=valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
