#!/usr/bin/env bash
# The full bbpro98 suite, the same on the workstation and in r730-gate-suite's sealed sandbox.
# The sandbox hides ~/.local, so pytest comes from a pinned venv outside /home (tools/gate-requirements.txt).
# Created on first use where there is network; the sandbox has none, so it must already exist (mirrored in).
# Extra arguments go to pytest. GATE_WORKERS sets the xdist worker count (default 2).
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/.." && pwd)
venv=/mnt/nvme/bbpro98/gate-venv
if [ ! -x "$venv/bin/python" ]; then
  python3 -m venv "$venv"
  "$venv/bin/pip" install -q -r "$here/gate-requirements.txt"
fi
cd "$root"
exec "$venv/bin/python" -m pytest news work hosting re/formats tests/holdout -q -p no:cacheprovider \
  -n "${GATE_WORKERS:-2}" "$@"
