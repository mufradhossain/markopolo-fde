#!/bin/sh
# The only thing GitHub's key may run on the server (see infra/README.md). It is copied to
# ~/bin/fde-deploy by hand, outside the checkout, so a commit cannot change what the key
# is allowed to do.
#
#   current         print the commit that is running
#   deploy <sha>    run that commit, which must be on origin/main
set -eu
[ -z "${SSH_ORIGINAL_COMMAND:-}" ] || set -f -- $SSH_ORIGINAL_COMMAND
[ "${1:-}" != "bin/fde-deploy" ] || shift
cd /opt/markopolo/app
COMPOSE="docker compose -f compose.yaml -f compose.live.yaml"

case "${1:-}" in
current)
  git rev-parse HEAD
  ;;
deploy)
  SHA=${2:-}
  printf '%s' "$SHA" | grep -Eqx '[0-9a-f]{40}' || { echo "not a commit" >&2; exit 2; }
  exec 9> /tmp/fde-deploy.lock
  flock -w 600 9 || { echo "another deploy is running" >&2; exit 1; }
  git fetch --quiet origin main
  git merge-base --is-ancestor "$SHA" origin/main || { echo "not on main" >&2; exit 2; }
  git checkout --quiet --detach "$SHA"
  $COMPOSE up --detach --build --remove-orphans > /tmp/fde-up.log 2>&1 || {
    tail -n 40 /tmp/fde-up.log
    exit 1
  }
  # Caddy reads its file only when it starts, and Compose does not see that it changed.
  $COMPOSE up --detach --no-deps --force-recreate caddy >> /tmp/fde-up.log 2>&1
  $COMPOSE ps --format '{{.Service}}: {{.Status}}'
  ;;
*)
  echo "only 'current' and 'deploy <sha>' are allowed" >&2
  exit 2
  ;;
esac
