#!/bin/sh
# 0028 nightly source sync — cron entry (root). Copy to /opt/dreamcatch/sync/run.sh on the server.
#   30 3 * * 1-6  flock -n /var/lock/dreamcatch-sync.lock /opt/dreamcatch/sync/run.sh daily
#   30 3 * * 0    flock -n /var/lock/dreamcatch-sync.lock /opt/dreamcatch/sync/run.sh weekly
#   15 5 * * *    find /opt/dreamcatch/logs/sync -name '*.log' -mtime +30 -delete
# /opt/dreamcatch/sync/sync.env (no secret values, root 0600) sets:
#   SYNC_IMAGE=dreamcatch-sync:<tag>
#   SYNC_NETWORK=<server compose default network — confirm with `docker network ls` (work-order C8)>
#   PG_SECRET_FILE=<server postgres owner secret file, the one compose mounts for the db service>
# Secret files are mounted read-only; uid 10001 must be able to read them (0400 owned by 10001, or 0440 + group).
# No host port, no --network host, no retry: a failed run is recorded and surfaces in the admin popup.
set -eu
case "${1:-}" in
  daily|weekly) ;;
  *) echo 'usage: run.sh daily|weekly' >&2; exit 64 ;;
esac
. /opt/dreamcatch/sync/sync.env
: "${SYNC_IMAGE:?}" "${SYNC_NETWORK:?}" "${PG_SECRET_FILE:?}" "${SYNC_TEST_STUDENTS_FILE:?}"
# Explicit retention configuration is mandatory on this server; missing files must
# stop before a source is contacted, rather than silently delete synthetic rows.
test -s "$SYNC_TEST_STUDENTS_FILE" || { echo 'test student registry missing' >&2; exit 78; }
mkdir -p /opt/dreamcatch/logs/sync
exec docker run --rm --name "dreamcatch-sync-$1" \
  --network "$SYNC_NETWORK" \
  --read-only --tmpfs /tmp:size=64m --cap-drop ALL --security-opt no-new-privileges \
  --user 10001 --memory 1g --pids-limit 256 \
  -v /opt/dreamcatch/secrets/sync/oracle_password:/run/secrets/oracle_password:ro \
  -v /opt/dreamcatch/secrets/sync/eco_vendor.env:/run/secrets/eco_vendor.env:ro \
  -v "$PG_SECRET_FILE":/run/secrets/postgres_password:ro \
  -v "$SYNC_TEST_STUDENTS_FILE":/run/config/test-students.json:ro \
  "$SYNC_IMAGE" --plan "$1" --pg-host db --test-students-file /run/config/test-students.json \
  >> "/opt/dreamcatch/logs/sync/$(date +%F)-$1.log" 2>&1
