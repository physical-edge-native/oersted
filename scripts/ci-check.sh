#!/usr/bin/env bash
# Checks run by CI on Linux, macOS and Windows, and locally, with no hardware.
# The standard files exist, relative links in Markdown files resolve, and the unit tests pass (once there are any).
# Requires: bash, Python 3 (python3, or python on Windows) and the packages of requirements.txt (torch for the CPU, numpy).
set -euo pipefail
cd "$(dirname "$0")/.."

status=0
for f in README.md LICENSE-MIT LICENSE-APACHE CLAUDE.md changelog.d/README.md .github/CODEOWNERS; do
  if [ ! -f "$f" ]; then
    echo "missing file: $f"
    status=1
  fi
done

PYTHON=$(command -v python3 || command -v python)
"$PYTHON" scripts/check_links.py || status=1
if ls tests/test_*.py >/dev/null 2>&1; then
  "$PYTHON" -m unittest discover -s tests -t . || status=1
fi

if [ "$status" -ne 0 ]; then
  echo "ci-check: FAIL"
  exit 1
fi
echo "ci-check: PASS"
