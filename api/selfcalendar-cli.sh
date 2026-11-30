#!/bin/sh
# Installed in the api image as /usr/local/bin/selfcalendar, so operator
# commands are one line from the host:
#
#   docker compose exec api selfcalendar reset-password alice
#
# `docker compose exec` runs as root and bypasses docker-entrypoint.sh, so
# this does the two things the entrypoint would: run from /work (where
# conf/.env and DB_URL's relative path resolve) and drop to `nonroot`, so
# nothing it writes into ./db (SQLite's -wal/-shm files) ends up root-owned
# and unwritable for the API.
set -e
cd /work
if [ "$(id -u)" = "0" ]; then
    export HOME=/home/nonroot
    exec setpriv --reuid=nonroot --regid=nonroot --init-groups \
        uv run --no-sync python -m app.cli "$@"
fi
exec uv run --no-sync python -m app.cli "$@"
