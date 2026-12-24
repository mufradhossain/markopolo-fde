#!/usr/bin/env sh
# Put one commit on the live server and check that it works there.
#
#   sh scripts/deploy.sh            the commit HEAD points to
#   sh scripts/deploy.sh <sha>      that commit, which is also the rollback
#
# CI runs this after every check has passed on main, and the Rollback workflow runs it
# with an older commit. The commit must be on origin/main. If the deploy or the smoke test
# fails, the commit that ran before is put back and the script exits with an error.
#
# Needs git, ssh and curl. The server's address comes from FDE_SERVER and FDE_URL, or from
# the local Terraform state in infra/.
set -eu
cd "$(dirname "$0")/.."

SHA=$(git rev-parse --verify "${1:-HEAD}^{commit}")
SERVER=${FDE_SERVER:-$(terraform -chdir=infra output -raw server_ipv4)}
URL=${FDE_URL:-$(terraform -chdir=infra output -raw url)}
KEY=${FDE_SSH_KEY:-$HOME/.ssh/markopolo_fde}

server() {
  ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 \
    "deploy@$SERVER" "bin/fde-deploy $*"
}

send() {
  curl --fail --silent --max-time 30 -H 'Content-Type: application/json' "$URL/webhook" -d \
    "{\"tenant\":\"aurora\",\"event_id\":\"$1\",\"from\":\"01399999900\",\"seq\":1,\"text\":\"where is ORD-99998?\"}"
}

# Health, then a real message, then the same message again. The number has no orders and
# the question needs no model, so this costs nothing and touches no customer.
works() {
  curl --fail --silent --output /dev/null \
    --retry 25 --retry-delay 3 --retry-all-errors "$URL/health" || return 1
  id="smoke-$(date +%s)-$$"
  send "$id" | grep -q '"duplicate":false' || return 1
  send "$id" | grep -q '"duplicate":true' || return 1
}

PREVIOUS=$(server current)
echo "Running now: $PREVIOUS. Deploying $SHA."

if server deploy "$SHA" && works; then
  echo "Live at $URL: $SHA"
  exit 0
fi

echo "Deploying $SHA failed. Putting back $PREVIOUS." >&2
if [ "$PREVIOUS" = "$SHA" ]; then
  echo "It was already on $SHA, so there is nothing to put back." >&2
elif server deploy "$PREVIOUS" && works; then
  echo "Back on $PREVIOUS at $URL." >&2
else
  echo "Could not restore $PREVIOUS. The server needs a person." >&2
fi
exit 1
