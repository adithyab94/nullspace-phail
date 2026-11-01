#!/usr/bin/env bash
# Waits for one submission, saves its files to results/<id>-<tag>/, commits and pushes.
# Gives up at the deadline (UTC, e.g. 03:55) so the machine can shut down; the Mac then does the rest.
# Usage: watch_and_push.sh <submission id> <tag> <deadline HH:MM UTC>
set -u
cd "$(dirname "$0")/.."
id=$1 tag=$2 deadline=$(date -u -d "$3" +%s)
[ "$deadline" -lt "$(date -u +%s)" ] && deadline=$(date -u -d "tomorrow $3" +%s)
while [ "$(date -u +%s)" -lt "$deadline" ]; do
  if positronic eval status --id "$id" 2>&1 | grep -qE "^submission $id (finished|errored|failed|cancel)"; then
    tools/fetch_result.sh "$id" "$tag" > /dev/null
    git add -f results && git -c user.name=adithyab94 -c user.email=29703969+adithyab94@users.noreply.github.com commit -q -m "Record $tag result

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git push -q fork molmobot-droid
    echo "$(date -u +%H:%M) $tag $id ended and pushed"; exit 0
  fi
  sleep 120
done
echo "$(date -u +%H:%M) $tag $id still running at the deadline; the Mac picks it up (nullspace/HANDOVER.md)"
