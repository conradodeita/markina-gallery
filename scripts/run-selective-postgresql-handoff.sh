#!/usr/bin/env bash
# The protected workflow supplies every value through environment, never shell text.
set -Eeuo pipefail
umask 077
[[ $# == 1 && ( "$1" == execute || "$1" == cleanup ) ]]
mode="$1"
[[ "$GITHUB_REPOSITORY" == conradodeita/markina-gallery && "$GITHUB_REF" == refs/heads/main ]]
[[ "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ && "$GITHUB_RUN_ID" =~ ^[1-9][0-9]{0,19}$ && "$GITHUB_RUN_ATTEMPT" == 1 ]]
[[ "$OPERATION_ID" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]
[[ "$OPERATION_ID" != 00000000-0000-0000-0000-000000000000 ]]
[[ "$SSH_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ && "$SSH_USER" =~ ^[a-z_][a-z0-9_-]*$ ]]
[[ "$SSH_PORT" =~ ^[0-9]{1,5}$ ]] && (( 10#$SSH_PORT >= 1 && 10#$SSH_PORT <= 65535 ))
[[ -n "$SSH_KEY" && -n "$SSH_KNOWN_HOSTS" && -d "$RUNNER_TEMP" ]]
key="$(mktemp "$RUNNER_TEMP/pyp-selective-key.XXXXXX")"
known="$(mktemp "$RUNNER_TEMP/pyp-selective-hosts.XXXXXX")"
trap 'rm -f -- "$key" "$known"' EXIT
printf '%s\n' "$SSH_KEY" > "$key"
printf '%s\n' "$SSH_KNOWN_HOSTS" > "$known"
chmod 600 "$key" "$known"
options=(-i "$key" -p "$SSH_PORT" -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$known" -o ConnectTimeout=10)
# The only interpolated command values below have already passed strict grammar checks.
bootstrap='import subprocess,sys;exec(compile(subprocess.check_output(["git","-c","safe.directory=/opt/markina-gallery","show",sys.argv[2]+":scripts/selective_postgresql_handoff.py"],stderr=subprocess.DEVNULL),"<pinned-selective-handoff>","exec"))'
command="cd /opt/markina-gallery && git fetch --no-tags --no-write-fetch-head origin refs/heads/main:refs/remotes/origin/main >/dev/null 2>&1 && sudo -n /usr/bin/python3.10 -B -c '$bootstrap' --sha '$GITHUB_SHA' --operation-id '$OPERATION_ID' --run-id '$GITHUB_RUN_ID' --attempt '$GITHUB_RUN_ATTEMPT'"
if [[ "$mode" == cleanup ]]; then
  ssh "${options[@]}" "$SSH_USER@$SSH_HOST" "$command --cleanup" < /dev/null
else
  archive="$RUNNER_TEMP/pyp-selective-runtime.tar"
  [[ -f "$archive" && ! -L "$archive" ]]
  digest="$(sha256sum "$archive" | awk '{print $1}')"
  [[ "$digest" =~ ^[0-9a-f]{64}$ ]]
  ssh "${options[@]}" "$SSH_USER@$SSH_HOST" "$command --digest '$digest'" < "$archive" > "$RUNNER_TEMP/pyp-selective-receipt.json"
fi
