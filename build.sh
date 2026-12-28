#!/bin/sh
set -eu
cd "$(dirname "$0")"
docker build --tag fieldmarker:local .
# Only use temporary in-memory storage for the smoke check.
docker run --rm -i --network none --read-only \
  --tmpfs /tmp:mode=1777 --entrypoint python fieldmarker:local - < docker/smoke.py
echo 'Fieldmark is ready. Deploy compose.yaml on this Docker engine.'
