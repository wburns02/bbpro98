#!/usr/bin/env bash
# The full bbpro98 suite, the same on the workstation and in r730-gate-suite's sealed sandbox.
# The sandbox hides ~/.local, so pytest comes from a pinned venv outside /home (tools/gate-requirements.txt).
# The venv is (re)built when missing or when the requirements file changed, where there is network; the sandbox
# has none, so there the venv must already exist (r730-gate-suite mirrors the path named below).
# Extra arguments go to pytest. GATE_WORKERS sets the xdist worker count (default 2); GATE_VENV moves the venv.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/.." && pwd)
venv=${GATE_VENV:-/mnt/nvme/bbpro98/gate-venv}
want=$(sha256sum "$here/gate-requirements.txt" | cut -d' ' -f1)
if [ ! -x "$venv/bin/python" ] || [ "$(cat "$venv/.requirements.sha256" 2>/dev/null)" != "$want" ]; then
  if ! { python3 -m venv "$venv" && "$venv/bin/pip" install -q -r "$here/gate-requirements.txt"; }; then
    echo "gate-suite: venv $venv is missing or stale and could not be built here (no network or not writable); build it on the workstation first" >&2
    exit 2
  fi
  echo "$want" > "$venv/.requirements.sha256"
fi
cd "$root"
exec "$venv/bin/python" -m pytest news work hosting re/formats tests/holdout -q -p no:cacheprovider \
  -n "${GATE_WORKERS:-2}" "$@"
