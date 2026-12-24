#!/usr/bin/env sh
# Put one commit on the live server and wait until it answers.
#
#   sh scripts/deploy.sh            the commit HEAD points to
#   sh scripts/deploy.sh <sha>      that commit, which is also the manual rollback
#
# The commit must be on origin/main, because the server fetches it from GitHub.
# If deploying fails, or the live health check fails afterwards, the commit the
# server ran before is put back and the script exits with an error.
#
# Needs git, ssh, curl and terraform. Terraform only reads the server's address
# from the local state in infra/, so no cloud token is needed. Where that state is
# missing (CI, a second checkout), set FDE_SERVER and FDE_URL instead.
set -eu
cd "$(dirname "$0")/.."

SHA=$(git rev-parse --verify "${1:-HEAD}^{commit}")
SERVER=${FDE_SERVER:-$(terraform -chdir=infra output -raw server_ipv4)}
URL=${FDE_URL:-$(terraform -chdir=infra output -raw url)}
KEY=${FDE_SSH_KEY:-$HOME/.ssh/markopolo_fde}
COMPOSE="docker compose -f compose.yaml -f compose.live.yaml"

remote() {
  ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=15 "deploy@$SERVER" "$@"
}

healthy() {
  curl --fail --silent --output /dev/null \
    --retry 25 --retry-delay 3 --retry-all-errors "$URL/health"
}

put_on_server() {
  remote "set -eu
    cd /opt/markopolo/app
    git fetch --quiet --depth 100 origin main
    git checkout --quiet --detach $1
    test \"\$(git rev-parse HEAD)\" = $1
    $COMPOSE up --detach --build --remove-orphans > /tmp/fde-up.log 2>&1 || {
      tail -n 40 /tmp/fde-up.log
      exit 1
    }
    # Caddy reads its file only when it starts, and Compose does not see that it changed.
    $COMPOSE up --detach --no-deps --force-recreate caddy >> /tmp/fde-up.log 2>&1"
}

PREVIOUS=$(remote 'cd /opt/markopolo/app && git rev-parse HEAD')
echo "Server $SERVER runs $PREVIOUS. Deploying $SHA."

if put_on_server "$SHA" && healthy; then
  echo "Live at $URL: $SHA"
  remote "cd /opt/markopolo/app && $COMPOSE ps"
  exit 0
fi

echo "Deploying $SHA failed. Putting back $PREVIOUS." >&2
if [ "$PREVIOUS" = "$SHA" ]; then
  echo "It was already on $SHA, so there is nothing to put back." >&2
elif put_on_server "$PREVIOUS" && healthy; then
  echo "Back on $PREVIOUS at $URL." >&2
else
  echo "Could not restore $PREVIOUS. The server needs a person." >&2
fi
exit 1
