#!/usr/bin/env bash
#
# Deploy setoelkahfi.com with the smbCloud CLI (smb >= v1.1.0). Runs as the `deploy`
# job in .sigit/cicd/site.toml and locally via scripts/deploy.sh.
#
# `smb deploy --prebuilt` publishes the current directory as one release over
# HTTPS, so it is run from a staging directory that holds only the servable
# files. Each release is a fresh directory on the server, so files that are no
# longer shipped disappear with the next deploy.
#
# Auth is SMB_TOKEN (CI) or the token from `smb login` (local).
#
# `smb deploy` returns only once the API reports the release live. The check
# against https://setoelkahfi.com/version.txt afterwards confirms nginx serves it. A job
# whose egress is limited to api.smbcloud.xyz cannot reach setoelkahfi.com, so it sets
# SKIP_LIVE_CHECK=1 and relies on the CLI's result.
#
# Usage:
#   DRY_RUN=1 scripts/ci-deploy.sh         # stage, `smb deploy --dry-run`
#   scripts/ci-deploy.sh                   # stage, deploy, verify
#   SKIP_LIVE_CHECK=1 scripts/ci-deploy.sh # deploy, trust the CLI's result
#
set -euo pipefail

cd "$(dirname "$0")/.."

# The App .smb/config.toml must name. A stale config once sent a deploy into
# another app's directory, so a mismatch stops the job before anything is written.
EXPECTED_APP_ID="738c8a22-0ab4-4ca9-b323-621c00c3980f"
VERSION_URL="https://setoelkahfi.com/version.txt"
VERIFY_SECONDS=30

# The servable set. The site has no build, so its source is what ships.
FILES=(index.html all about contact favicon.svg og.png assets)

config_value() {
    sed -n "s/^$1 *= *\"\{0,1\}\([^\"]*\)\"\{0,1\} *\$/\1/p" .smb/config.toml | head -n 1
}

sha="$(git rev-parse HEAD)"
app_id="$(config_value frontend_app_id)"

if [ "$app_id" != "$EXPECTED_APP_ID" ]; then
    echo "refusing to deploy: .smb/config.toml says frontend_app_id ${app_id:-?};" >&2
    echo "expected ${EXPECTED_APP_ID}" >&2
    exit 1
fi

if ! command -v smb >/dev/null 2>&1; then
    echo "smb is not on PATH for $(id -un)" >&2
    exit 1
fi

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT

for file in "${FILES[@]}"; do
    cp -R "$file" "$stage/"
done
# Config only: the CLI reads it and leaves it out of the upload.
cp -R .smb "$stage/.smb"
find "$stage" -name .DS_Store -delete
printf '%s
' "$sha" > "$stage/version.txt"

echo "commit:  $sha"
echo "app:     $app_id"
echo "cli:     $(smb --version 2>&1)"

if [ -n "${DRY_RUN:-}" ]; then
    # Reads the app's deploy config with the same auth and network path as a
    # real deploy, then lists the files. Nothing is uploaded.
    echo "== DRY RUN: nothing is deployed =="
    (cd "$stage" && smb --ci deploy --prebuilt --dry-run)
    exit 0
fi

echo "== deploying $sha to app $app_id =="
(cd "$stage" && smb --ci deploy --prebuilt)

if [ -n "${SKIP_LIVE_CHECK:-}" ]; then
    echo "== smb reported the release live; skipping the $VERSION_URL check =="
    exit 0
fi

# Confirm the new release is the one setoelkahfi.com serves.
echo "== waiting for $VERSION_URL to report $sha =="
deadline=$((SECONDS + VERIFY_SECONDS))
while [ "$SECONDS" -lt "$deadline" ]; do
    live="$(curl -fsS --max-time 5 -H 'Cache-Control: no-cache' "${VERSION_URL}?t=${SECONDS}" 2>/dev/null | tr -d '[:space:]' || true)"
    if [ "$live" = "$sha" ]; then
        echo "== live: setoelkahfi.com serves $sha =="
        exit 0
    fi
    sleep 2
done

echo "setoelkahfi.com did not report $sha within ${VERIFY_SECONDS}s (last saw: ${live:-nothing})" >&2
exit 1
