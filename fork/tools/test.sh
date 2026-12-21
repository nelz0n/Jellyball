#!/usr/bin/env bash
# Run Jellyball unit tests (or given unittest args) in the published image with the clone mounted.
# Usage: test.sh                 full suite
#        test.sh test_optional_leagues -v
set -euo pipefail
REPO=${REPO:-$(cd "$(dirname "$0")/../.." && pwd)}
IMG=${IMG:-ghcr.io/darthbitbeard/jellyball:latest}
args=("$@"); [ ${#args[@]} -eq 0 ] && args=(discover -p 'test_*.py')
exec docker run --rm --user 1000:10 -e HOME=/tmp -v "$REPO":/repo -w /repo/Jellyball \
  --entrypoint env "$IMG" -u JELLYBALL_DATA_DIR -u DB_FILE python -m unittest "${args[@]}"
