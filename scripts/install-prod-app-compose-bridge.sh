#!/usr/bin/env bash
# Protected production entry point for the pinned preflight-support coordinator.
set -Eeuo pipefail
umask 077
readonly REPOSITORY="conradodeita/markina-gallery"
readonly PROJECT_ROOT="/opt/markina-gallery"
readonly SUPPORT_HELPER="scripts/production_app_preflight_support.py"
fail() { printf 'app-bridge-install: %s\n' "$1" >&2; exit 1; }
origin_is_canonical() {
  case "$1" in
    "https://github.com/$REPOSITORY.git"|"ssh://github.com/$REPOSITORY.git"|"git@github.com:$REPOSITORY.git") return 0 ;;
    *) return 1 ;;
  esac
}

[[ "${MARKINA_EXPECTED_REPOSITORY:-}" == "$REPOSITORY" ]] || fail repository_invalid
[[ $# -ge 8 && "$1" == --mode && "$3" == --support-sha \
  && "$5" == --helper-blob && "$7" == --connection-binding ]] || fail arguments_invalid
mode="$2"
support_sha="$4"
helper_blob="$6"
connection_binding="$8"
shift 8
[[ "$support_sha" =~ ^[0-9a-f]{40}$ && "$helper_blob" =~ ^[0-9a-f]{40}$ \
  && "$connection_binding" =~ ^[0-9a-f]{64}$ ]] || fail identity_invalid

support_args=(--mode "$mode" --support-sha "$support_sha" --connection-binding "$connection_binding")
case "$mode" in
  support-inventory)
    [[ $# == 0 ]] || fail arguments_invalid
    ;;
  prepare-support)
    [[ $# == 2 && "$1" == --approval-fingerprint && "$2" =~ ^[0-9a-f]{64}$ ]] || fail arguments_invalid
    support_args+=(--approval-fingerprint "$2")
    ;;
  repair-support-backups-mode)
    [[ $# == 2 && "$1" == --approval-fingerprint && "$2" =~ ^[0-9a-f]{64}$ ]] || fail arguments_invalid
    support_args+=(--approval-fingerprint "$2")
    ;;
  restore-support-inventory)
    [[ $# == 2 && "$1" == --receipt-sha256 && "$2" =~ ^[0-9a-f]{64}$ ]] || fail arguments_invalid
    support_args+=(--receipt-sha256 "$2")
    ;;
  restore-support)
    [[ $# == 4 && "$1" == --approval-fingerprint && "$2" =~ ^[0-9a-f]{64}$ \
      && "$3" == --receipt-sha256 && "$4" =~ ^[0-9a-f]{64}$ ]] || fail arguments_invalid
    support_args+=(--approval-fingerprint "$2" --receipt-sha256 "$4")
    ;;
  backup-retirement-inventory)
    [[ $# == 0 ]] || fail arguments_invalid
    ;;
  backup-capacity-inventory)
    [[ $# == 0 ]] || fail arguments_invalid
    ;;
  global-postgresql-restore|global-postgresql-restore-cleanup)
    [[ $# -ge 4 && "$1" == --execution-id && "$2" =~ ^[1-9][0-9]{0,19}$ \
      && "$3" == --execution-attempt && "$4" =~ ^[1-9][0-9]{0,3}$ ]] || fail arguments_invalid
    support_args+=(--execution-id "$2" --execution-attempt "$4")
    shift 4
    if [[ $# != 0 ]]; then
      [[ "$mode" == global-postgresql-restore && $# == 2 && "$1" == --expected-snapshot-id \
        && "$2" =~ ^[0-9a-f]{64}$ ]] || fail arguments_invalid
      support_args+=(--expected-snapshot-id "$2")
    fi
    ;;
  retire-backup-runtime)
    [[ $# == 2 && "$1" == --approval-fingerprint && "$2" =~ ^[0-9a-f]{64}$ ]] || fail arguments_invalid
    support_args+=(--approval-fingerprint "$2")
    ;;
  *) fail operation_invalid ;;
esac

[[ "$(hostname -s 2>/dev/null)" == clearbudget-vnic \
  && "$(pwd -P 2>/dev/null)" == "$PROJECT_ROOT" ]] || fail host_or_checkout_invalid
origin_url="$(git remote get-url origin 2>/dev/null)" || fail origin_invalid
origin_is_canonical "$origin_url" || fail origin_invalid
remote_main_line="$(git ls-remote --exit-code origin refs/heads/main 2>/dev/null)" || fail main_unavailable
remote_main_sha="${remote_main_line%%$'\t'*}"
[[ "$remote_main_line" == "$remote_main_sha"$'\t''refs/heads/main' \
  && "$remote_main_sha" =~ ^[0-9a-f]{40}$ ]] || fail main_unavailable
[[ -z "$(git status --porcelain 2>/dev/null)" ]] || fail checkout_dirty
sudo -n true >/dev/null 2>&1 || fail sudo_unavailable

refs_before="$(git for-each-ref --format='%(refname) %(objectname)' 2>/dev/null)" || fail refs_unavailable
git fetch --no-tags --no-write-fetch-head --refmap= origin refs/heads/main >/dev/null 2>&1 || fail support_objects_unavailable
refs_after="$(git for-each-ref --format='%(refname) %(objectname)' 2>/dev/null)" || fail refs_unavailable
[[ "$refs_before" == "$refs_after" ]] || fail support_fetch_changed_refs
if [[ "$remote_main_sha" != "$support_sha" ]]; then
  [[ "$mode" == global-postgresql-restore-cleanup ]] || fail main_changed
  git merge-base --is-ancestor "$support_sha" "$remote_main_sha" >/dev/null 2>&1 || fail cleanup_sha_not_ancestor
fi

actual_helper_blob="$(git rev-parse "$support_sha:$SUPPORT_HELPER" 2>/dev/null)" || fail support_helper_unavailable
[[ "$actual_helper_blob" == "$helper_blob" ]] || fail support_helper_blob_mismatch
git cat-file -e "$support_sha:$SUPPORT_HELPER" 2>/dev/null || fail support_helper_unavailable

# This is the existing protected SSH workflow and pinned Git object. The helper
# acquires the common host lock and enforces the fixed-operation contract.
if ! git cat-file blob "$support_sha:$SUPPORT_HELPER" 2>/dev/null \
  | sudo -n /usr/bin/python3.10 -B - "${support_args[@]}"; then
  exit 1
fi
