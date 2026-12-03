#!/usr/bin/env bash
# Fixed protected workflow transport. JSON is appended as a quoted heredoc.
set -Eeuo pipefail
umask 077
[[ $# == 2 && "$1" =~ ^[0-9a-f]{40}$ && "$2" =~ ^[0-9a-f]{40}$ ]] || exit 1
b1_sha="$1"
b1_blob="$2"
[[ "$(hostname -s)" == clearbudget-vnic && "$(pwd -P)" == /opt/markina-gallery ]] || exit 1
case "$(git remote get-url origin)" in
  https://github.com/conradodeita/markina-gallery.git|git@github.com:conradodeita/markina-gallery.git|ssh://git@github.com/conradodeita/markina-gallery.git|ssh://github.com/conradodeita/markina-gallery.git) ;;
  *) exit 1 ;;
esac
[[ -z "$(git status --porcelain)" ]] || exit 1
[[ "$(git ls-remote --exit-code origin refs/heads/main)" == "$b1_sha"$'\t''refs/heads/main' ]] || exit 1
b1_refs="$(git for-each-ref --format='%(refname) %(objectname)')"
git fetch --no-tags --no-write-fetch-head --refmap= origin refs/heads/main >/dev/null 2>&1
[[ "$b1_refs" == "$(git for-each-ref --format='%(refname) %(objectname)')" ]] || exit 1
[[ "$(git rev-parse "$b1_sha:scripts/global_postgresql_publication_caller.py")" == "$b1_blob" ]] || exit 1
b1_source="$(git cat-file blob "$b1_sha:scripts/global_postgresql_publication_caller.py")"
# Only source code and the nonsecret SHA are argv. The token stays on stdin.
sudo -n /usr/bin/python3.10 -I -B -c "$b1_source" "$b1_sha" <<'PYP_B1_REQUEST'
__PYP_B1_REQUEST_JSON__
PYP_B1_REQUEST
