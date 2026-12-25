#!/usr/bin/env bash
#
# Deploy setoelkahfi.com. A thin wrapper over scripts/ci-deploy.sh, which publishes the
# site with `smb deploy --prebuilt` (smb >= v1.1.0). See DEPLOY.md.
#
# Usage:
#   scripts/deploy.sh            # deploy, verify
#   scripts/deploy.sh --dry-run  # stage, list what would ship
#
set -euo pipefail

cd "$(dirname "$0")/.."

if [ "${1:-}" = "--dry-run" ]; then
    export DRY_RUN=1
fi

exec scripts/ci-deploy.sh
