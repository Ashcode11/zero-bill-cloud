#!/usr/bin/env bash
# Start the dashboard on http://localhost:8088. Ctrl+C stops it and cleans up.
# Usage: 20-dashboard.sh                    the lunch template
#        20-dashboard.sh exam-form          a file in ./templates, without .json
#        20-dashboard.sh path/to/mine.json  your own file
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TEMPLATE="${1:-lunch}"
[ -f "$TEMPLATE" ] || TEMPLATE="$ROOT/templates/$TEMPLATE.json"
export TEMPLATE PYTHONDONTWRITEBYTECODE=1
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
