#!/usr/bin/env bash
set -euo pipefail
EVAC_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$EVAC_ROOT"
mkdir -p _tmp data
export TMPDIR="$EVAC_ROOT/_tmp"
export PYTHONDONTWRITEBYTECODE=1
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
  .venv/bin/pip install --no-cache-dir -r requirements.lock
fi
exec .venv/bin/python -m uvicorn app:app --host "${EVAC_BIND:-127.0.0.1}" --port "${EVAC_PORT:-8126}" --no-access-log
