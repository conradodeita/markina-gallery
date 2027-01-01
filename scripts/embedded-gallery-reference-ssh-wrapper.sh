#!/bin/sh
# Instalar fora do checkout, sob controle de root, e associar à chave restrita do ensaio.
set -eu

if [ "$#" -ne 0 ] || [ -t 0 ] || [ -t 1 ]; then
  printf '%s\n' embedded_gallery_reference_export_refused >&2
  exit 1
fi

exec /usr/bin/env -i PATH=/usr/bin:/bin SSH_ORIGINAL_COMMAND="${SSH_ORIGINAL_COMMAND:-}" \
  /usr/bin/timeout --kill-after=5s 390s /usr/bin/python3 -I -B -c '
import sys

sys.path.insert(0, "/usr/local/lib/markina-embedded-reference")
from scripts.embedded_gallery_reference_export import main

raise SystemExit(main())
' </dev/null
