#!/usr/bin/env bash
# Start the lunch-rush dashboard on http://localhost:8088. Ctrl+C stops it and cleans up.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=/dev/null
. "$ROOT/versions.env"
export FLOCI_VERSION FLOCI_STORAGE_MODE
die() { echo "FAIL  $*"; exit 1; }
for tool in docker python3; do command -v "$tool" >/dev/null 2>&1 || die "$tool is not installed"; done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' || die "Python 3.8 or later is needed"
docker info >/dev/null 2>&1 || die "Docker is not running"
docker image inspect "floci/floci:${FLOCI_VERSION:?}" >/dev/null 2>&1 || die "run 'bash scripts/10-crash-demo.sh prepare' first"
# Free the port if the terminal demo was left running.
docker rm -f zbc-crash-demo >/dev/null 2>&1
exec python3 "$ROOT/app/server.py"
